# -*- coding: utf-8 -*-
"""
硅基纸片人圆桌讨论系统 V1 — AutoGen GroupChat 版本
=====================================================
使用 AutoGen RoundRobinGroupChat 编排 + DeepSeekChatCompletionClient。

数据流:
  Vault YAML 角色卡 → python-frontmatter → AssistantAgent (output_content_type)
  → RoundRobinGroupChat 编排 → StructuredMessage 收集 → 主持人总结 → 会议笔记

用法:
  python roundtable_autogen.py "AI 是否会加剧社会不平等？"
  python roundtable_autogen.py -r 3 "议题"
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from pydantic import BaseModel, Field

from persona_loader import load_all_personas, Persona
from persona_selector import select_personas
from guest_expert import generate_guest, promote_guest, generate_guest_knowledge
from mode_loader import load_mode, list_modes, MODE_COOLDOWN_FACTOR
from deepseek_client import DeepSeekChatCompletionClient
from select_speaker import create_selector_func
from pad_engine import decay_emotion, format_emotion_context, format_emotion_for_style
from affinity_matrix import AffinityTracker
from reflection import generate_reflection, format_reflection_for_display, save_reflection_to_knowledge, save_knowledge_gained, save_bias_state, save_interest_hints
from debate_evaluator import evaluate_debate, format_eval_display
from cooldown_manager import CooldownTracker
from behavior_coordinator import BehaviorCoordinator
from knowledge_indexer import KnowledgeManager, KnowledgeIndex
from obsidian_client import write_to_vault
from memory_store import MemoryStore, format_turn_memory, build_memory_context
from knowledge_boundary import KnowledgeBoundary
from subpersonality import SubpersonalityEngine

# ============================================================
# 配置
# ============================================================

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

MAX_ROUNDS = 5
VAULT_ROOT = str(Path(__file__).parent / "Vault")

# ============================================================
# Pydantic 模型
# ============================================================

class UpdatedEmotion(BaseModel):
    valence: float = Field(ge=-1.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    dominance: float = Field(ge=0.0, le=1.0)
    label: str

class DialogueOutput(BaseModel):
    inner_thought: str
    spoken_response: str
    action_tag: str
    updated_emotion: UpdatedEmotion

    def public_text(self) -> str:
        """其他角色看到的发言"""
        return f"{self.action_tag}\n{self.spoken_response}"

class ModeratorOutput(BaseModel):
    max_consensus: str
    core_clashes: List[str]
    emergent_insights: List[str]
    golden_quotes: List[str]
    actionable_items: List[str]

# ============================================================
# AutoGen 编排
# ============================================================

async def run_debate_autogen(
    topic: str, personas: List[Persona], rounds: int,
    mode_config=None, material_text="",
) -> List[dict]:
    """使用 AutoGen RoundRobinGroupChat + DeepSeekChatCompletionClient 运行辩论"""
    from autogen_agentchat.agents import AssistantAgent
    from autogen_agentchat.teams import SelectorGroupChat
    from autogen_agentchat.messages import StructuredMessage

    # 创建 DeepSeek 兼容的 Model Client
    model_client = DeepSeekChatCompletionClient(
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
        model=DEEPSEEK_MODEL,
    )

    # 初始化记忆层 + 注入跨 Session 记忆到 System Prompt
    mem = MemoryStore()
    session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    # 断点 checkpoint 目录
    ckpt_dir = os.path.join(VAULT_ROOT, "03_Checkpoints")
    os.makedirs(ckpt_dir, exist_ok=True)
    ckpt_path = os.path.join(ckpt_dir, f"{session_id}.json")
    # 初始化 checkpoint（存元数据）
    with open(ckpt_path, "w", encoding="utf-8") as _cf:
        json.dump({
            "session_id": session_id, "topic": topic,
            "personas": [p.name for p in personas],
            "rounds": rounds, "turns_completed": 0,
            "log": [], "status": "in_progress",
            "created_at": datetime.now().isoformat(),
        }, _cf, ensure_ascii=False, indent=2)

    # ID ↔ 名称映射（记忆文本用名称存储）
    id_to_name = {p.id: p.name for p in personas}
    all_ids = [p.id for p in personas]

    # 创建角色 Agent（带记忆上下文）
    agents = []
    for p in personas:
        other_names = [id_to_name[oid] for oid in all_ids if oid != p.id]
        memory_ctx = build_memory_context(mem, p.id, other_names, top_k=3)
        system_prompt = p.system_prompt(memory_context=memory_ctx, mode_config=mode_config)

        agent = AssistantAgent(
            name=p.name,
            model_client=model_client,
            system_message=system_prompt,
            description=f"{p.avatar_title}（{p.occupation}）",
            output_content_type=DialogueOutput,
            output_content_type_format="{public_text}",
            model_client_stream=False,
        )
        agents.append(agent)
        has_mem = "有" if memory_ctx else "无"
        print(f"  ✓ Agent: {p.name} (记忆: {has_mem})")

    # 创建 GroupChat
    total_turns = rounds * len(personas)
    # 注册自定义消息类型（AutoGen 0.7.5 要求）

    # Token 预算追踪
    TOKEN_BUDGET = 50000       # 总预算 (deepseek-chat 64k, 留 14k 余量)
    TOKEN_BUDGET_WARN = 0.80   # 80% 时缩减知识检索
    TOKEN_BUDGET_HALT = 0.90   # 90% 时提前结束
    estimated_tokens = 0
    knowledge_topk = 3         # 可动态调整的知识检索数量
    budget_halted = False

    # 情绪追踪：声明 emotion_state 字典
        # 好感度矩阵初始化
    agent_names = [p.name for p in personas]
    affinity_tracker = AffinityTracker(agent_names)

    # 情绪追踪：每个角色的衰减后情绪 + 基础 System Prompt
    emotion_state = {}
    for p in personas:
        other_ids = [pp.id for pp in personas if pp.id != p.id]
        mem_ctx = build_memory_context(mem, p.id, [pid for pid in [pp.id for pp in personas] if pid != p.id], top_k=3)
        base_sp = p.system_prompt(memory_context=mem_ctx, mode_config=mode_config)
        emotion_state[p.name] = {
            "valence": 0.10, "arousal": 0.30, "dominance": 0.50,
            "base_prompt": base_sp,
        }
    # 初始化 agent _system_message（含基线情绪）
    # 知识检索引擎（首次运行构建索引，后续从缓存加载）
    # 知识目录映射（必须在使用前定义）
    knowledge_dir_map = {}
    pool_dirs = ["Finance_Capital", "Humanities_Legal", "Tech_Elites",
                 "Grassroots_Practitioners", "Extreme", "Youth", "Special_Populations"]
    for pp in personas:
        for cat in pool_dirs:
            kdir = os.path.join(VAULT_ROOT, "01_Persona_Pool", cat, f"{pp.name}_Knowledge")
            if os.path.isdir(kdir):
                knowledge_dir_map[pp.name] = kdir
                break

    knowledge_mgr = KnowledgeManager()
    # 为所有参会角色构建知识索引
    for pp in personas:
        kdir = knowledge_dir_map.get(pp.name, "")
        if kdir:
            knowledge_mgr.get_or_build(pp.name, kdir)

    # 行为协调引擎
    behavior_coord = BehaviorCoordinator()

    # 梯度知识边界引擎
    kb = KnowledgeBoundary()

    # 子意识引擎
    sub_engine = SubpersonalityEngine()
    persona_map = {p.name: p for p in personas}
    other_interests_map = {
        p.name: p.raw.get("knowledge_sources", {}).get("interest_domain", "")
        for p in personas
    }

    for agent in agents:
        if agent.name in emotion_state:
            es = emotion_state[agent.name]
            emo_ctx = format_emotion_context(es["valence"], es["arousal"], es["dominance"])
            agent._system_message = f"{es['base_prompt']}\n\n{emo_ctx}"
    from autogen_agentchat.messages import StructuredMessage
    StructuredDialogueMsg = StructuredMessage[DialogueOutput]

    # 构建 matrix_vectors 映射
    vectors = {p.name: p.matrix_vectors for p in personas}
    agent_names = [p.name for p in personas]

    # 创建自定义发言调度器
    # OCEAN profiles for interruption + extreme agent quotas
    oceon_profiles = {p.name: p.ocean for p in personas}
    extreme_agents = ["零号"]  # 极端角色：每 refresh 周期最多 1 次

    selector_func = create_selector_func(
        agent_names,
        matrix_vectors_all=vectors,
        neutral_agent=agent_names[0] if agent_names else None,
        quota_per_agent=3,
        oceon_profiles=oceon_profiles,
        extreme_agents=extreme_agents,
    )

    group_chat = SelectorGroupChat(
        participants=agents,
        model_client=model_client,
        selector_func=selector_func,
        allow_repeated_speaker=False,
        max_turns=total_turns,
        custom_message_types=[StructuredDialogueMsg],
    )

    # 运行
    turn_count = 0
    full_log: List[dict] = []

    # 跨场议题检索: 从历史摘要中找相似议题
    cross_dir = os.path.join(VAULT_ROOT, "04_Cross_Sessions")
    related_context = ""
    if os.path.isdir(cross_dir):
        past_summaries = []
        for fname in os.listdir(cross_dir):
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(cross_dir, fname), "r", encoding="utf-8") as _sf:
                        past_summaries.append(json.load(_sf))
                except Exception:
                    pass
        if past_summaries:
            # 简单关键词匹配找相似议题
            topic_keywords = set(re.findall(r'[\u4e00-\u9fff]{2,4}', topic))
            scored = []
            for ps in past_summaries:
                ps_topic = ps.get("topic", "")
                ps_kw = set(re.findall(r'[\u4e00-\u9fff]{2,4}', ps_topic))
                overlap = topic_keywords & ps_kw
                if overlap:
                    scored.append((len(overlap), ps))
            scored.sort(key=lambda x: x[0], reverse=True)
            if scored:
                related = scored[:2]  # 最多 2 场相关
                related_context = "\n\n## 历史相关讨论\n"
                for score, ps in related:
                    consensus = ps.get("max_consensus", "")[:100]
                    related_context += f"\n- [{ps.get('timestamp', '')[:10]}] **{ps.get('topic', '')}**: {consensus}"
                    if ps.get("emergent_insights"):
                        related_context += f"\n  关键洞察: {ps['emergent_insights'][0][:80]}"

    initial_message = (
        f"{related_context}\n\n【圆桌讨论开始】\n\n议题：**{topic}**\n\n"
        f"请各位从自己的专业视角发表看法。每人发言时先做内心分析再公开表达。"
        f"注意保持角色一致性。"
    )

    try:
        async for message in group_chat.run_stream(task=initial_message):
            if isinstance(message, StructuredMessage):
                # Token 预算检查: 如果已触发 halt，跳过后续发言
                if budget_halted:
                    continue
                msg_content = message.content
                if isinstance(msg_content, DialogueOutput):
                    try:
                        turn_count += 1
                        full_log.append({
                            "turn": turn_count,
                            "speaker": message.source,
                            "avatar_title": "",
                            "inner_thought": msg_content.inner_thought,
                            "spoken_response": msg_content.spoken_response,
                            "action_tag": msg_content.action_tag,
                            "emotion": msg_content.updated_emotion.model_dump(),
                        })
                        print(f"  [#{turn_count}] {message.source}{msg_content.action_tag}")
                        print(f"    💬 {msg_content.spoken_response[:80]}...")
                        print(f"    📊 {msg_content.updated_emotion.label}")
                        # 断点写入：每轮结束后保存完整状态
                        try:
                            with open(ckpt_path, "w", encoding="utf-8") as _cf:
                                json.dump({
                                    "session_id": session_id, "topic": topic,
                                    "personas": [p.name for p in personas],
                                    "rounds": rounds, "turns_completed": turn_count,
                                    "log": full_log, "status": "in_progress",
                                    "updated_at": datetime.now().isoformat(),
                                }, _cf, ensure_ascii=False, indent=2)
                        except Exception:
                            pass  # 断点写入失败不阻塞主流程
                        # 写入记忆层
                        # PAD 情绪衰减
                        if message.source in emotion_state:
                            llm_v = msg_content.updated_emotion.valence
                            llm_a = msg_content.updated_emotion.arousal
                            llm_d = msg_content.updated_emotion.dominance
                            decayed_v, decayed_a, decayed_d = decay_emotion(llm_v, llm_a, llm_d)
                            emotion_state[message.source] = {
                                **emotion_state[message.source],
                                "valence": decayed_v, "arousal": decayed_a, "dominance": decayed_d,
                            }
                            es = emotion_state[message.source]
                            emo_ctx = format_emotion_context(decayed_v, decayed_a, decayed_d)
                            emo_style = format_emotion_for_style(decayed_v, decayed_a, decayed_d)
                            style_block = f"\n{emo_style}" if emo_style else ""

                            # 构建好感度分数映射（供行为协调器使用）
                            aff_scores = {}
                            for other_name in agent_names:
                                if other_name != message.source:
                                    aff_scores[other_name] = affinity_tracker.get(message.source, other_name)

                            # 获取其他角色兴趣域
                            other_interests = [
                                other_interests_map.get(name, "")
                                for name in agent_names if name != message.source
                            ]

                            # 行为协调器综合注入（替代分散的 PAD/好感度/风格注入）
                            persona = persona_map.get(message.source)
                            if persona:
                                # 知识边界评估
                                kdir = knowledge_dir_map.get(message.source, "")
                                k_boundary = kb.assess(persona, topic, kdir) if kdir else None

                                # 子意识检测
                                last_opponent = [n for n in agent_names if n != message.source]
                                opponent = last_opponent[0] if last_opponent else ""
                                sub_biases = sub_engine.detect(
                                    persona, topic, decayed_a, decayed_v,
                                    opponent, turn_count,
                                )
                                sub_directive = sub_engine.format_directive(sub_biases)

                                behavior_directive = behavior_coord.compile(
                                    persona=persona,
                                    pad_valence=decayed_v,
                                    pad_arousal=decayed_a,
                                    pad_dominance=decayed_d,
                                    affinity_scores=aff_scores,
                                    topic=topic,
                                    other_names=[n for n in agent_names if n != message.source],
                                    other_interests=other_interests,
                                    knowledge_boundary_result=k_boundary,
                                    subpersonality_directive=sub_directive,
                                )
                            else:
                                behavior_directive = f"{emo_ctx}\n{emo_style or ''}"

                            aff_ctx = affinity_tracker.context_for(message.source)
                            aff_block = f"\n\n{aff_ctx}" if aff_ctx else ""

                            for ag in agents:
                                if ag.name == message.source:
                                    ag._system_message = f"{es['base_prompt']}\n\n{behavior_directive}{aff_block}"
                                    _bparts = behavior_directive.split('\n') if behavior_directive else ['']
                                    _bmode = _bparts[1] if len(_bparts) > 1 else (behavior_directive[:60] if behavior_directive else '无')
                                    print(f"    🧠 行为模式: {_bmode}")
                                    break
                            print(f"    🎭 PAD: V{llm_v:+.2f}→{decayed_v:+.2f} A{llm_a:.2f}→{decayed_a:.2f} D{llm_d:.2f}→{decayed_d:.2f}")

                        # 好感度更新
                        last_speaker_name = None
                        for rev_msg in reversed(full_log):
                            if isinstance(rev_msg, dict) and rev_msg.get('speaker') and rev_msg.get('speaker') != message.source:
                                last_speaker_name = rev_msg.get('speaker')
                                break
                        if last_speaker_name:
                            affinity_tracker.update(message.source, last_speaker_name, llm_v)
                            affinity_tracker.decay_all()

                        speaker_pid = ""
                        for _p in personas:
                            if _p.name == message.source:
                                speaker_pid = _p.id
                                break
                        if speaker_pid:
                            mem.add(
                                messages=format_turn_memory(
                                    speaker_name=message.source,
                                    persona_id=speaker_pid,
                                    spoken_response=msg_content.spoken_response,
                                    action_tag=msg_content.action_tag,
                                    emotion=msg_content.updated_emotion.model_dump(),
                                    session_id=session_id,
                                    round_num=turn_count,
                                ),
                                user_id=speaker_pid,
                                metadata={"session_id": session_id, "round": turn_count},
                            )

                    except Exception as e:
                        turn_count += 1
                        # 降级输出：API 故障时不中断辩论
                        fallback_thought = "（系统错误，本轮思考丢失）"
                        fallback_response = "抱歉，我暂时无法回应这一点。请继续。"
                        fallback_tag = "[短暂停顿]"
                        fallback_emotion = {"valence": 0.0, "arousal": 0.3, "dominance": 0.5, "label": "中性"}
                        full_log.append({
                            "turn": turn_count,
                            "speaker": message.source if hasattr(message, 'source') else "未知",
                            "avatar_title": "",
                            "inner_thought": fallback_thought,
                            "spoken_response": fallback_response,
                            "action_tag": fallback_tag,
                            "emotion": fallback_emotion,
                            "error_recovery": str(e)[:100],
                        })
                        print(f"  [#{turn_count}] {getattr(message, 'source', '?')}{fallback_tag} ⚠ 降级输出")
                        print(f"    💬 {fallback_response}")
                        print(f"    ❌ 错误: {str(e)[:80]}")

                    # Token 预算跟踪 (粗略估计: ~3000 tokens/turn)
                    estimated_tokens += 3000
                    usage_pct = estimated_tokens / TOKEN_BUDGET

                    # 80% 阈值: 缩减知识检索
                    if usage_pct >= TOKEN_BUDGET_WARN and knowledge_topk > 0:
                        knowledge_topk = max(0, knowledge_topk - 1)
                        print(f"    ⚡ Token 预算 {usage_pct:.0%}: 知识检索缩减至 top-{knowledge_topk}")

                    # 90% 阈值: 标记本轮为最后一轮
                    if usage_pct >= TOKEN_BUDGET_HALT and not budget_halted:
                        budget_halted = True
                        print(f"    ⛔ Token 预算 {usage_pct:.0%}: 本轮后提前结束")

            elif hasattr(message, 'content') and isinstance(message.content, str):
                if message.content != initial_message and "圆桌讨论开始" not in message.content:
                    print(f"  [系统] {message.content[:80]}")
    except Exception as e:
        print(f"\n  ❌ GroupChat 异常: {e}")
        import traceback

    # 补全 avatar_title（从 persona 查找）
    # 记忆层总结
    for p in personas:
        all_mems = mem.get_all(user_id=p.id)
        print(f"  📝 {p.name}: {len(all_mems)} 条累计记忆")

    # Token 统计
    model_info = model_client.model_info
    usage = model_client.actual_usage()
    print(f"\n  📊 Token 统计: 输入 {usage.prompt_tokens:,} / 输出 {usage.completion_tokens:,} / 总计 {usage.prompt_tokens + usage.completion_tokens:,}")
    print(f"     模型: {DEEPSEEK_MODEL}")

    name_to_title = {p.name: p.avatar_title for p in personas}
    for entry in full_log:
        entry["avatar_title"] = name_to_title.get(entry["speaker"], "")

    # 正常结束：删除 checkpoint
    try:
        if os.path.exists(ckpt_path):
            os.remove(ckpt_path)
    except Exception:
        pass

    print(f"\n  AutoGen 编排完成: {turn_count}/{total_turns} 次发言")
    return full_log

# ============================================================
# 场后 1v1 复盘
# ============================================================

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
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")
    for p, opponent in [(persona_a, persona_b), (persona_b, persona_a)]:
        kdir = (knowledge_dirs or {}).get(p.name, "")
        if kdir:
            fname = f"{date_str}_交锋_{opponent.name}_{topic[:15]}.md"
            fpath = os.path.join(kdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(f"# 与 {opponent.name} 的交锋记忆\n\n**议题**: {topic}\n\n{duel_text}\n")

    return duel_text

# ============================================================
# 主持人总结 (使用 Instructor)
# ============================================================

def moderator_summarize(topic: str, log: List[dict]) -> ModeratorOutput:
    """LLM 主持人生成结构化总结"""
    import instructor as inst
    from openai import OpenAI

    client = inst.from_openai(
        OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL),
        mode=inst.Mode.JSON,
    )

    convo_text = "\n\n".join(
        f"[#{e['turn']}] {e['speaker']}（{e['avatar_title']}）{e['action_tag']}：{e['spoken_response']}"
        for e in log
    )

    prompt = f"""你是圆桌讨论的主持人。以下是一场关于"{topic}"的辩论记录。请生成结构化总结。

