# -*- coding: utf-8 -*-
"""
Session-End Reflection — Smallville 风格角色反思
=====================================================
每场圆桌讨论结束后，对每位参会角色运行反思，生成高层次认知洞察。

流程（对应设计文档 §13.4）：
  1. 从对话日志提取该角色的全部发言
  2. LLM 生成 3 个 focal points（核心认知问题）
  3. 对每个 focal point，LLM 生成 insight + 锚定证据
  4. 返回结构化 ReflectionResult

用法:
  from reflection import generate_reflection
  result = generate_reflection(persona_name, debate_log, topic)
"""

import os
import instructor
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import List, Optional

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

class InsightItem(BaseModel):
    focal_point: str = Field(description="核心认知问题")
    insight: str = Field(description="从对话中提炼的高层抽象洞察")
    evidence: str = Field(description="锚定证据（具体发言轮次和内容）")

class BiasIntensityChange(BaseModel):
    bias_name: str = Field(description="偏见名称（如零和认知框架）")
    was_challenged: bool = Field(description="本场辩论中是否被相反观点挑战")
    intensity_change: str = Field(description="强度变化: unchanged, slightly_weakened, moderately_weakened, reinforced")
    evidence: str = Field(description="锚定证据")

class ReflectionResult(BaseModel):
    persona_name: str
    cognitive_patterns: List[str] = Field(
        description="该角色在辩论中展现的认知模式（如'系统性用资本话语重框架社会议题'）"
    )
    growth_edges: List[str] = Field(
        description="该角色的认知盲区或成长空间"
    )
    insights: List[InsightItem] = Field(
        description="3-5 条具体洞察，每条包含 focal point、insight、evidence"
    )
    knowledge_gained: List[str] = Field(
        default_factory=list,
        description="角色在本场辩论中从其他人那里学到的具体知识点。如果确实没有收获就留空"
    )
    bias_intensity_changes: List[BiasIntensityChange] = Field(
        default_factory=list,
        description="隐式偏见在本场辩论中的强度变化评估。只评估被触发且有变化的偏见"
    )
    new_interest_hints: List[str] = Field(
        default_factory=list,
        description="角色是否表现出对新领域的持续好奇心？记录为兴趣入口"
    )

def generate_reflection(
    persona_name: str,
    avatar_title: str,
    debate_log: List[dict],
    topic: str,
    api_key: str = DEEPSEEK_API_KEY,
    base_url: str = DEEPSEEK_BASE_URL,
    model: str = DEEPSEEK_MODEL,
) -> ReflectionResult:
    """
    对一位角色运行 Session-End Reflection。

    参数:
      persona_name: 角色名
      avatar_title: 角色头衔（如"硬科技硬核投资人"）
      debate_log: 完整发言日志（同 roundtable_autogen.py 中的 full_log）
      topic: 议题
    """
    client = instructor.from_openai(
        OpenAI(api_key=api_key, base_url=base_url),
        mode=instructor.Mode.JSON,
    )

    # 1. 提取该角色所有发言
    own_turns = [t for t in debate_log if t.get("speaker") == persona_name]
    if not own_turns:
        return ReflectionResult(
            persona_name=persona_name,
            cognitive_patterns=[],
            growth_edges=[],
            insights=[],
            knowledge_gained=[],
            bias_intensity_changes=[],
            new_interest_hints=[],
        )

    own_text = "\n\n".join(
        f"[#{t['turn']}] 内心：{t.get('inner_thought', '')[:200]}\n"
        f"公开：{t.get('spoken_response', '')[:200]}"
        for t in own_turns
    )

    # 2. 提取其他人对该角色的指名发言（作为外部视角）
    others_text = "\n\n".join(
        f"[#{t['turn']}] {t.get('speaker', '')}：{t.get('spoken_response', '')[:200]}"
        for t in debate_log
        if t.get("speaker") != persona_name
        and persona_name in (t.get("spoken_response", "") + t.get("inner_thought", ""))
    )[:1500]

    # 3. 构建反思 prompt
    prompt = f"""你是一位认知心理学家。请审视以下辩论记录，分析角色 **{persona_name}**（{avatar_title}）的认知模式。

## 辩论议题
{topic}

## {persona_name} 的全部发言
{own_text}

## 其他角色对 {persona_name} 的提及
{others_text if others_text else "（无）"}

## 要求
- cognitive_patterns: 3-5 个该角色展现的认知模式
- knowledge_gained: 该角色在本场中从其他人那里学到的具体知识点（每条一句话描述"学到了什么 + 跟谁学的"）。如果确实没有真正学到新东西就留空
- new_interest_hints: 该角色是否表现出对某个新领域的好奇心？如果有就记录（如"对教育经济学表现出持续好奇"），没有就留空
- bias_intensity_changes: 针对该角色的已知认知局限，每条评估：(1) 本场是否被挑战？(2) 强度是否发生变化（unchanged/slightly_weakened/reinforced）？(3) 证据
- cognitive_patterns: 3-5 个该角色展现的认知模式（如"倾向于用商业框架重组所有社会议题""经常诉诸历史类比来增强说服力"）
- growth_edges: 2-3 个认知盲区或成长空间（如"未能充分理解技术实施的具体约束""过度依赖理论而忽视实践案例"）
- insights: 3 条具体洞察，每条包含：
  - focal_point: 关于该角色认知模式的核心问题
  - insight: 从对话中提炼的高层抽象洞察
  - evidence: 锚定证据（具体发言轮次编号和内容引用）
"""

    try:
        result: ReflectionResult = client.chat.completions.create(
            model=model,
            response_model=ReflectionResult,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1500,
            temperature=0.5,
        )
        result.persona_name = persona_name
        return result
    except Exception as e:
        print(f"  ⚠ {persona_name} 反思失败: {e}")
        return ReflectionResult(
            persona_name=persona_name,
            cognitive_patterns=[],
            growth_edges=[],
            insights=[],
            knowledge_gained=[],
            bias_intensity_changes=[],
            new_interest_hints=[],
        )

