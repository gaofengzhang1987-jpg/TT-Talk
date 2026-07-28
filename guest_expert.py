# -*- coding: utf-8 -*-
"""
guest_expert — 客座专家生成与晋升引擎
=========================================
当 13 人固定池无法覆盖议题时，LLM 生成临时客座专家。
辩论后若表现优异（LLM-as-Judge 角色一致性 ≥ 7），自动晋升为正式角色。

用法:
  from guest_expert import generate_guest, promote_guest
  guest = generate_guest(topic, pool_relevance_scores)
  if should_promote: promote_guest(guest, vault_root)
"""

import instructor, os, re, time, math
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from persona_loader import Persona

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

class GuestMatrix(BaseModel):
    ontology_tech: float = Field(ge=-1, le=1, description="技术决定(-1)~社会建构(+1)")
    axiology_efficiency: float = Field(ge=-1, le=1, description="效率(-1)~公平(+1)")
    epistemology_qual: float = Field(ge=-1, le=1, description="量化(-1)~质性(+1)")
    transform_radical: float = Field(ge=-1, le=1, description="激进(-1)~渐进(+1)")
    temporal_long: float = Field(ge=-1, le=1, description="长期(-1)~即时(+1)")

class GuestPersona(BaseModel):
    name: str = Field(description="2-3字中文名")
    avatar_title: str = Field(description="4-8字头衔，如'量子计算研究员'")
    age: int = Field(ge=20, le=70)
    gender: str = Field(description="Male/Female")
    occupation: str = Field(description="职业，≤30字")
    education: str = Field(description="教育背景，≤30字")
    domain_expertise: List[str] = Field(description="3-5个专业领域")
    domain_blindspots: List[str] = Field(description="2-3个知识盲区")
    focus_anchor: str = Field(description="关注锚点，≤100字")
    blindspot_narrative: str = Field(description="盲区叙事，≤80字")
    tone_narrative: str = Field(description="语言风格，≤100字")
    debate_style: str = Field(description="辩论策略偏好，≤80字")
    cognitive_limitations: List[str] = Field(description="2-3个认知局限")
    matrix: GuestMatrix
    ocean: Dict[str, float] = Field(description="OCEAN 五因子，值在0-1")

def generate_guest(
    topic: str,
    pool_max_relevance: float,
    pool_names: List[str],
    api_key: str = DEEPSEEK_API_KEY,
    base_url: str = DEEPSEEK_BASE_URL,
    model: str = DEEPSEEK_MODEL,
) -> Optional[Persona]:
    """
    当固定池角色对议题的相关性不足时，生成一位客座专家。

    参数:
      topic: 议题
      pool_max_relevance: 池内最高相关性评分
      pool_names: 已有哪些角色（避免生成重复视角）
    """
    if pool_max_relevance >= 6.0:
        return None  # 不需要客座专家

    client = instructor.from_openai(
        OpenAI(api_key=api_key, base_url=base_url),
        mode=instructor.Mode.JSON,
    )

    pool_str = "、".join(pool_names)

    prompt = f"""你是一位角色设计师。当前 13 人固定角色池无法充分覆盖以下议题，请设计一位客座专家。

## 议题
{topic}

## 现有角色（避免重复视角）
{pool_str}

## 要求
- 该角色必须是该议题的**真正专家**——不是"略懂"，而是以此为业
- 不要生成与现有角色高度重叠的视角
- OCEAN 人格应合理反映该职业的典型特质
- matrix 五维坐标应反映其在该议题上的立场

返回完整 JSON。
"""

    try:
        guest: GuestPersona = client.chat.completions.create(
            model=model,
            response_model=GuestPersona,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1500,
            temperature=0.7,
        )

        # 生成一个伪 persona_id
        pid = f"G-{int(time.time()) % 100000:05d}"

        # 构建 Persona 对象
        persona = Persona(
            id=pid,
            name=guest.name,
            avatar_title=guest.avatar_title,
            occupation=guest.occupation,
            ocean=guest.ocean,
            matrix_vectors={
                "ontology_tech": guest.matrix.ontology_tech,
                "axiology_efficiency": guest.matrix.axiology_efficiency,
                "epistemology_qual": guest.matrix.epistemology_qual,
                "transform_radical": guest.matrix.transform_radical,
                "temporal_long": guest.matrix.temporal_long,
            },
            tone_narrative=guest.tone_narrative,
            focus_anchor=guest.focus_anchor,
            blindspot_narrative=guest.blindspot_narrative,
            debate_style=guest.debate_style,
            domain_expertise=guest.domain_expertise,
            domain_blindspots=guest.domain_blindspots,
            raw={
                "persona_id": pid,
                "name": guest.name,
                "avatar_title": guest.avatar_title,
                "basic_profile": {
                    "age": guest.age,
                    "gender": guest.gender,
                    "occupation": guest.occupation,
                    "education": guest.education,
                },
                "domain_expertise": guest.domain_expertise,
                "domain_blindspots": guest.domain_blindspots,
                "focus_anchor": guest.focus_anchor,
                "blindspot_narrative": guest.blindspot_narrative,
                "tone_narrative": guest.tone_narrative,
                "debate_style": guest.debate_style,
                "matrix_vectors_v2": {
                    "ontology_tech": guest.matrix.ontology_tech,
                    "axiology_efficiency": guest.matrix.axiology_efficiency,
                    "epistemology_qual": guest.matrix.epistemology_qual,
                    "transform_radical": guest.matrix.transform_radical,
                    "temporal_long": guest.matrix.temporal_long,
                },
                "matrix_vectors": {
                    "tech_vs_humanities": round(guest.matrix.ontology_tech, 1),
                    "capital_vs_grassroots": round(-guest.matrix.axiology_efficiency, 1),
                    "risk_tolerance": round(-guest.matrix.transform_radical * 0.7, 1),
                    "time_horizon": round(-guest.matrix.temporal_long, 1),
                },
                "ocean_profile": guest.ocean,
                "cognitive_limitations": guest.cognitive_limitations,
                "is_guest": True,
                "knowledge_sources": {
                    "primary_domain": "Guest_Expert",
                    "interest_domain": "",
                },
                "cooldown_until_session": None,
                "belief_certainty": {},
            },
        )
        return persona

    except Exception as e:
        print(f"  ⚠ 客座专家生成失败: {e}")
        return None

