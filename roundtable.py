# -*- coding: utf-8 -*-
"""
硅基纸片人圆桌讨论系统 — V1 MVP
================================
数据流:
  Vault YAML 角色卡 → python-frontmatter 解析 → Instructor + DeepSeek 辩论
  → 主持人总结 → §14 模板会议笔记 → Vault/02_Active_Sessions/ 输出

用法:
  python roundtable.py "AI 是否会加剧社会不平等？"
  python roundtable.py --personas P-012,P-027 "议题文本"
"""

import argparse
import instructor
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from openai import OpenAI
from pydantic import BaseModel, Field

from persona_loader import load_all_personas, Persona
from obsidian_client import write_to_vault

# ============================================================
# 0. 配置
# ============================================================

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
MAX_ROUNDS = 5
VAULT_ROOT = str(Path(__file__).parent / "Vault")

# ============================================================
# 1. Pydantic 模型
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


class ModeratorOutput(BaseModel):
    max_consensus: str = Field(description="所有角色一致认同的点")
    core_clashes: List[str] = Field(description="核心分歧，每个格式为 '[角色A]:[vs角色B]:[分歧主题与各自立场]'")
    emergent_insights: List[str] = Field(description="涌现灵感，每条格式为 '[描述] (提议者: [名字])'")
    golden_quotes: List[str] = Field(description="角色金句，每条格式为 '[名字]: \"[原话]\"'")
    actionable_items: List[str] = Field(description="可执行方向")

# ============================================================
# 2. 辩论编排
# ============================================================


def build_context(persona: Persona, topic: str, history: List[dict], is_first: bool) -> List[dict]:
    if is_first:
        user_msg = f"【圆桌讨论开始】\n议题：{topic}\n\n请从你的专业视角首先发表看法。"
    else:
        history_text = "\n\n".join(
            f"[{h['speaker']}] {h['action_tag']}：{h['spoken_response']}"
            for h in history
        )
        user_msg = (
            f"【发言历史】\n{history_text}\n\n"
            f"现在轮到你了。回应、反驳或补充前面发言者的观点。保持角色一致性。"
        )
    return [
        {"role": "system", "content": persona.system_prompt()},
        {"role": "user", "content": user_msg},
    ]


def run_debate(topic: str, personas: List[Persona]) -> List[dict]:
    """运行多轮圆桌辩论，返回完整发言日志"""
    client = instructor.from_openai(
        OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL),
        mode=instructor.Mode.JSON,
    )

    history: List[dict] = []
    full_log: List[dict] = []
    turn = 0
    errors = 0

    for rnd in range(MAX_ROUNDS):
        for persona in personas:
            turn += 1
            is_first = (turn == 1)
            messages = build_context(persona, topic, history, is_first)

            try:
                output: DialogueOutput = client.chat.completions.create(
                    model=DEEPSEEK_MODEL,
                    response_model=DialogueOutput,
                    messages=messages,
                    max_tokens=600,
                    temperature=0.8,
                )
                entry = {
                    "turn": turn, "round": rnd + 1, "speaker": persona.name,
                    "persona_id": persona.id, "avatar_title": persona.avatar_title,
                    "inner_thought": output.inner_thought,
                    "spoken_response": output.spoken_response,
                    "action_tag": output.action_tag,
                    "emotion": output.updated_emotion.model_dump(),
                }
                full_log.append(entry)
                history.append({
                    "speaker": persona.name,
                    "action_tag": output.action_tag,
                    "spoken_response": output.spoken_response,
                })
                print(f"  [#{turn}] {persona.name}{output.action_tag}")
                print(f"    💬 {output.spoken_response[:80]}...")
                print(f"    📊 {output.updated_emotion.label}")
            except Exception as e:
                errors += 1
                print(f"  ❌ [#{turn}] {persona.name} 失败: {e}")

    print(f"\n  发言: {turn - errors}/{turn} 成功")
    return full_log


# ============================================================
# 3. 主持人总结
# ============================================================


