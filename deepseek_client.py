# -*- coding: utf-8 -*-
"""
DeepSeekChatCompletionClient —— AutoGen 兼容的 ChatCompletionClient
===================================================================
绕过 DeepSeek 不支持 json_schema response_format 和 parallel_tool_calls 的限制。

架构：
- json_output (Pydantic Model) → Instructor Mode.JSON 强约束输出
- tools (Function Calling)      → 直接调 DeepSeek API（OpenAI 兼容）
- 纯文本                        → 直接调 DeepSeek API

与 AutoGen AssistantAgent + GroupChat 完全兼容。
"""

import asyncio
import json
import instructor
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Literal, Mapping, Optional, Sequence, Union

from openai import OpenAI
from pydantic import BaseModel

from autogen_core import CancellationToken, FunctionCall
from autogen_core.models import (
    ChatCompletionClient,
    ChatCompletionTokenLogprob,
    CreateResult,
    LLMMessage,
    ModelCapabilities,
    ModelFamily,
    ModelInfo,
    RequestUsage,
    SystemMessage,
    UserMessage,
    AssistantMessage,
    FunctionExecutionResultMessage,
)
from autogen_core.tools import Tool, ToolSchema

# ============================================================
# 工具函数：LLMMessage → OpenAI format
# ============================================================

def _to_openai_messages(messages: Sequence[LLMMessage]) -> List[Dict[str, Any]]:
    """将 AutoGen LLMMessage 序列转换为 OpenAI Chat Completions 格式"""
    result = []
    for msg in messages:
        if isinstance(msg, SystemMessage):
            result.append({"role": "system", "content": msg.content})
        elif isinstance(msg, UserMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AssistantMessage):
            content = msg.content
            if isinstance(content, list):
                # Function call result messages
                result.append({"role": "assistant", "content": None,
                               "tool_calls": [{"id": fc.id, "type": "function",
                                               "function": {"name": fc.name, "arguments": fc.arguments}}
                                              for fc in content]})
            else:
                result.append({"role": "assistant", "content": content})
        elif isinstance(msg, FunctionExecutionResultMessage):
            for fc_result in msg.content:
                result.append({
                    "role": "tool",
                    "tool_call_id": fc_result.id,
                    "content": fc_result.content,
                })
    return result

def _convert_tools(tools: Sequence[Tool | ToolSchema]) -> List[Dict[str, Any]]:
    """将 AutoGen Tool 转换为 OpenAI function calling 格式"""
    result = []
    for tool in tools:
        if isinstance(tool, Tool):
            schema = tool.schema
            result.append({
                "type": "function",
                "function": {
                    "name": schema["name"],
                    "description": schema.get("description", ""),
                    "parameters": schema.get("parameters", {}),
                }
            })
        elif isinstance(tool, dict):
            result.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("parameters", {}),
                }
            })
    return result

# ============================================================
# DeepSeekChatCompletionClient
# ============================================================