## 辩论记录
{convo_text}

## 要求
- max_consensus: 所有角色一致认同的点（一句话）
- core_clashes: 核心分歧列表，每个格式为 "[角色A]:[vs角色B]:[分歧主题与各自立场]"
- emergent_insights: 突破性灵感，每条格式 "[描述] (提议者: [名字])"
- golden_quotes: 角色金句，每条格式 '[名字]: "原话"'
- actionable_items: 可执行方向列表
"""

    return client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        response_model=ModeratorOutput,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1500,
        temperature=0.5,
    )

# ============================================================
# 会议笔记生成
# ============================================================

def generate_meeting_notes(
    topic: str, personas: List[Persona], log: List[dict],
    summary: ModeratorOutput, output_dir: str,
    eval_result=None,
) -> str:
    session_name = re.sub(r'[^\w\s-]', '', topic)[:30].strip()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    session_dir = os.path.join(
        output_dir,
        f"{datetime.now().strftime('%Y%m%d-%H%M')}_{session_name}"
    )
    os.makedirs(session_dir, exist_ok=True)

    persona_list = "、".join(p.name for p in personas)

    clashes_md = "\n".join(f"  - {c}" for c in summary.core_clashes) if summary.core_clashes else "  - （无明显分歧）"
    insights_md = "\n".join(f"1. **[灵感 {i+1:02d}]**：{insight}" for i, insight in enumerate(summary.emergent_insights)) if summary.emergent_insights else "1. （无）"
    quotes_md = "\n".join(f"- {q}" for q in summary.golden_quotes) if summary.golden_quotes else "- （无）"
    actions_md = "\n".join(f"- [ ] {item}" for item in summary.actionable_items) if summary.actionable_items else "- [ ] （待补充）"

    notes = f"""# ［圆桌会议记录］主题：{topic}

