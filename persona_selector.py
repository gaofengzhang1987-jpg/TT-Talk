# -*- coding: utf-8 -*-
"""
persona_selector — 全自动角色筛选引擎
=========================================
三层过滤算法（对应设计文档 §10）：

  第1层: LLM 语义匹配 → 评分所有角色对议题的相关性
  第2层: 矩阵张力最大化 → 计算候选人 matrix_vectors 欧氏距离之和
  第3层: 生态位调和 → 确保四类生态位各至少一个

用法:
  from persona_selector import select_personas
  best_3 = select_personas(topic, all_personas, k=3)
"""

import math
import instructor
from itertools import combinations
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import Dict, List, Optional

from persona_loader import Persona

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL


# ============================================================
# 生态位分类
# ============================================================


def classify_niche(p: Persona) -> List[str]:
    """将角色分配到生态位（一个角色可以属于多个生态位）"""
    v = p.matrix_vectors
    o = p.ocean
    niches = []

    # 破局发难者：高开放性 + 高风险 + 低宜人性
    if o.get("openness", 0) > 0.65 and v.get("risk_tolerance", 0) > 0.4 and o.get("agreeableness", 0) < 0.45:
        niches.append("Challenger")

    # 现实裁决者：高尽责性 + 资本/效率导向
    if o.get("conscientiousness", 0) > 0.75 and v.get("capital_vs_grassroots", 0) > 0:
        niches.append("Realist")

    # 伦理/人文制衡者：偏人文 + 偏高神经质
    if v.get("tech_vs_humanities", 0) < -0.15 and o.get("neuroticism", 0) > 0.4:
        niches.append("EthicsGuard")

    # 落地实践者：低风险 + 短时间视野 OR 高宜人性 + 基层导向
    if v.get("risk_tolerance", 0) < 0.3 or v.get("time_horizon", 0) < 0.3:
        niches.append("Grounded")

    if not niches:
        niches.append("Wildcard")

    return niches


def niche_coverage_score(selected_niches: List[List[str]]) -> float:
    """计算生态位覆盖得分（0-1）。四类全覆盖 = 1.0。"""
    covered = set()
    for niches in selected_niches:
        covered.update(niches)
    target = {"Challenger", "Realist", "EthicsGuard", "Grounded"}
    return len(covered & target) / len(target)


# ============================================================
# 第 1 层: LLM 语义匹配
# ============================================================


class RelevanceScores(BaseModel):
    scores: Dict[str, float] = Field(
        description="角色 ID → 相关性评分 (0-10)。评分标准：该角色对议题的认知覆盖度、观点独特性、能带来的碰撞价值。"
    )


def _score_relevance(
    topic: str,
    personas: List[Persona],
) -> Dict[str, float]:
    """LLM 评分所有角色对议题的相关性"""
    if len(personas) <= 3:
        # 池太小，全部入选
        return {p.id: 10.0 for p in personas}

    client = instructor.from_openai(
        OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL),
        mode=instructor.Mode.JSON,
    )

    # 构建角色描述
    persona_descriptions = "\n".join(
        f"- [{p.id}] {p.name}（{p.avatar_title}）：{p.occupation}。"
        f"专长：{', '.join(p.domain_expertise)}。"
        f"关注锚点：{p.focus_anchor[:80]}。"
        f"辩论风格：{p.debate_style[:80]}"
        for p in personas
    )

    prompt = f"""你是一位圆桌讨论策划人。请评估以下角色与议题的相关性。

## 议题
{topic}

## 候选角色池
{persona_descriptions}

## 评分标准
- 8-10: 角色直接相关，能从独特视角贡献深刻观点
- 5-7: 角色部分相关，能提供补充视角
- 0-4: 角色与议题关联较弱

请为每个角色打出相关性评分（0-10）。
"""

    try:
        result: RelevanceScores = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            response_model=RelevanceScores,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.3,
        )
        return result.scores
    except Exception as e:
        print(f"  ⚠ LLM 评分失败: {e}，回退到均分")
        return {p.id: 5.0 for p in personas}