def promote_guest(persona: Persona, vault_root: str) -> bool:
    """
    将表现优异的客座专家晋升为正式角色。
    写入角色卡 YAML 到 Vault/01_Persona_Pool/Guest_Experts/。
    """
    import frontmatter

    guest_dir = os.path.join(vault_root, "01_Persona_Pool", "Guest_Experts")
    os.makedirs(guest_dir, exist_ok=True)

    # 清理临时 ID，分配正式 ID
    new_id = f"P-{600 + len(os.listdir(guest_dir)):03d}"
    persona.raw["persona_id"] = new_id
    persona.raw["is_guest"] = False

    # 构建 YAML frontmatter
    card_path = os.path.join(guest_dir, f"{persona.name}.md")

    # 使用 frontmatter 创建新 post
    post = frontmatter.Post(f"# {persona.name} — {persona.avatar_title}\n\n{persona.occupation}", **persona.raw)
    
    with open(card_path, 'w', encoding='utf-8') as f:
        f.write(frontmatter.dumps(post))

    # 创建知识目录
    kd = os.path.join(guest_dir, f"{persona.name}_Knowledge")
    os.makedirs(kd, exist_ok=True)

    print(f"\n  🎉 客座专家晋升！{persona.name} → [{new_id}] 正式角色")
    print(f"     角色卡: {card_path}")
    return True

def generate_guest_knowledge(guest, topic: str, vault_root: str = "") -> int:
    """
    为客座专家生成知识片段并存入 _Knowledge/ 目录。
    返回生成的文件数。
    """
    import os
    from openai import OpenAI

    from config import DEEPSEEK_API_KEY as API_KEY, DEEPSEEK_BASE_URL as BASE_URL, DEEPSEEK_MODEL as MODEL

    if not vault_root:
        vault_root = os.path.join(os.path.dirname(__file__), "Vault")
    kdir = os.path.join(vault_root, "01_Persona_Pool", "Guest_Experts", f"{guest.name}_Knowledge")

    if os.path.isdir(kdir):
        existing = [f for f in os.listdir(kdir) if f.endswith(".md")]
        if len(existing) >= 3:
            return len(existing)

    os.makedirs(kdir, exist_ok=True)

    prompt = f"你是 {guest.name}，{guest.avatar_title}。职业: {guest.occupation}。"
    prompt += f"专长: {', '.join(guest.domain_expertise) if guest.domain_expertise else '通用领域'}。"
    prompt += f"请生成 3 篇专业知识片段，每篇 150-200 字。议题: {topic}\n"
    prompt += "每篇格式：标题: [...]\n正文: [...]\n---\n"

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    count = 0

    for i in range(3):
        try:
            resp = client.chat.completions.create(
                model=MODEL, messages=[{"role": "user", "content": prompt}],
                max_tokens=500, temperature=0.7,
            )
            text = resp.choices[0].message.content.strip()
            block = text.split("---")[0].strip()
            if not block:
                continue

            lines = block.split("\n")
            title = f"专业知识_{i+1}"
            body_lines = []
            for line in lines:
                if line.startswith("标题:") or line.startswith("标题："):
                    title = line.replace("标题:", "").replace("标题：", "").strip()
                elif line.startswith("正文:") or line.startswith("正文："):
                    body_lines.append(line.replace("正文:", "").replace("正文：", "").strip())
                else:
                    body_lines.append(line)

            body = "\n".join(body_lines).strip()
            if len(body) < 30:
                continue

            safe_title = title.replace("/", "-").replace(":", " -")
            fpath = os.path.join(kdir, f"专家知识_{safe_title}.md")
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(f"# {title}\n\n{body}\n")
            count += 1
        except Exception as e:
            print(f"  X 客座专家知识生成失败 ({i+1}/3): {e}")

    return count