class DeepSeekChatCompletionClient(ChatCompletionClient):
    """
    AutoGen 兼容的 DeepSeek ChatCompletionClient。

    关键设计：
    - json_output → Instructor Mode.JSON（而非 OpenAI json_schema）
    - 自动过滤 parallel_tool_calls 等 DeepSeek 不兼容参数
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        max_retries: int = 2,
    ):
        self._model = model
        self._max_retries = max_retries

        # 底层 OpenAI 客户端（用于纯文本和工具调用）
        self._openai = OpenAI(api_key=api_key, base_url=base_url)

        # Instructor 客户端（用于结构化输出）
        self._instructor = instructor.from_openai(
            OpenAI(api_key=api_key, base_url=base_url),
            mode=instructor.Mode.JSON,
        )

        # Token 计数
        self._total_prompt_tokens = 0
        self._total_completion_tokens = 0

        # ModelInfo — 不声明 structured_output=True，告诉 AutoGen 用我们的 fallback 路径
        self._model_info = ModelInfo(
            vision=False,
            function_calling=True,
            json_output=True,
            structured_output=False,  # 关键：告诉 AutoGen 我们通过 json_output 兜底
            family=ModelFamily.UNKNOWN,
        )

    # ---- ChatCompletionClient 接口 ----

    @property
    def model_info(self) -> ModelInfo:
        return self._model_info

    @property
    def model_family(self) -> str:
        return ModelFamily.UNKNOWN

    @property
    def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            vision=False,
            function_calling=True,
            json_output=True,
        )

    async def create(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = [],
        tool_choice: Union[Tool, Literal["auto", "required", "none"]] = "auto",
        json_output: Optional[Union[bool, type[BaseModel]]] = None,
        extra_create_args: Mapping[str, Any] = {},
        cancellation_token: Optional[CancellationToken] = None,
    ) -> CreateResult:
        """创建 Chat Completion —— 核心方法"""

        # 过滤不兼容参数
        filtered_args = {k: v for k, v in extra_create_args.items()
                         if k not in ("parallel_tool_calls", "store", "metadata", "logprobs")}

        max_tokens = filtered_args.get("max_tokens", 600)
        temperature = filtered_args.get("temperature", 0.8)

        # 路径 1: 结构化输出 (json_output Pydantic Model)
        if json_output is not None and isinstance(json_output, type) and issubclass(json_output, BaseModel):
            return await self._create_with_instructor(
                messages, json_output, max_tokens, temperature, cancellation_token
            )

        # 路径 2: 工具调用
        if tools:
            return await self._create_with_tools(
                messages, tools, tool_choice, max_tokens, temperature, cancellation_token
            )

        # 路径 3: 纯文本
        return await self._create_plain(
            messages, max_tokens, temperature, filtered_args, cancellation_token
        )

    async def create_stream(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = [],
        tool_choice: Union[Tool, Literal["auto", "required", "none"]] = "auto",
        json_output: Optional[Union[bool, type[BaseModel]]] = None,
        extra_create_args: Mapping[str, Any] = {},
        cancellation_token: Optional[CancellationToken] = None,
    ) -> AsyncGenerator[Union[str, CreateResult], None]:
        """流式创建 —— 降级为非流式包装"""
        result = await self.create(
            messages, tools=tools, tool_choice=tool_choice,
            json_output=json_output, extra_create_args=extra_create_args,
            cancellation_token=cancellation_token,
        )
        yield result

    def actual_usage(self) -> RequestUsage:
        return RequestUsage(
            prompt_tokens=self._total_prompt_tokens,
            completion_tokens=self._total_completion_tokens,
        )

    def total_usage(self) -> RequestUsage:
        return self.actual_usage()

    def count_tokens(self, messages: Sequence[LLMMessage], *,
                     tools: Sequence[Tool | ToolSchema] = []) -> int:
        # 粗略估算：中文约 1.5 字符/token
        total_chars = sum(len(m.content) for m in messages if hasattr(m, 'content') and isinstance(m.content, str))
        return total_chars // 2

    def remaining_tokens(self, messages: Sequence[LLMMessage], *,
                         tools: Sequence[Tool | ToolSchema] = []) -> int:
        # DeepSeek V3 上下文 128K tokens
        return 128000 - self.count_tokens(messages, tools=tools)

    async def close(self) -> None:
        pass

    # ---- 内部实现 ----

    async def _create_with_instructor(
        self,
        messages: Sequence[LLMMessage],
        output_model: type[BaseModel],
        max_tokens: int,
        temperature: float,
        cancellation_token: Optional[CancellationToken],
    ) -> CreateResult:
        """用 Instructor 强制 Pydantic 结构化输出"""
        openai_msgs = _to_openai_messages(messages)

        for attempt in range(self._max_retries + 1):
            try:
                # Instructor 是同步调用，用 asyncio 包装
                resp: BaseModel = await asyncio.to_thread(
                    self._instructor.chat.completions.create,
                    model=self._model,
                    response_model=output_model,
                    messages=openai_msgs,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                content_json = resp.model_dump_json(ensure_ascii=False)
                self._total_completion_tokens += len(content_json) // 2
                return CreateResult(
                    content=content_json,
                    finish_reason="stop",
                    usage=RequestUsage(
                        prompt_tokens=self._total_prompt_tokens,
                        completion_tokens=self._total_completion_tokens,
                    ),
                    cached=False,
                )
            except Exception as e:
                if attempt < self._max_retries:
                    error_msg = f"JSON 格式校验失败（第 {attempt + 1} 次），重试..."
                    openai_msgs.append({"role": "user", "content": f"[系统] 你的输出格式不正确：{e}。请严格按照要求的 JSON schema 输出。"})
                else:
                    raise RuntimeError(f"Instructor 结构化输出在 {self._max_retries} 次重试后仍失败: {e}")

    async def _create_with_tools(
        self,
        messages: Sequence[LLMMessage],
        tools: Sequence[Tool | ToolSchema],
        tool_choice: Union[Tool, Literal["auto", "required", "none"]],
        max_tokens: int,
        temperature: float,
        cancellation_token: Optional[CancellationToken],
    ) -> CreateResult:
        """工具调用路径"""
        openai_msgs = _to_openai_messages(messages)
        openai_tools = _convert_tools(tools)

        resp = await asyncio.to_thread(
            self._openai.chat.completions.create,
            model=self._model,
            messages=openai_msgs,
            tools=openai_tools or None,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        choice = resp.choices[0]
        if choice.message.tool_calls:
            function_calls = [
                FunctionCall(
                    id=tc.id,
                    arguments=tc.function.arguments,
                    name=tc.function.name,
                )
                for tc in choice.message.tool_calls
            ]
            return CreateResult(
                content=function_calls,
                finish_reason="function_calls",
                usage=RequestUsage(
                    prompt_tokens=resp.usage.prompt_tokens if resp.usage else 0,
                    completion_tokens=resp.usage.completion_tokens if resp.usage else 0,
                ),
                cached=False,
            )
        else:
            # 无工具调用时作为普通文本返回
            content = choice.message.content or ""
            return CreateResult(
                content=content,
                finish_reason="stop",
                usage=RequestUsage(
                    prompt_tokens=resp.usage.prompt_tokens if resp.usage else 0,
                    completion_tokens=resp.usage.completion_tokens if resp.usage else 0,
                ),
                cached=False,
            )

    async def _create_plain(
        self,
        messages: Sequence[LLMMessage],
        max_tokens: int,
        temperature: float,
        extra_args: Dict[str, Any],
        cancellation_token: Optional[CancellationToken],
    ) -> CreateResult:
        """纯文本补全"""
        openai_msgs = _to_openai_messages(messages)

        resp = await asyncio.to_thread(
            self._openai.chat.completions.create,
            model=self._model,
            messages=openai_msgs,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        content = resp.choices[0].message.content or ""
        return CreateResult(
            content=content,
            finish_reason="stop",
            usage=RequestUsage(
                prompt_tokens=resp.usage.prompt_tokens if resp.usage else 0,
                completion_tokens=resp.usage.completion_tokens if resp.usage else 0,
            ),
            cached=False,
        )
