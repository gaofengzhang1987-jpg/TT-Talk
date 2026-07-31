# -*- coding: utf-8 -*-
"""
matrix_deriver — 五维辩论坐标推导引擎
=========================================
从角色的传记基座 (Layer 1) 和人格桥梁 (Layer 2) 
系统性地推导辩论坐标 (Layer 3)。

五维:
  1. 本体论    tech_driven[-1] ←→ social_driven[+1]
  2. 价值论    efficiency[-1] ←→ fairness[+1]
  3. 认识论    quantitative[-1] ←→ qualitative[+1]
  4. 变革论    radical[-1] ←→ incremental[+1]
  5. 时间论    long_term[-1] ←→ immediate[+1]

推导规则基于:
  - 年龄、教育、职业、关键成长事件 (Layer 1)
  - OCEAN 人格、价值系统、认知偏好 (Layer 2)
"""

from typing import Dict
from persona_loader import Persona
import json
import os

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

def derive_matrix(persona: Persona, use_llm: bool = True) -> Dict[str, float]:
    """
    从角色的传记和人格系统性地推导五维辩论坐标。

    推导策略:
      - use_llm=True: LLM 叙事推导（基于完整角色传记做推理，主路径）
      - use_llm=False / LLM 失败: 关键词规则回退（基于教育/职业/OCEAN 静态推导）

    返回格式: {
        "ontology_tech": float,     # -1(社会建构) ~ +1(技术决定)
        "axiology_efficiency": float, # -1(效率) ~ +1(公平)  
        "epistemology_qual": float,   # -1(量化) ~ +1(质性)
        "transform_radical": float,   # -1(激进) ~ +1(渐进)
        "temporal_long": float,       # -1(长期) ~ +1(即时)
    }
    """
    # 如果角色已有 v2 预设 matrix_vectors，标准化为 v2 键集后返回
    v2_keys = {"ontology_tech", "axiology_efficiency", "epistemology_qual", "transform_radical", "temporal_long"}
    if persona.matrix_vectors and v2_keys.intersection(persona.matrix_vectors.keys()):
        result = {k: persona.matrix_vectors.get(k, 0.0) for k in v2_keys}
        # 对 v2 预设值也施加微小扰动以避免同向量（如果所有维度值相同）
        vals = list(result.values())
        if len(set(vals)) <= 1:
            import hashlib as _hl2
            _s = int(_hl2.md5(persona.name.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
            _bo = 0.01 + _s * 0.01
            for i, k in enumerate(v2_keys):
                result[k] += _bo * (i + 1) * (1 if _s > 0.5 else -1)
                result[k] = max(-1.0, min(1.0, result[k]))
        return result

    if use_llm:
        try:
            result = _llm_narrative_derive(persona)
            if result:
                return result
        except Exception:
            pass  # 回退到关键词推导

    return _keyword_derive(persona)

def _llm_narrative_derive(persona: Persona) -> Dict[str, float]:
    """
    LLM 叙事推导：基于角色完整传记做推理式坐标推导。
    这是对"关键词匹配而非叙事推理"问题的根本性修复。
    """
    if not HAS_OPENAI:
        return None

    # 组装传记叙事摘要（比关键词规则丰富 10x 的信息量）
    raw = persona.raw
    basic = raw.get("basic_profile", {})
    diff = raw.get("differential_profile", {})
    limits = raw.get("cognitive_limitations", [])
    expertise = raw.get("domain_expertise", [])
    blindspots = raw.get("domain_blindspots", [])

    biography = f"""角色: {persona.name} ({persona.avatar_title})
职业: {persona.occupation}
年龄: {basic.get('age', '未知')}
教育: {basic.get('education', '未知')}

OCEAN 人格: 开放性{persona.ocean.get('openness', 0.5)} 尽责性{persona.ocean.get('conscientiousness', 0.5)} 外向性{persona.ocean.get('extraversion', 0.5)} 宜人性{persona.ocean.get('agreeableness', 0.5)} 神经质{persona.ocean.get('neuroticism', 0.5)}

价值观: {diff.get('value_system', '')}
风险态度: {diff.get('risk_attitude', '')}
时间视野: {diff.get('time_horizon', '')}
主要关注: {diff.get('primary_focus', '')}

认知局限: {', '.join(str(l) for l in limits) if limits else '无'}
专长领域: {', '.join(expertise) if expertise else '无'}
知识盲区: {', '.join(blindspots) if blindspots else '无'}

语言风格: {persona.tone_narrative}
关注锚点: {persona.focus_anchor}"""

    client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

    prompt = f"""你是一个角色认知建模专家。给定角色的完整传记，请推导他在以下五个辩论维度上的坐标。

只输出 JSON，不要解释。

{biography}

五维定义:
1. ontology_tech: -1(社会建构论——相信社会/权力/制度塑造现实) ~ +1(技术决定论——相信技术进步驱动一切)
2. axiology_efficiency: -1(效率优先——结果导向，相信市场效率) ~ +1(公平优先——过程导向，相信分配正义)
3. epistemology_qual: -1(量化证据——相信数据、统计、可测量指标) ~ +1(质性经验——相信叙事、案例、生活经验)
4. transform_radical: -1(激进重构——相信系统需要彻底改变) ~ +1(渐进改良——相信稳定迭代最有效)
5. temporal_long: -1(长期视野——考虑数十年的后果和趋势) ~ +1(即时结果——关注当下和短期可交付成果)

要求:
- 不要套用静态规则模板。基于传记叙事做因果推理：这个人的职业路径、人格组合和认知局限如何共同塑造他的世界观？
- OCEAN 人格之间要考虑交互效应（如高开放性+低宜人性 → 激进技术乐观主义者）
- 认知局限不应该被忽略——它们应该体现在坐标的极端性上
- 专业领域和盲区不应该仅是标签，要推理影响：这个人的知识结构使他更可能看到什么问题、忽略什么问题？
- 年龄和职业的时间尺度要形成一致的叙事弧

返回纯 JSON:
{{"ontology_tech": 0.XX, "axiology_efficiency": 0.XX, "epistemology_qual": 0.XX, "transform_radical": 0.XX, "temporal_long": 0.XX}}"""

    try:
        resp = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
            temperature=0.3,
        )
        text = resp.choices[0].message.content.strip()
        # 提取 JSON 块（处理可能的 markdown 包裹）
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        result = json.loads(text)

        # 验证五个维度都存在
        required = ["ontology_tech", "axiology_efficiency", "epistemology_qual", "transform_radical", "temporal_long"]
        for k in required:
            if k not in result:
                return None
            result[k] = max(-1.0, min(1.0, float(result[k])))

        return result
    except Exception as e:
        # LLM 推导失败，回退到关键词
        return None

def _keyword_derive(persona: Persona) -> Dict[str, float]:
    """关键词规则推导（回退路径）"""
    o = persona.ocean
    age_raw = persona.raw.get("basic_profile", {}).get("age", 35)
    age = int(age_raw) if isinstance(age_raw, (int, str)) and str(age_raw).replace('-','').isdigit() else 35
    education = persona.raw.get("basic_profile", {}).get("education", "")
    occupation = persona.occupation
    value_system = persona.raw.get("differential_profile", {}).get("value_system", "")
    risk_attitude = persona.raw.get("differential_profile", {}).get("risk_attitude", "")
    blindspots = persona.domain_blindspots
    expertise = persona.domain_expertise
    limits = persona.raw.get("cognitive_limitations", [])

    # ===== 维度 1: 本体论 (ontology_tech) =====
    # +1 = 技术决定论, -1 = 社会建构论
    ontology = 0.0

    # 教育背景
    if any(kw in education for kw in ["物理", "计算机", "工程", "CS", "机电", "编程"]):
        ontology += 0.35
    elif any(kw in education for kw in ["社会", "法律", "中文", "师范", "哲学"]):
        ontology -= 0.35

    # 职业类型
    if any(kw in occupation for kw in ["CEO", "CTO", "开发", "架构", "程序员", "开源"]):
        ontology += 0.40
    elif any(kw in occupation for kw in ["教授", "教师", "律师", "主任", "主管", "分析师"]):
        ontology -= 0.15

    # 高开放性 + 技术背景 → 技术乐观
    if o.get("openness", 0.5) > 0.75 and ontology > 0:
        ontology += 0.15
    # 高开放性 + 人文背景 → 社会建构论
    if o.get("openness", 0.5) > 0.75 and ontology < 0:
        ontology -= 0.15

    # 年龄修正：年长者更怀疑技术决定论
    if age > 50:
        ontology -= 0.10

    # 认知局限中的线索
    for limit in limits:
        if "技术决定" in str(limit):
            ontology += 0.15
        if "社会" in str(limit) or "权力" in str(limit):
            ontology -= 0.10

    # ===== 维度 2: 价值论 (axiology_efficiency) =====
    # -1 = 效率优先, +1 = 公平优先
    axiology = 0.0

    # 职业部门
    for_profit = any(kw in occupation for kw in ["VC", "CEO", "CTO", "合伙", "分析师", "投资"])
    public_sector = any(kw in occupation for kw in ["教授", "教师", "主任", "律师", "委员", "主管", "顾问"])
    if for_profit:
        axiology -= 0.40
    if public_sector:
        axiology += 0.25

    # Agreeableness
    if o.get("agreeableness", 0.5) > 0.70:
        axiology += 0.30  # 高宜人性 → 关心公平
    elif o.get("agreeableness", 0.5) < 0.30:
        axiology -= 0.30  # 低宜人性 → 效率冷酷

    # 价值系统
    if any(kw in value_system for kw in ["capital", "efficiency", "techno"]):
        axiology -= 0.20
    if any(kw in value_system for kw in ["justice", "equity", "people", "rights", "humanistic"]):
        axiology += 0.20

    # 盲区中的线索：对"基层""弱势"不敏感 → 偏效率
    if any(kw in str(blindspots) for kw in ["基层", "民生"]):
        axiology -= 0.10

    # ===== 维度 3: 认识论 (epistemology_qual) =====
    # -1 = 量化证据, +1 = 质性经验
    epistemology = 0.0

    # 职业量化程度
    highly_quant = any(kw in occupation for kw in ["分析师", "投资", "VC", "经济", "数据", "架构"])
    highly_qual = any(kw in occupation for kw in ["教授", "教师", "主任", "律师", "博主", "顾问"])
    if highly_quant:
        epistemology -= 0.45
    elif highly_qual:
        epistemology += 0.30

    # Conscientiousness + 量化职业 → 强量化偏好
    if o.get("conscientiousness", 0.5) > 0.85 and highly_quant:
        epistemology -= 0.20

    # 人文学科教育（仅当未匹配专长关键词时）
    if not highly_quant and not highly_qual:
        if any(kw in education for kw in ["社会", "中文", "师范", "哲学", "文学"]):
            epistemology += 0.25

    # 专长中的线索
    if any(kw in str(expertise) for kw in ["数据", "模式", "量化"]):
        epistemology -= 0.15
    if any(kw in str(expertise) for kw in ["叙事", "故事", "经验", "案例", "生活"]):
        epistemology += 0.15

    # 盲区中的线索
    if "量化" in str(blindspots) or "数据" in str(blindspots):
        epistemology += 0.15

    # ===== 维度 4: 变革论 (transform_radical) =====
    # -1 = 激进重构, +1 = 渐进改良
    transform = 0.0

    # 开放性 + 年龄交互
    if o.get("openness", 0.5) > 0.80 and age < 35:
        transform -= 0.35
    elif o.get("openness", 0.5) < 0.50:
        transform += 0.30

    # 年龄主效应
    if age > 55:
        transform += 0.25

    # 风险态度
    if "high_risk" in risk_attitude or "risk_taking" in risk_attitude:
        transform -= 0.20
    if "risk_averse" in risk_attitude or "conservative" in risk_attitude or "cautious" in risk_attitude:
        transform += 0.20

    # 认知局限中的线索
    for limit in limits:
        if "渐进" in str(limit) or "改良" in str(limit):
            transform += 0.15
        if "激进" in str(limit) or "颠覆" in str(limit) or "重构" in str(limit):
            transform -= 0.15

    # ===== 维度 5: 时间论 (temporal_long) =====
    # -1 = 长期视野, +1 = 即时结果
    temporal = 0.0

    # 年龄
    if age < 18:
        temporal -= 0.50  # 青少年有最长的时间视野
    elif age < 30:
        temporal -= 0.20
    elif age > 60:
        temporal -= 0.25  # 长者关注传承，也是长期

    # 职业时间尺度
    long_scale = any(kw in occupation for kw in ["VC", "投资", "分析师", "教授", "学者", "研究员"])
    short_scale = any(kw in occupation for kw in ["主管", "主任", "CEO", "CTO", "运维", "标注"])
    if long_scale:
        temporal -= 0.30
    if short_scale:
        temporal += 0.25

    # differential_profile 中的时间导向
    time_horizon = persona.raw.get("differential_profile", {}).get("time_horizon", "")
    if "long" in time_horizon or "ultra" in time_horizon:
        temporal -= 0.25
    if "immediate" in time_horizon or "short" in time_horizon:
        temporal += 0.30

    # ===== 裁剪到 [-1, 1] =====
    def clamp(v):
        return max(-1.0, min(1.0, v))

    result = {
        "ontology_tech":          clamp(ontology),
        "axiology_efficiency":     clamp(axiology),
        "epistemology_qual":       clamp(epistemology),
        "transform_radical":       clamp(transform),
        "temporal_long":           clamp(temporal),
    }
    # 对空壳角色（所有维度均相同）施加 name-based 微小扰动以避免同向量
    vals = list(result.values())
    if len(set(vals)) <= 1:
        import hashlib as _hl3
        _s = int(_hl3.md5(persona.name.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        _bo = 0.01 + _s * 0.02
        _v2_keys = ["ontology_tech", "axiology_efficiency", "epistemology_qual", "transform_radical", "temporal_long"]
        for i, k in enumerate(_v2_keys):
            result[k] += _bo * (i + 1) * (1 if _s > 0.5 else -1)
            result[k] = clamp(result[k])
    return result

def derive_and_display(persona: Persona) -> str:
    """推导并格式化显示一个角色的矩阵"""
    v = derive_matrix(persona)
    dims = {
        "本体论(技术→社会)": ("ontology_tech", "技术决定", "社会建构"),
        "价值论(效率→公平)": ("axiology_efficiency", "效率导向", "公平导向"),
        "认识论(量化→经验)": ("epistemology_qual", "量化证据", "质性经验"),
        "变革论(激进→渐进)": ("transform_radical", "激进重构", "渐进改良"),
        "时间论(长期→即时)": ("temporal_long", "长期视野", "即时结果"),
    }
    lines = [f"{persona.name} ({persona.avatar_title})"]
    for name, (key, left, right) in dims.items():
        val = v[key]
        bar_len = 20
        pos = int((val + 1) / 2 * bar_len)
        bar = "─" * bar_len
        bar = bar[:pos] + "●" + bar[pos+1:]
        lines.append(f"  {name:18s} {left:6s} [{bar}] {right}")
    return "\n".join(lines)

if __name__ == "__main__":
    from persona_loader import load_all_personas
    import os, math

    ps = load_all_personas(os.path.join(os.path.dirname(__file__), "Vault"))
    
    for p in sorted(ps, key=lambda x: x.name):
        print(derive_and_display(p))
        print()

    # 最近配对检查
    print("=" * 60)
    print("最近配对距离检查（目标: 全部 ≥ 0.45）")
    print("=" * 60)
    close = []
    for i in range(len(ps)):
        for j in range(i+1, len(ps)):
            va = derive_matrix(ps[i])
            vb = derive_matrix(ps[j])
            dist = math.sqrt(sum((va[k]-vb[k])**2 for k in va))
            close.append((dist, ps[i].name, ps[j].name))
    close.sort()
    issues = 0
    for dist, a, b in close[:10]:
        flag = "⚠" if dist < 0.45 else "✅"
        if dist < 0.45: issues += 1
        print(f"  {flag} {a} ↔ {b}: {dist:.2f}")
    print(f"\n不达标配对: {issues}/78")