**日期**：{timestamp}  |  **主持人**：硅基引导者  |  **参会角色**：{persona_list}

---

## 1. 核心共识与碰撞断层

- 🤝 **最大共识**：{summary.max_consensus}
- ⚡ **核心分歧点**：
{clashes_md}

## 2. 💡 涌现灵感矩阵

> *以下为碰撞中产生的非典型创意／突破性观点：*

{insights_md}

## 3. 📝 角色发言金句与立场记录

{quotes_md}

## 4. 🏁 结论与后续可执行方向

{actions_md}

---

*由硅基纸片人圆桌系统自动生成 · AutoGen GroupChat 编排 · {MAX_ROUNDS} 轮 · 共 {len(log)} 次发言*
"""
    fpath = os.path.join(session_dir, "Meeting_Notes.md")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(notes)

    # JSON 日志（含评估分数）
    log_path = os.path.join(session_dir, "debate_log.json")
    log_data = {
        "topic": topic, "timestamp": timestamp,
        "personas": [p.name for p in personas],
        "rounds": MAX_ROUNDS, "turns": len(log),
        "engine": "AutoGen GroupChat + DeepSeekChatCompletionClient",
        "log": log, "summary": summary.model_dump(),
    }
    # 追加评估分数（如果已生成）
    if eval_result:
        log_data["evaluation"] = eval_result.model_dump()
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)

    # Obsidian 写回
    vault_path = os.path.join("02_Active_Sessions", os.path.basename(session_dir), "Meeting_Notes.md")
    if write_to_vault(vault_path, notes):
        print(f"  📡 Obsidian REST API 写回成功")

    # 跨场议题关联: 保存辩论摘要到索引目录
    cross_session_dir = os.path.join(VAULT_ROOT, "04_Cross_Sessions")
    os.makedirs(cross_session_dir, exist_ok=True)
    summary_data = {
        "topic": topic,
        "timestamp": timestamp,
        "personas": [p.name for p in personas],
        "max_consensus": summary.max_consensus,
        "core_clashes": summary.core_clashes[:3] if summary.core_clashes else [],
        "emergent_insights": summary.emergent_insights[:3] if summary.emergent_insights else [],
        "session_dir": os.path.basename(session_dir),
    }
    summary_path = os.path.join(cross_session_dir, f"{os.path.basename(session_dir)}.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=2)

    return fpath

# ============================================================
# 主入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="硅基纸片人圆桌讨论系统 AutoGen 版")
    parser.add_argument("topic", nargs="?", default="AI 是否会加剧社会不平等？")
    parser.add_argument("--personas", "-p", default=None)
    parser.add_argument("--rounds", "-r", type=int, default=MAX_ROUNDS)
    parser.add_argument("--list-personas", action="store_true")
    parser.add_argument("--list-modes", action="store_true", help="列出所有可用会议模式")
    parser.add_argument("--mode", "-m", default="debate", help="会议模式: debate, brainstorm, visionary, crisis, interview, bookclub")
    parser.add_argument("--material", help="读书讨论材料路径（bookclub 模式使用）")
    args = parser.parse_args()

    all_personas = load_all_personas(VAULT_ROOT)
    if args.list_modes:
        modes = list_modes()
        print(f"\n可用会议模式 ({len(modes)}):\n")
        for m in modes:
            sel = m.selector_strategy
            print(f"  [{m.mode_id}] {m.mode_name}")
            print(f"       {m.description}")
            print(f"       选人: {sel} | 参与: {m.min_participants}-{m.max_participants} 人")
        print()
        return

    if args.list_personas:
        print(f"角色池 ({len(all_personas)} 人):")
        for p in all_personas:
            print(f"  [{p.id}] {p.name} — {p.avatar_title}")
        return

    if not all_personas:
        print("❌ 未找到任何角色卡。")
        sys.exit(1)

    # 加载会议模式配置
    mode_config = load_mode(args.mode)
    if mode_config is None:
        print(f"❌ 未知模式: {args.mode}")
        print(f"   可用模式: {', '.join(m.mode_id for m in list_modes())}")
        sys.exit(1)
    print(f"\n📋 会议模式: {mode_config.mode_name} ({mode_config.mode_id})")
    print(f"   策略: {mode_config.selector_strategy} | 参与: {mode_config.min_participants}-{mode_config.max_participants} 人")

    # 材料输入（bookclub 模式）
    if args.material:
        if os.path.isfile(args.material):
            with open(args.material, "r", encoding="utf-8") as _mf:
                material_text = _mf.read()
            print(f"   📖 材料: {args.material} ({len(material_text)} 字)")
        else:
            print(f"   ⚠ 材料文件不存在: {args.material}")

    # 冷却追踪器
    tracker_path = os.path.join(VAULT_ROOT, "00_System_Specs", "session_tracker.json")
    cooldown = CooldownTracker(tracker_path)

    # 知识目录映射（角色名 → _Knowledge/ 路径）-- 供 reflection save 使用
    knowledge_dir_map = {}
    pool_cats = ["Finance_Capital", "Humanities_Legal", "Tech_Elites",
                 "Grassroots_Practitioners", "Extreme", "Youth", "Special_Populations"]
    for p in all_personas:
        for cat in pool_cats:
            kdir = os.path.join(VAULT_ROOT, "01_Persona_Pool", cat, f"{p.name}_Knowledge")
            if os.path.isdir(kdir):
                knowledge_dir_map[p.name] = kdir
                break

    # 客座专家状态初始化
    is_guest_session = False
    guest_persona = None

    # Interview模式: 预设host (默认生成临时中立主持)
    host_persona = None
    if args.mode == "interview":
        host_name = args.host.strip() if hasattr(args, "host") and args.host else ""
        if host_name and host_name.lower() != "neutral":
            # 用户指定了角色池内角色当主持
            host_persona = next((p for p in all_personas if p.name == host_name), None)
            if host_persona:
                print(f"  🎤 主持人: {host_persona.display_name}")
            else:
                print(f"  X 未找到主持人: {host_name}, 使用中立主持")
                host_name = ""
        
        if not host_persona:
            # 默认: 生成临时中立主持
            from persona_loader import Persona
            neutral_prompt = f"""你是一位专业的中立圆桌访谈主持人。议题: {args.topic}。
