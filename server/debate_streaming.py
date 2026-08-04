# server/debate_streaming.py
"""流式辩论包装 — 在 AutoGen 消息循环中通过回调实时推送事件。"""
import asyncio, os, time, json
from typing import List, Callable, Awaitable, Optional
from persona_loader import Persona
from mode_loader import ModeConfig

StreamCallback = Callable[[str, dict], Awaitable[None]]

# 项目根目录
PROJECT_ROOT = os.path.join(os.path.dirname(__file__), '..')

async def run_debate_streaming(
    topic: str,
    personas: List[Persona],
    rounds: int,
    mode_config: Optional[ModeConfig],
    callback: StreamCallback,
    stop_event: asyncio.Event,
    pause_event: asyncio.Event,
    material_text: str = "",
) -> List[dict]:
    """在 AutoGen 消息循环中逐轮推送事件，支持暂停/停止。"""

    from autogen_agentchat.agents import AssistantAgent
    from autogen_agentchat.teams import SelectorGroupChat
    from autogen_agentchat.conditions import MaxMessageTermination
    from autogen_agentchat.messages import StructuredMessage
    from deepseek_client import DeepSeekChatCompletionClient
    from affinity_matrix import AffinityTracker
    from behavior_coordinator import BehaviorCoordinator
    from knowledge_boundary import KnowledgeBoundary
    from memory_store import MemoryStore, build_memory_context
    from pad_engine import decay_emotion, format_emotion_context, format_emotion_for_style
    from reflection import save_knowledge_gained, save_bias_state, save_interest_hints
    from evolution import save_to_evolution
    from knowledge_indexer import KnowledgeManager, KnowledgeIndex
    from cooldown_manager import CooldownTracker
    from select_speaker import create_selector_func
    from subpersonality import SubpersonalityEngine
    from config import DEEPSEEK_MODEL

    total_turns = rounds * len(personas)
    MAX_ROUNDS = rounds
    mode_id = mode_config.mode_id if mode_config else "debate"

    # ============================================================
    # 初始化（与 run_debate_autogen 相同）
    # ============================================================
    model_client = DeepSeekChatCompletionClient(model=DEEPSEEK_MODEL)
    affinity_tracker = AffinityTracker(personas)
    behavior_coordinator = BehaviorCoordinator(personas)
    kb = KnowledgeBoundary(personas)
    memory_store = MemoryStore()
    emotion_state = {}
    pad_state = {}
    subpersonality_engine = SubpersonalityEngine(personas)
    knowledge_manager = KnowledgeManager(personas)
    knowledge_index = KnowledgeIndex(personas)

    for p in personas:
        emotion_state[p.id] = {"valence": 0.5, "arousal": 0.3, "dominance": 0.5}
        pad_state[p.id] = {"valence": 0.5, "arousal": 0.3, "dominance": 0.5}

    # 创建 AutoGen agents
    agents = []
    selector_prompt = (
        "You are the discussion coordinator. "
        "Select the next speaker based on the conversation context. "
        "Ensure all participants get equal speaking opportunities.\n"
    )
    persona_names = [p.name for p in personas]
    persona_descriptions = []
    for p in personas:
        desc = p.system_prompt(mode_config=mode_config) if hasattr(p, 'system_prompt') else f"{p.name}: {p.avatar_title}"
        persona_descriptions.append(desc)
        agent = AssistantAgent(
            name=p.name,
            model_client=model_client,
            system_message=desc,
            description=f"{p.name} — {p.avatar_title}",
        )
        agents.append(agent)

    termination = MaxMessageTermination(max_messages=total_turns)

    group_chat = SelectorGroupChat(
        participants=agents,
        model_client=model_client,
        termination_condition=termination,
        selector_prompt=selector_prompt,
        allow_repeated_speaker=False,
    )

    initial_message = (
        f"Topic: {topic}\n"
        f"Participants: {', '.join(persona_names)}\n\n"
        f"开始讨论。"
    )
    if material_text:
        initial_message += f"\n\n参考材料:\n{material_text}"

    # ============================================================
    # 实时流式循环
    # ============================================================
    full_log: List[dict] = []
    turn_count = 0
    budget_halted = False
    convergence_halted = False
    CONVERGENCE_MIN_CHARS = 15
    CONVERGENCE_THRESHOLD = mode_config.convergence_threshold if mode_config else 3

    async for message in group_chat.run_stream(task=initial_message):
        if not isinstance(message, StructuredMessage):
            continue
        if budget_halted or convergence_halted:
            continue

        msg_content = message.content
        if not hasattr(msg_content, 'spoken_response'):
            continue

        # 检查暂停
        if pause_event.is_set():
            await pause_event.wait()

        # 检查停止
        if stop_event.is_set():
            break

        turn_count += 1
        round_num = (turn_count - 1) // len(personas) + 1

        # 推动情绪引擎
        try:
            pad_state = decay_emotion(pad_state, personas)
            emotion_state = {pid: {**v, **pad_state.get(pid, {})} for pid, v in emotion_state.items()}
        except Exception:
            pass

        entry = {
            "turn": turn_count,
            "speaker": message.source,
            "avatar_title": "",
            "inner_thought": msg_content.inner_thought,
            "spoken_response": msg_content.spoken_response,
            "action_tag": getattr(msg_content, 'action_tag', ''),
            "emotion": emotion_state.get(message.source, {"valence": 0.5, "arousal": 0.3, "dominance": 0.5}),
        }

        # 🔴 实时推送事件
        await callback("turn_start", {
            "turn": turn_count,
            "speaker": message.source,
            "avatar_title": "",
            "round_current": round_num,
            "round_total": rounds,
        })

        if msg_content.inner_thought:
            await callback("inner_thought", {
                "turn": turn_count,
                "speaker": message.source,
                "thought": msg_content.inner_thought,
            })

        await callback("spoken_response", {
            "turn": turn_count,
            "speaker": message.source,
            "text": msg_content.spoken_response,
        })

        await callback("turn_end", {
            "turn": turn_count,
            "speaker": message.source,
            "action_tag": getattr(msg_content, 'action_tag', ''),
            "emotion": {
                "valence": emotion_state.get(message.source, {}).get("valence", 0.5),
                "arousal": emotion_state.get(message.source, {}).get("arousal", 0.3),
                "dominance": emotion_state.get(message.source, {}).get("dominance", 0.5),
            },
        })

        await callback("progress", {
            "turns_completed": turn_count,
            "turns_total": total_turns,
            "tokens_used": -1,
        })

        full_log.append(entry)

    return full_log