# ============================================================
# 第 2 层: 矩阵张力最大化
# ============================================================


def _total_tension(personas: List[Persona]) -> float:
    """
    计算一组角色的 TotalTension（§10.2 公式）。
    所有配对的 matrix_vectors 欧氏距离之和。
    """
    if len(personas) < 2:
        return 0.0

    total = 0.0
    for i in range(len(personas)):
        for j in range(i + 1, len(personas)):
            va = personas[i].matrix_vectors
            vb = personas[j].matrix_vectors
            keys = set(va.keys()) | set(vb.keys())
            if not keys:
                continue
            try:
                dist = math.sqrt(sum((_to_float(va.get(k, 0.0)) - _to_float(vb.get(k, 0.0))) ** 2 for k in keys))
            except (TypeError, ValueError):
                dist = 0.0
            total += dist
    return total


def _to_float(v) -> float:
    """安全转换为 float，处理 dict 等非数值类型。"""
    if isinstance(v, dict):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


# ============================================================
# 第 3 层 + 综合评分
# ============================================================


def _select_best_combination(
    candidates: List[Persona],
    k: int,
    relevance: Dict[str, float],
    cooldown_tracker=None,
) -> List[Persona]:
    """
    从候选人中选 k 人最优组合。
    综合评分 = 张力得分(30%) + 相关性(30%) + 生态位(30%) + 出场均衡(10%)
    """
    if len(candidates) <= k:
        return list(candidates)

    best_combo = None
    best_score = -1.0

    # 计算最大张力（用于归一化）
    all_vectors = [p.matrix_vectors for p in candidates]
    max_tension = _total_tension(candidates) if len(candidates) > 1 else 1.0

    for combo in combinations(candidates, k):
        combo_list = list(combo)

        # 张力得分
        tension = _total_tension(combo_list)
        tension_norm = tension / max(max_tension, 0.001)

        # 相关性得分
        rel_scores = [relevance.get(p.id, 5.0) for p in combo_list]
        rel_norm = sum(rel_scores) / (k * 10.0)

        # 生态位得分（含同生态位惩罚）
        niches = [classify_niche(p) for p in combo_list]
        niche_score = niche_coverage_score(niches)
        # 同生态位惩罚: 已有角色入选的生态位，其他角色得分 ×0.3
        niche_counts = {}
        for niche_list in niches:
            for n in niche_list:
                niche_counts[n] = niche_counts.get(n, 0) + 1
        same_niche_penalty = 1.0
        for count in niche_counts.values():
            if count > 1:
                same_niche_penalty *= 0.3  # 每多一个同生态位角色，组合总评分 ×0.3
        niche_score *= same_niche_penalty

        # 出场均衡惩罚: 高频角色得分降低
        usage_penalty = 0.0
        if cooldown_tracker:
            usage_counts = [cooldown_tracker.get_usage_count(p.id) for p in combo_list]
            max_usage = max(usage_counts) if usage_counts else 1
            if max_usage > 0:
                # 出场最多的角色惩罚最重（归一化到0-1）
                total_penalty = sum(c / max(max_usage, 1) for c in usage_counts) / k
                usage_penalty = 0.10 * (1.0 - total_penalty)  # 0.0 (均未出场) 到 0.10 (全部高频)

        # 综合得分
        score = 0.30 * tension_norm + 0.30 * rel_norm + 0.30 * niche_score + usage_penalty

        if score > best_score:
            best_score = score
            best_combo = combo_list

    return best_combo if best_combo else list(candidates[:k])


# ============================================================
# 主入口
# ============================================================