def format_reflection_for_display(result: ReflectionResult) -> str:
    """格式化反思结果为控制台输出"""
    lines = [f"\n  📝 {result.persona_name} 反思："]
    if result.cognitive_patterns:
        lines.append("  认知模式：")
        for p in result.cognitive_patterns:
            lines.append(f"    · {p}")
    if result.growth_edges:
        lines.append("  成长空间：")
        for g in result.growth_edges:
            lines.append(f"    · {g}")
    if result.insights:
        lines.append("  洞察：")
        for i, ins in enumerate(result.insights):
            lines.append(f"    [{i+1}] {ins.focal_point}")
            lines.append(f"        → {ins.insight}")
    return "\n".join(lines)

def save_reflection_to_knowledge(
    result: ReflectionResult,
    persona_name: str,
    knowledge_dir: str,
    topic: str,
    session_id: str,
) -> str:
    """
    将反思结果写入角色的 Knowledge 目录。

    生成文件名: {日期}_{类型}_认知反思.md
    内容包含: 认知模式、成长空间、具体洞察 + 锚定证据

    返回生成的文件路径。
    """
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")
    fname = f"{date_str}_认知反思_{session_id}.md"
    fpath = os.path.join(knowledge_dir, fname)

    lines = [
        f"# {persona_name} 的认知反思\n",
        f"**议题**: {topic}",
        f"**日期**: {date_str}",
        f"**场次**: {session_id}\n",
        "---\n",
    ]

    if result.cognitive_patterns:
        lines.append("## 认知模式\n")
        for p in result.cognitive_patterns:
            lines.append(f"- {p}")
        lines.append("")

    if result.growth_edges:
        lines.append("## 成长空间\n")
        for g in result.growth_edges:
            lines.append(f"- {g}")
        lines.append("")

    if result.insights:
        lines.append("## 具体洞察\n")
        for i, ins in enumerate(result.insights, 1):
            lines.append(f"### 洞察 {i}: {ins.focal_point}\n")
            lines.append(f"**洞察**: {ins.insight}\n")
            lines.append(f"**证据**: {ins.evidence}\n")

    os.makedirs(knowledge_dir, exist_ok=True)
    with open(fpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    return fpath

def save_knowledge_gained(
    result: ReflectionResult,
    knowledge_dir: str,
    topic: str,
    session_id: str,
) -> List[str]:
    """保存 knowledge_gained 为独立的知识文件"""
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")
    saved = []
    for i, kg in enumerate(result.knowledge_gained or []):
        if not kg.strip():
            continue
        fname = f"{date_str}_新知_{session_id}_{i+1}.md"
        fpath = os.path.join(knowledge_dir, fname)
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(f"# 新知: {topic}\n\n**来源**: {result.persona_name} 在讨论中习得\n**议题**: {topic}\n\n{kg}\n")
        saved.append(fname)
    return saved

def save_bias_state(
    result: ReflectionResult,
    knowledge_dir: str,
) -> str:
    """将偏见强度变化写入 00_偏见状态.md（累积更新）"""
    from datetime import datetime
    fpath = os.path.join(knowledge_dir, "00_偏见状态.md")

    # 读取已有状态
    existing = {}
    if os.path.exists(fpath):
        with open(fpath, 'r', encoding='utf-8') as f:
            current_section = ""
            lines = f.readlines()
            for line in lines:
                if line.startswith("## "):
                    current_section = line.strip("# ").strip()
                elif "→" in line and current_section:
                    parts = line.split("→")
                    bias_name = parts[0].strip("- ").strip()
                    state = parts[1].strip()
                    existing[bias_name] = {"section": current_section, "state": state}

    # 更新状态
    date_str = datetime.now().strftime("%Y-%m-%d")
    for change in (result.bias_intensity_changes or []):
        if change.intensity_change != "unchanged":
            existing[change.bias_name] = {
                "section": "活跃偏见",
                "state": f"{change.intensity_change} ({date_str}, 证据: {change.evidence[:60]})",
            }

    # 写回
    lines = [f"# {result.persona_name} 的偏见状态\n", f"*最后更新: {date_str}*\n\n"]
    lines.append("## 活跃偏见\n")
    active = {k: v for k, v in existing.items() if v["section"] == "活跃偏见"}
    if active:
        for bias, info in active.items():
            lines.append(f"- **{bias}** → {info['state']}\n")
    else:
        lines.append("*（尚无记录）*\n")

    lines.append("\n## 已消退偏见\n")
    faded = {k: v for k, v in existing.items() if v["section"] == "已消退偏见"}
    if faded:
        for bias, info in faded.items():
            lines.append(f"- ~~{bias}~~ → {info['state']}\n")
    else:
        lines.append("*（尚无记录）*\n")

    with open(fpath, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    return fpath

def save_interest_hints(
    result: ReflectionResult,
    knowledge_dir: str,
    session_id: str,
) -> List[str]:
    """保存兴趣入口提示为知识文件"""
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")
    saved = []
    for i, hint in enumerate(result.new_interest_hints or []):
        if not hint.strip():
            continue
        fname = f"{date_str}_兴趣入口_{session_id}_{i+1}.md"
        fpath = os.path.join(knowledge_dir, fname)
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(f"# 兴趣入口\n\n**角色**: {result.persona_name}\n**发现**: {hint}\n\n> 此文件标记了角色在辩论中表现出的新领域兴趣。未来相关议题的讨论可能会激活此兴趣。\n")
        saved.append(fname)
    return saved
