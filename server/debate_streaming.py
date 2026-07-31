# server/debate_streaming.py
import asyncio
from typing import List, Callable, Awaitable, Optional
from persona_loader import Persona
from mode_loader import ModeConfig

StreamCallback = Callable[[str, dict], Awaitable[None]]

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
    """在 executor 中运行 run_debate_autogen 并通过回调逐轮推送事件。"""
    from roundtable_autogen import run_debate_autogen

    total_turns = rounds * len(personas)
    loop = asyncio.get_running_loop()

    log = await loop.run_in_executor(
        None,
        lambda: asyncio.run(run_debate_autogen(
            topic, personas, rounds,
            mode_config=mode_config, material_text=material_text,
        ))
    )

    for i, entry in enumerate(log):
        if stop_event.is_set():
            break
        if pause_event.is_set():
            await pause_event.wait()

        turn_num = entry.get("turn", i + 1)
        round_num = (turn_num - 1) // len(personas) + 1

        await callback("turn_start", {
            "turn": turn_num, "speaker": entry.get("speaker", ""),
            "avatar_title": entry.get("avatar_title", ""),
            "round_current": round_num, "round_total": rounds,
        })

        inner = entry.get("inner_thought", "")
        if inner:
            await callback("inner_thought", {
                "turn": turn_num, "speaker": entry.get("speaker", ""),
                "thought": inner,
            })

        spoken = entry.get("spoken_response", "")
        await callback("spoken_response", {
            "turn": turn_num, "speaker": entry.get("speaker", ""),
            "text": spoken,
        })

        emotion_raw = entry.get("emotion", {})
        await callback("turn_end", {
            "turn": turn_num, "speaker": entry.get("speaker", ""),
            "action_tag": entry.get("action_tag", ""),
            "emotion": {
                "valence": emotion_raw.get("valence", 0.5),
                "arousal": emotion_raw.get("arousal", 0.5),
                "dominance": emotion_raw.get("dominance", 0.5),
            },
        })

        await callback("progress", {
            "turns_completed": turn_num, "turns_total": total_turns,
            "tokens_used": -1,
        })

    return log
