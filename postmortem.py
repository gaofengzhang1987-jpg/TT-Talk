"""硅基纸片人圆桌讨论系统 — 场后 1v1 复盘"""

import asyncio
import os
from datetime import datetime

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from data_models import DialogueOutput
from deepseek_client import DeepSeekChatCompletionClient


async def run_1v1_postmortem(
    topic: str, persona_a, persona_b,
    debate_log, session_dir: str, knowledge_dirs: dict = None,
) -> str:
    """为主辩论中分歧最大的两个角色运行 3 回合 1v1 复盘。"""
    from autogen_agentchat.agents import AssistantAgent
    from autogen_agentchat.teams import RoundRobinGroupChat
    from autogen_agentchat.messages import StructuredMessage

    model_client = DeepSeekChatCompletionClient(
        api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL, model=DEEPSEEK_MODEL,
    )

    a_prompt = persona_a.system_prompt() + f"""

## 场后 1v1 复盘
你与 **{persona_b.name}** 在主辩论中分歧最大。现在是私下交锋。
可以更直接、更犀利——不需照顾第三方感受。
从你的框架出发，告诉对方他/她哪里错了，为什么。
"""
    b_prompt = persona_b.system_prompt() + f"""

## 场后 1v1 复盘
你与 **{persona_a.name}** 在主辩论中分歧最大。现在是私下交锋。
可以更直接、更犀利——不需照顾第三方感受。
从你的框架出发，告诉对方他/她哪里错了，为什么。
"""

    agent_a = AssistantAgent(
        name=persona_a.name, model_client=model_client, system_message=a_prompt,
        description=persona_a.avatar_title,
        output_content_type=DialogueOutput,
        output_content_type_format="{public_text}",
        model_client_stream=False,
    )
    agent_b = AssistantAgent(
        name=persona_b.name, model_client=model_client, system_message=b_prompt,
        description=persona_b.avatar_title,
        output_content_type=DialogueOutput,
        output_content_type_format="{public_text}",
        model_client_stream=False,
    )

    SDM = StructuredMessage[DialogueOutput]
    group = RoundRobinGroupChat(
        participants=[agent_a, agent_b], max_turns=6,
        custom_message_types=[SDM],
    )

    turns = []
    async for msg in group.run_stream(
        task=f"议题: {topic}\n\n你们在主辩论中分歧最大。请直接交锋——指出对方的核心错误。"
    ):
        if isinstance(msg, StructuredMessage) and isinstance(msg.content, DialogueOutput):
            turns.append(f"**{msg.source}**: {msg.content.spoken_response}")

    duel_text = "\n\n".join(turns)

    # 保存到会议目录
    duel_md = f"# 1v1 复盘: {persona_a.name} vs {persona_b.name}\n\n**议题**: {topic}\n\n" + duel_text
    os.makedirs(session_dir, exist_ok=True)
    duel_path = os.path.join(session_dir, f"1v1_{persona_a.name}_vs_{persona_b.name}.md")
    with open(duel_path, "w", encoding="utf-8") as f:
        f.write(duel_md)

    # 写入双方 Knowledge 目录
    date_str = datetime.now().strftime("%Y-%m-%d")
    for p, opponent in [(persona_a, persona_b), (persona_b, persona_a)]:
        kdir = (knowledge_dirs or {}).get(p.name, "")
        if kdir:
            fname = f"{date_str}_交锋_{opponent.name}_{topic[:15]}.md"
            fpath = os.path.join(kdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(f"# 与 {opponent.name} 的交锋记忆\n\n**议题**: {topic}\n\n{duel_text}\n")

    return duel_text