def select_personas(
    topic: str,
    pool: List[Persona],
    k: int = 3,
    relevance_threshold: float = 3.0,
    verbose: bool = True,
    mode_config=None,
    cooldown_tracker=None,
) -> List[Persona]:
    """
    全自动三层角色筛选。

    参数:
      topic: 讨论议题
      pool: 角色池
      k: 选多少人
      relevance_threshold: 相关性最低阈值（低于此分数的角色不进入第 2 层）
      verbose: 是否打印筛选过程

    返回:
      最优 k 人组合
    """
    if len(pool) <= k:
        return list(pool)

    # ---- 第 1 层: LLM 语义匹配 ----
    if verbose:
        print(f"\n  [第1层] LLM 语义匹配 — {len(pool)} 个角色评分中...")
    relevance = _score_relevance(topic, pool)

    # 软冷却降权 + 轮转 bonus
    if cooldown_tracker:
        for pid in list(relevance.keys()):
            score = relevance[pid]
            multiplier = cooldown_tracker.get_soft_cooldown_multiplier(pid)
            score *= multiplier
            bonus = cooldown_tracker.get_rotation_bonus(pid)
            score += bonus * 10.0  # bonus 0.30 → +3.0 to relevance (0-10 scale)
            relevance[pid] = min(10.0, max(0.0, score))
        if verbose:
            cooled = sum(1 for pid in relevance if cooldown_tracker.get_soft_cooldown_multiplier(pid) < 1.0)
            boosted = sum(1 for pid in relevance if cooldown_tracker.get_rotation_bonus(pid) > 0)
            if cooled or boosted:
                print(f"  软冷却: {cooled} 人降权 | 轮转Boost: {boosted} 人加成")

        # Q5: 极端角色过滤
    filtered_pool = pool
    if mode_config and mode_config.extreme_avoid:
        filtered_pool = [p for p in pool if p.id != "P-EX-01"]
        if verbose and len(filtered_pool) < len(pool):
            print(f"  极端角色已过滤: {len(pool)} -> {len(filtered_pool)} 人")

    # 过滤低相关性角色
    candidates = [p for p in filtered_pool if relevance.get(p.id, 0) >= relevance_threshold]
    if len(candidates) < k:
        # 放宽阈值
        candidates = sorted(pool, key=lambda p: relevance.get(p.id, 0), reverse=True)[:max(k, len(pool))]

    if verbose:
        print(f"  相关性过滤: {len(pool)} → {len(candidates)} 人 (阈值 {relevance_threshold})")
        for p in sorted(candidates, key=lambda x: relevance.get(x.id, 0), reverse=True):
            print(f"    [{p.id}] {p.display_name}: {relevance.get(p.id, 0):.1f}/10")

    # ---- 第 2+3 层: 张力最大化 + 生态位调和 ----
    if verbose:
        print(f"\n  [第2层] 矩阵张力 + [第3层] 生态位调和 — {len(candidates)} 选 {k}")
    best = _select_best_combination(candidates, k, relevance, cooldown_tracker)

    if verbose:
        tension = _total_tension(best)
        niches = [classify_niche(p) for p in best]
        niche_cov = niche_coverage_score(niches)
        print(f"  ✅ 最优组合: {', '.join(p.display_name for p in best)}")
        if mode_config and mode_config.selector_strategy == "ecological_diversity":
            print(f"    NicheDiversity: {len(set(classify_niche(p) for p in best))} niches")
        else:
            print(f"    TotalTension: {tension:.2f}")
        for p in best:
            print(f"    [{p.id}] {p.display_name} → 生态位: {classify_niche(p)}")

    return best


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    from persona_loader import load_all_personas
    import os

    pool = load_all_personas(os.path.join(os.path.dirname(__file__), "Vault"))
    print(f"角色池: {len(pool)} 人")

    topic = "AI 是否会加剧社会不平等？"
    selected = select_personas(topic, pool, k=3)

    print(f"\n{'='*50}")
    print(f"议题: {topic}")
    print(f"选定角色 ({len(selected)} 人):")
    for p in selected:
        print(f"  [{p.id}] {p.name} ({p.avatar_title}) — {p.occupation}")