def moderator_summarize(topic: str, log: List[dict]) -> ModeratorOutput:
    """LLM 主持人生成结构化总结"""
    client = instructor.from_openai(
        OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL),
        mode=instructor.Mode.JSON,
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
- emergent_insights: 碰撞中产生的突破性灵感，每条格式 "[描述] (提议者: [名字])"
- golden_quotes: 角色金句，每条格式 '[名字]: "原话"'
- actionable_items: 可执行方向列表
"""

    output: ModeratorOutput = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        response_model=ModeratorOutput,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1500,
        temperature=0.5,
    )
    return output


# ============================================================
# 4. 会议笔记生成 (§14 模板)
# ============================================================


def generate_meeting_notes(
    topic: str,
    personas: List[Persona],
    log: List[dict],
    summary: ModeratorOutput,
    output_dir: str,
) -> str:
    """按 §14 模板生成 Markdown 会议笔记"""
    session_name = re.sub(r'[^\w\s-]', '', topic)[:30].strip()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    session_dir = os.path.join(output_dir, f"{datetime.now().strftime('%Y%m%d-%H%M')}_{session_name}")
    os.makedirs(session_dir, exist_ok=True)

    persona_list = "、".join(p.name for p in personas)

    # 核心分歧格式化
    clashes_md = "\n".join(
        f"  - {c}" for c in summary.core_clashes
    ) if summary.core_clashes else "  - （无明显分歧）"

    # 涌现灵感格式化
    insights_md = "\n".join(
        f"1. **[灵感 {i+1:02d}]**：{insight}"
        for i, insight in enumerate(summary.emergent_insights)
    ) if summary.emergent_insights else "1. （无）"

    # 金句格式化
    quotes_md = "\n".join(
        f"- {q}" for q in summary.golden_quotes
    ) if summary.golden_quotes else "- （无）"

    # 可执行项格式化
    actions_md = "\n".join(
        f"- [ ] {item}" for item in summary.actionable_items
    ) if summary.actionable_items else "- [ ] （待补充）"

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

*由硅基纸片人圆桌系统自动生成 · {MAX_ROUNDS} 轮辩论 · 共 {len(log)} 次发言*
"""
    fpath = os.path.join(session_dir, "Meeting_Notes.md")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(notes)

    # 同时保存完整对话日志
    log_path = os.path.join(session_dir, "debate_log.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump({
            "topic": topic, "timestamp": timestamp,
            "personas": [p.name for p in personas],
            "rounds": MAX_ROUNDS, "turns": len(log),
            "log": log,
            "summary": summary.model_dump(),
        }, f, ensure_ascii=False, indent=2)

    # 尝试通过 Obsidian REST API 写回（若 Obsidian 未运行则静默降级）
    vault_rel = os.path.relpath(fpath, output_dir)
    vault_path = os.path.join("02_Active_Sessions", os.path.basename(session_dir), "Meeting_Notes.md")
    if write_to_vault(vault_path, notes):
        print(f"  📡 Obsidian REST API 写回成功")

    return fpath


# ============================================================
# 5. 主入口
# ============================================================


def main():
    parser = argparse.ArgumentParser(description="硅基纸片人圆桌讨论系统")
    parser.add_argument("topic", nargs="?", default="AI 是否会加剧社会不平等？",
                        help="讨论议题")
    parser.add_argument("--personas", "-p", default=None,
                        help="角色 ID 列表，逗号分隔（默认全部）")
    parser.add_argument("--rounds", "-r", type=int, default=None,
                        help="辩论轮数（默认使用模块常量）")
    parser.add_argument("--list-personas", action="store_true",
                        help="列出所有可用角色并退出")
    args = parser.parse_args()

    if args.rounds is not None:
        # 通过 sys.modules 修改模块常量，避免 global 声明与默认参数冲突
        import sys
        sys.modules[__name__].MAX_ROUNDS = args.rounds

    # 加载角色
    all_personas = load_all_personas(VAULT_ROOT)
    if args.list_personas:
        print(f"角色池 ({len(all_personas)} 人):")
        for p in all_personas:
            print(f"  [{p.id}] {p.name} — {p.avatar_title} ({p.occupation})")
            vecs = ", ".join(f"{k}: {v:+.1f}" for k, v in p.matrix_vectors.items())
            print(f"       矩阵: {vecs}")
        return

    if not all_personas:
        print("❌ 未找到任何角色卡。请确保 Vault/01_Persona_Pool/ 下有 .md 文件。")
        sys.exit(1)

    # 筛选角色
    if args.personas:
        ids = [s.strip() for s in args.personas.split(",")]
        personas = [p for p in all_personas if p.id in ids]
        if not personas:
            print(f"❌ 未找到指定角色: {args.personas}")
            sys.exit(1)
    else:
        personas = all_personas[:3]  # V1 默认 3 人

    print("=" * 60)
    print(f"  硅基纸片人圆桌讨论系统 V1")
    print(f"  议题: {args.topic}")
    print(f"  角色: {', '.join(p.name for p in personas)} ({len(personas)} 人)")
    print(f"  轮数: {MAX_ROUNDS} × {len(personas)} 人 = {MAX_ROUNDS * len(personas)} 次")
    print("=" * 60)

    # 1. 辩论
    print("\n--- 辩论阶段 ---")
    log = run_debate(args.topic, personas)
    if not log:
        print("❌ 辩论失败，无有效发言。")
        sys.exit(1)

    # 2. 主持人总结
    print("\n--- 主持人总结 ---")
    try:
        summary = moderator_summarize(args.topic, log)
        print(f"  最大共识: {summary.max_consensus[:80]}...")
        print(f"  核心分歧: {len(summary.core_clashes)} 个")
        print(f"  涌现灵感: {len(summary.emergent_insights)} 条")
        print(f"  角色金句: {len(summary.golden_quotes)} 条")
    except Exception as e:
        print(f"  ❌ 总结失败: {e}")
        sys.exit(1)

    # 3. 生成会议笔记
    print("\n--- 会议笔记 ---")
    session_dir = os.path.join(VAULT_ROOT, "02_Active_Sessions")
    notes_path = generate_meeting_notes(args.topic, personas, log, summary, session_dir)
    print(f"  会议笔记: {notes_path}")

    print(f"\n{'='*60}")
    print(f"  ✅ 圆桌讨论完成 → {notes_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