职责: 提问、追问、引导、串联不同被访者的观点。不表达自己的立场。
风格: 探询式、开放、不做判断。每次发言以问题结束。"""
            host_persona = Persona(
                id="HOST-NEUTRAL", name="硅基引导者", avatar_title="中立主持",
                occupation="圆桌访谈主持人",
                ocean={"openness": 0.9, "conscientiousness": 0.8, "extraversion": 0.7, "agreeableness": 0.85, "neuroticism": 0.2},
                matrix_vectors={},
                tone_narrative="中立、探询、温和而精准。不站队不评判，追问是为了帮听众理解而非攻击。",
                focus_anchor="引导被访者深入表达——好的问题比好的答案更有价值",
                blindspot_narrative="对各领域的专业知识了解有限——但这不是缺点，是主持人的立场",
                debate_style="Probing: 追问; Connecting: 串联; Reframing: 换角度再问",
                domain_expertise=["提问技巧", "深度访谈", "信息整合"],
                domain_blindspots=["各专业领域的深度知识"],
                raw={"basic_profile": {"age": "N/A", "occupation": "主持人"},
                      "knowledge_sources": {"primary_domain": "Interview_Host", "interest_domain": ""}},
            )
            print(f"  🎤 主持人: 中立主持 (临时生成)")

    if args.personas:
        ids = [s.strip() for s in args.personas.split(",")]
        personas = [p for p in all_personas if p.id in ids]
        if not personas:
            print(f"❌ 未找到指定角色: {args.personas}")
            sys.exit(1)
    else:
        # 冷却过滤
        excluded_ids = cooldown.get_excluded_ids()
        available_pool = [p for p in all_personas if p.id not in excluded_ids]
        if len(available_pool) < 3:
            print(f"  ⚠ 冷却过滤后仅剩 {len(available_pool)} 人，放宽冷却限制")
            available_pool = all_personas
        else:
            cooled = cooldown.get_cooldown_status(list(excluded_ids))
            if cooled:
                print(f"  🧊 冷却中: {cooled}")

        # 自动三层筛选
        # 从模式配置读取参与人数（默认3人）
        k = min(mode_config.max_participants if mode_config else 3, len(available_pool))
        # Interview模式: host已占一个名额
        if host_persona and host_persona in available_pool:
            available_pool = [p for p in available_pool if p.id != host_persona.id]
            k = min(k - 1, len(available_pool)) if k > 1 else k
        personas = select_personas(args.topic, available_pool, k=k, verbose=True, mode_config=mode_config)
        # Interview模式: host排第一
        if host_persona:
            personas = [host_persona] + [p for p in personas if p.id != host_persona.id]

        # 检查是否需要客座专家
        max_rel = max(available_pool, key=lambda p: personas[0].id == p.id)
        # Get the actual max relevance from the selector
        pool_names = [p.name for p in available_pool]
        # 快速检查：如果选出的角色与议题匹配度低 → 触发客座专家
        if k == 3 and len(personas) > 0:
            # 用 select_personas 内置的评分判断（缩略版）
            from persona_selector import _score_relevance
            scores = _score_relevance(args.topic, all_personas)
            max_score = max(scores.values()) if scores else 0
            if max_score < 6.0:
                guest = generate_guest(args.topic, max_score, [p.name for p in all_personas])
                if guest:
                    # 替换相关性最低的池内角色
                    pool_scores = {p.id: scores.get(p.id, 0) for p in personas}
                    worst = min(personas, key=lambda p: pool_scores.get(p.id, 0))
                    personas = [p for p in personas if p.id != worst.id] + [guest]
                    is_guest_session = True
                    guest_persona = guest
                    print(f"  🎓 客座专家加入: {guest.name} ({guest.avatar_title})")
                    # 生成客座专家的知识片段
                    try:
                        kg_count = generate_guest_knowledge(guest, args.topic, VAULT_ROOT)
                        if kg_count > 0:
                            print(f"    📚 已生成 {kg_count} 篇专家知识片段")
                    except Exception as e:
                        print(f"    ⚠ 知识生成失败: {e}")

    # 记录本场参会
    # 排除临时客座专家
    fixed_ids = [p.id for p in personas if not getattr(p.raw, 'is_guest', False) and not p.id.startswith('G-')]
    cooldown.record_session(args.topic, fixed_ids, mode_id=args.mode)

    # 评估驱动的冷却调整（高质量辩论 → 缩短冷却）
    def apply_quality_cooldown(cooldown_obj, eval_result, fixed_ids):
        if eval_result is None:
            return
        avg_score = (
            eval_result.argument_quality.score +
            eval_result.persona_consistency.score +
            eval_result.interaction_depth.score +
            eval_result.viewpoint_diversity.score +
            eval_result.information_density.score
        ) / 5.0
        if avg_score >= 7.0:
            for pid in fixed_ids:
                current = cooldown_obj.data["cooldown_counts"].get(pid, 2)
                cooldown_obj.data["cooldown_counts"][pid] = max(0, current - 1)
            cooldown_obj._save()
            print(f"  ⭐ 辩论质量 {avg_score:.1f}/10 → 冷却-1")

    print("=" * 60)
    print(f"  硅基纸片人圆桌系统 — AutoGen GroupChat 编排")
    print(f"  议题: {args.topic}")
    print(f"  角色: {', '.join(p.display_name for p in personas)} ({len(personas)} 人)")
    print(f"  引擎: AutoGen SelectorGroupChat + 自定义 selector_func")
    print(f"  轮数: {args.rounds} × {len(personas)} 人")
    print("=" * 60)

    # 0. 检查断点文件
    ckpt_dir = os.path.join(VAULT_ROOT, "03_Checkpoints")
    if os.path.isdir(ckpt_dir):
        orphans = [f for f in os.listdir(ckpt_dir) if f.endswith(".json")]
        if orphans:
            print(f"\n  ⚠ 发现 {len(orphans)} 个未恢复的断点:")
            for o in sorted(orphans):
                cpath = os.path.join(ckpt_dir, o)
                try:
                    with open(cpath, "r", encoding="utf-8") as _cf:
                        cdata = json.load(_cf)
                    topic_s = cdata.get("topic", "?")
                    turns_s = cdata.get("turns_completed", 0)
                    created_s = cdata.get("created_at", "")[:19]
                    print(f"    [{created_s}] {topic_s} — {turns_s} 轮已完成")
                except Exception:
                    print(f"    {o} (无法读取)")
            print(f"\n  恢复方法: python recover_checkpoint.py {orphans[0].replace('.json', '')}")
            print(f"  或手动删除: rm {ckpt_dir}/*.json\n")

    # 1. AutoGen 辩论
    print("\n--- AutoGen GroupChat 辩论 ---")
    log = asyncio.run(run_debate_autogen(args.topic, personas, args.rounds, mode_config=mode_config, material_text=material_text if args.material else ""))
    if not log:
        print("❌ 辩论失败。")
        sys.exit(1)

    # 2. 主持人总结
    print("\n--- 主持人总结 ---")
    try:
        summary = moderator_summarize(args.topic, log)
        print(f"  最大共识: {summary.max_consensus[:80]}...")
        print(f"  核心分歧: {len(summary.core_clashes)} 个")
        print(f"  涌现灵感: {len(summary.emergent_insights)} 条")
    except Exception as e:
        print(f"  ❌ 总结失败: {e}")
        sys.exit(1)

    # 3. Session-End Reflection
    print("\n--- 角色反思 (Smallville Reflection) ---")
    reflections = []
    for p in personas:
        try:
            r = generate_reflection(
                persona_name=p.name,
                avatar_title=p.avatar_title,
                debate_log=log,
                topic=args.topic,
            )
            reflections.append(r)
            print(format_reflection_for_display(r))

            # 保存反思洞察为 Knowledge 文件 (B 方案主存储)
            kdir = knowledge_dir_map.get(p.name, "")
            if kdir and (r.cognitive_patterns or r.insights or r.growth_edges):
                session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
                saved_files = []
                try:
                    fpath = save_reflection_to_knowledge(
                        r, p.name, kdir, args.topic, session_id
                    )
                    saved_files.append(os.path.basename(fpath))
                    print(f"    💾 成长洞察已保存: {os.path.basename(fpath)}")
                except Exception as e:
                    print(f"    ⚠ 保存失败: {e}")

                # 更新 YAML growth_log 指针
                key_themes = r.cognitive_patterns[:2] + r.growth_edges[:1]
                try:
                    cooldown.update_yaml_growth_log(
                        p.id, p.name, VAULT_ROOT, args.topic,
                        saved_files, key_themes,
                    )
                except Exception as e:
                    print(f"    ⚠ YAML 更新失败: {e}")

            # 记录成长 (cooldown 内部记录)
            if r.cognitive_patterns or r.growth_edges:
                cooldown.record_growth(p.id, p.name, r.cognitive_patterns, r.growth_edges)
        except Exception as e:
            print(f"  ⚠ {p.name} 反思失败: {e}")

    # 客座专家晋升检查
    if is_guest_session and guest_persona:
        try:
            eval_check = evaluate_debate(args.topic, log, [p.name for p in personas], mode_config=mode_config)
            if eval_check.persona_consistency.score >= 7.0:
                promote_guest(guest_persona, VAULT_ROOT)
        except:
            pass

    # 4. LLM-as-Judge 辩论评估
    eval_result = None
    print("\n--- 辩论质量评估 ---")
    try:
        eval_result = evaluate_debate(args.topic, log, [p.name for p in personas], mode_config=mode_config)
        print(format_eval_display(eval_result))
    except Exception as e:
        print(f"  ⚠ 评估失败: {e}")

    # 4.5 场后 1v1 复盘: 选核心分歧最大的两个角色交锋
    if len(personas) >= 2 and summary.core_clashes:
        from collections import Counter
        clash_text = " ".join(summary.core_clashes)
        name_counts = Counter()
        for p in personas:
            name_counts[p.name] = clash_text.count(p.name)
        top_two = name_counts.most_common(2)
        if len(top_two) >= 2:
            name_to_p = {p.name: p for p in personas}
            pair = (name_to_p[top_two[0][0]], name_to_p[top_two[1][0]])
            print(f"\n--- 场后 1v1 复盘: {pair[0].name} vs {pair[1].name} ---")
            try:
                session_dir_1v1 = os.path.join(VAULT_ROOT, "02_Active_Sessions",
                    f"{datetime.now().strftime('%Y%m%d-%H%M')}_1v1_{pair[0].name[:2]}{pair[1].name[:2]}")
                duel_result = asyncio.run(run_1v1_postmortem(
                    args.topic, pair[0], pair[1], log, session_dir_1v1,
                    knowledge_dirs=knowledge_dir_map,
                ))
                print(f"  ✅ 1v1 交锋已保存: {len(duel_result)} 字")
            except Exception as e:
                print(f"  ⚠ 1v1 复盘失败: {e}")

    # 5. 会议笔记
    print("\n--- 会议笔记 ---")
    session_dir = os.path.join(VAULT_ROOT, "02_Active_Sessions")
    notes_path = generate_meeting_notes(args.topic, personas, log, summary, session_dir, eval_result=eval_result)
    print(f"  会议笔记: {notes_path}")

    print(f"\n{'='*60}")
    print(f"  ✅ AutoGen 编排圆桌完成 → {notes_path}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
