"""硅基纸片人圆桌讨论系统 — 主持人总结 + 会议笔记生成"""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import List

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from data_models import ModeratorOutput
from obsidian_client import write_to_vault
from persona_loader import Persona

VAULT_ROOT = str(Path(__file__).parent / "Vault")
MAX_ROUNDS = 5


def moderator_summarize(topic: str, log: List[dict], mode_config=None) -> ModeratorOutput:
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

    # Q4: 模式特定主持人 prompt
    mode_id = mode_config.mode_id if mode_config else "debate"
    PROMPTS = {
        "debate": ("你是圆桌辩论的主持人。", "所有角色一致认同的点（一句话）", "核心分歧 [角色A vs 角色B: 分歧主题与各自立场]", "突破性灵感 [描述] (提议者: [名字])", "角色金句 '[名字]: \"原话\"'", "可执行方向"),
        "brainstorm": ("你是头脑风暴的引导者。目标是产生尽可能多的点子。", "最有潜力的方向（一句话）", "互补点子配对 [角色A + 角色B: 如何组合]", "最疯狂但有启发的点子 [描述] (提议者: [名字])", "最佳金句 '[名字]: \"原话\"'", "TOP3 原型化方向"),
        "crisis": ("你是危机推演的协调者。", "最被低估的脆弱点（一句话）", "连锁反应链 [触发 → 二阶 → 三阶: 描述]", "被忽略的风险 [描述] (识别者: [名字])", "关键警告 '[名字]: \"原话\"'", "缓解方案优先级"),
        "visionary": ("你是务虚会议的引导者。目标是不追求结论地探索。", "涌现的核心主题（一句话）", "未解决的张力 [框架A vs 框架B: 各自立场]", "新框架/新视角 [描述] (引入者: [名字])", "最值得追问的问题 '[名字]: \"问题\"'", "后续探索方向", "本场涌现的新分析框架 [名称]: [简要说明]"),
        "interview": ("你是圆桌访谈的总结者。", "核心洞察（一句话）", "被访者观点对比 [角色A vs 角色B: 核心立场]", "意外发现 [描述] (发现者: [名字])", "难忘回答 '[名字]: \"原话\"'", "后续追问方向"),
        "bookclub": ("你是读书讨论的总结者。", "共享解读（一句话）", "分歧解读 [角色A vs 角色B: 不同角度]", "意外视角 [描述] (提出者: [名字])", "文本锚点 '[名字]: \"引文\"'", "延伸阅读方向"),
    }
    pmt = PROMPTS.get(mode_id, PROMPTS["debate"])

    prompt = f"""{pmt[0]}以下是一场关于"{topic}"的讨论记录。请生成结构化总结。

## 讨论记录
{convo_text}

## 要求
- max_consensus: {pmt[1]}
- core_clashes: {pmt[2]}（列表，2-4条）
- emergent_insights: {pmt[3]}（列表，2-4条）
- golden_quotes: {pmt[4]}（列表，2-4条）
- actionable_items: {pmt[5]}（列表，3-5条）
- novel_frameworks: {pmt[6] if len(pmt) > 6 else "新分析框架（可选，仅 visionary 模式）"}（列表，0-4条）
"""

    return client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        response_model=ModeratorOutput,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1500,
        temperature=0.5,
    )


def generate_meeting_notes(
    topic: str, personas: List[Persona], log: List[dict],
    summary: ModeratorOutput, output_dir: str,
    eval_result=None, mode_config=None,
) -> str:
    session_name = re.sub(r'[^\w\s-]', '', topic)[:30].strip()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    session_dir = os.path.join(
        output_dir,
        f"{datetime.now().strftime('%Y%m%d-%H%M')}_{session_name}"
    )
    os.makedirs(session_dir, exist_ok=True)

    mode_id = mode_config.mode_id if mode_config else "debate"
    mode_name = mode_config.mode_name if mode_config else "辩论"

    LABELS = {
        "debate":     ("核心共识与碰撞断层", "最大共识", "核心分歧点", "涌现灵感矩阵", "角色发言金句", "结论与后续可执行方向"),
        "brainstorm": ("点子聚类与交叉连接",   "最有潜力方向",   "互补点子配对",   "最疯狂但有启发的点子", "最佳金句", "TOP3 原型化方向"),
        "crisis":     ("关键风险与连锁反应",   "最被低估的脆弱点", "连锁反应链",     "被忽略的风险",         "关键警告", "缓解方案优先级"),
        "visionary":  ("涌现主题与开放问题",   "核心主题",        "未解决的张力",     "新框架/新视角",        "值得追问", "后续探索方向"),
        "interview":  ("核心洞察与观点对撞",   "核心洞察",        "被访者观点对比",   "意外发现",             "难忘回答", "后续追问"),
        "bookclub":   ("多视角解读矩阵",       "共享解读",        "分歧解读",         "意外视角",             "文本锚点", "延伸阅读"),
    }
    labels = LABELS.get(mode_id, LABELS["debate"])

    persona_list = "、".join(p.name for p in personas)

    clashes_md = "\n".join(f"  - {c}" for c in summary.core_clashes) if summary.core_clashes else "  - （无明显分歧）"
    insights_md = "\n".join(f"1. **[灵感 {i+1:02d}]**：{insight}" for i, insight in enumerate(summary.emergent_insights)) if summary.emergent_insights else "1. （无）"
    quotes_md = "\n".join(f"- {q}" for q in summary.golden_quotes) if summary.golden_quotes else "- （无）"
    actions_md = "\n".join(f"- [ ] {item}" for item in summary.actionable_items) if summary.actionable_items else "- [ ] （待补充）"

    notes = f"""# ［{mode_name}记录］主题：{topic}

**日期**：{timestamp}  |  **引导者**：硅基引导者  |  **参会角色**：{persona_list}

---

## 1. {labels[0]}

- {labels[1]}：{summary.max_consensus}
- {labels[2]}：
{clashes_md}

## 2. {labels[3]}

> *以下为本场{labels[3]}：*

{insights_md}

## 3. 📝 {labels[4]}与立场记录

{quotes_md}

## 4. {labels[5]}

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
