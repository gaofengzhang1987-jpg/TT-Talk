# -*- coding: utf-8 -*-
from openai import OpenAI
import instructor
from pydantic import BaseModel, Field
from typing import List, Optional

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

class EvalDimension(BaseModel):
    score: float = Field(ge=0, le=10)
    comment: str

class EvalResult(BaseModel):
    persona_consistency: EvalDimension
    argument_quality: EvalDimension
    interaction_depth: EvalDimension
    viewpoint_diversity: EvalDimension
    information_density: EvalDimension

def get_eval_dim_label(mode_config, dim_name, default_label):
    if mode_config is None or not mode_config.eval_dimensions:
        return default_label
    dim_info = mode_config.eval_dimensions.get(dim_name, {})
    label = dim_info.get("label", default_label)
    return label

def evaluate_debate(
    topic, debate_log, persona_names,
    api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL, model=DEEPSEEK_MODEL,
    mode_config=None,
):
    client = instructor.from_openAI(
        OpenAI(api_key=api_key, base_url=base_url),
        mode=instructor.Mode.JSON,
    )

    convo_text = ""
    for t in debate_log:
        speaker = t.get("speaker", "")
        avatar = t.get("avatar_title", "")
        spoken = t.get("spoken_response", "")[:300]
        convo_text += f"[#{t.get('turn', '?')}] {speaker}（{avatar}）\n  公开：{spoken}\n\n"

    if len(convo_text) > 4000:
        convo_text = convo_text[:4000] + "\n\n[... 后续发言省略 ...]"

    # Q4: 动态评估维度
    dims = [
        ("persona_consistency", "角色一致性"),
        ("argument_quality", "论点质量"),
        ("interaction_depth", "互动深度"),
        ("viewpoint_diversity", "视角多样性"),
        ("information_density", "信息密度"),
    ]
    dim_labels = []
    for dn, dl in dims:
        lbl = get_eval_dim_label(mode_config, dn, dl)
        dim_labels.append(f"- {dn} ({lbl} 1-10):")

    prompt = f"""你是一位资深评审专家。请评估以下圆桌讨论的质量。

## 议题
{topic}

## 参评角色
{', '.join(persona_names)}

## 辩论记录
{convo_text}

## 评分标准
{chr(10).join(dim_labels)}

## 评分要求
请为每个维度打分（1-10），给出综合评语，并用中文输出。"""

    try:
        result = client.chat.completions.create(
            model=model, response_model=EvalResult,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1500, temperature=0.3,
        )
        return result
    except Exception as e:
        print(f"  X 评估出错: {e}")
        return EvalResult(
            persona_consistency=EvalDimension(score=0, comment=f"失败: {e}"),
            argument_quality=EvalDimension(score=0, comment=""),
            interaction_depth=EvalDimension(score=0, comment=""),
            viewpoint_diversity=EvalDimension(score=0, comment=""),
            information_density=EvalDimension(score=0, comment=""),
        )

def format_eval_display(result):
    lines = ["  ================ LLM-as-a-Judge ================"]
    dims = [
        ("角色一致性", result.persona_consistency),
        ("论点质量", result.argument_quality),
        ("互动深度", result.interaction_depth),
        ("视角多样性", result.viewpoint_diversity),
        ("信息密度", result.information_density),
    ]
    for name, dim in dims:
        lines.append(f"  {name}: {dim.score:.1f}/10  {dim.comment[:60]}")
    lines.append("  =================================================")
    return "\n".join(lines)
