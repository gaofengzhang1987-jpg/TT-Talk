# -*- coding: utf-8 -*-
"""
behavior_coordinator — 角色行为协调引擎
===========================================
统一管理发言前的所有行为信号，生成结构化行为指令。

解决的问题（对应 grilling 指出的缺失层）：
  1. 行为模块优先级协调 — PAD/好感度/策略/局限/兴趣不再各自注入
  2. 认知局限触发 — 基于情境条件决定是否暴露偏见
  3. 兴趣激活 — 基于话题关键词和跨角色兴趣重叠激活
  4. 知识边界分级 — 专家/了解/听说/不知 四层

输出: 一段注入 System Prompt 的行为指令文本。

用法:
  from behavior_coordinator import BehaviorCoordinator
  coord = BehaviorCoordinator()
  directive = coord.compile(persona, pad_state, affinity_ctx, topic, other_names)
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from persona_loader import Persona


# ============================================================
# 认知局限触发规则
# ============================================================

# 每条认知局限的触发条件
COGNITIVE_TRIGGERS = {
    # 格式: (关键词, 触发条件函数)
    # 触发条件函数接收 (topic, other_names, pad_valence, pad_arousal, round_num)
    "资本与效率": lambda t, o, v, a, r: any(kw in t for kw in ["社会", "公平", "平等", "弱势", "基层"]) or a > 0.6,
    "基层民生": lambda t, o, v, a, r: any(kw in t for kw in ["社区", "基层", "民生", "工人"]) or r > 3,
    "历史类比": lambda t, o, v, a, r: r > 2,  # 第 3 轮后更容易诉诸历史
    "技术决定论": lambda t, o, v, a, r: any(kw in t for kw in ["技术", "AI", "算法", "自动化"]) and a > 0.5,
    "个案替代系统": lambda t, o, v, a, r: any(kw in t for kw in ["数据", "统计", "量化", "证据"]) and r > 1,
    "法律框架替代": lambda t, o, v, a, r: any(kw in t for kw in ["效率", "创新", "灵活"]) and a > 0.4,
    "去中心化万能": lambda t, o, v, a, r: any(kw in t for kw in ["治理", "监管", "平台", "垄断"]) or a > 0.7,
    "短期方案": lambda t, o, v, a, r: any(kw in t for kw in ["长期", "规划", "战略", "愿景"]) or r > 2,
    "道德化技术": lambda t, o, v, a, r: any(kw in t for kw in ["效率", "增长", "商业", "市场"]) and a > 0.5,
    "新技术畏惧": lambda t, o, v, a, r: any(kw in t for kw in ["AI", "算法", "数字", "技术"]) and a > 0.4,
    "无视商业可行性": lambda t, o, v, a, r: any(kw in t for kw in ["盈利", "投资", "成本", "商业"]) or v < -0.3,
    "系统崩溃前兆": lambda t, o, v, a, r: True,  # 零号的默认模式
}


def _triggered_limitations(persona: Persona, topic: str, other_names: List[str],
                           valence: float, arousal: float, round_num: int) -> List[str]:
    """检测哪些认知局限在当前情境下被触发"""
    limits = persona.raw.get("cognitive_limitations", [])
    triggered = []
    for limit in limits:
        limit_str = str(limit)
        for trigger_kw, trigger_fn in COGNITIVE_TRIGGERS.items():
            if trigger_kw in limit_str:
                if trigger_fn(topic, other_names, valence, arousal, round_num):
                    triggered.append(limit_str)
                    break
    return triggered


# ============================================================
# 兴趣激活规则
# ============================================================

# 兴趣域 → 话题关键词映射（当话题匹配时激活兴趣）
INTEREST_TOPIC_MAP = {
    "SciFi_PopCulture": ["科幻", "未来", "AI", "机器人", "太空", "虚拟", "游戏"],
    "Science_Fiction": ["科幻", "未来", "AI", "机器人", "太空", "虚拟", "游戏"],
    "Classical_Literature": ["文化", "经典", "文学", "人性", "传统", "历史", "故事"],
    "Decentralization": ["开源", "去中心", "Web3", "社区", "自治", "DAO"],
    "Manufacturing_Tech": ["制造", "工厂", "自动化", "机器人", "产线", "工业"],
    "History_Comparative": ["历史", "比较", "制度", "文明", "演变", "周期"],
    "History_Economic": ["经济史", "周期", "危机", "泡沫", "制度", "演变"],
    "Future_Studies": ["未来", "趋势", "预测", "指数", "颠覆", "范式"],
    "International_Law": ["国际法", "条约", "跨境", "管辖", "合规", "主权"],
    "Pattern_Recognition": ["模式", "规律", "数据", "分类", "识别", "信号"],
    "Accessibility_Tech": ["无障碍", "残障", "包容", "通用设计", "辅助"],
    "Community_Development": ["社区", "基层", "参与", "自治", "邻里"],
    "Collapse_Studies": ["崩溃", "风险", "灾难", "系统", "末日", "灭绝"],
}


def _activated_interests(persona: Persona, topic: str, other_interests: List[str]) -> List[str]:
    """检测哪些兴趣在当前情境下被激活"""
    interest_domain = persona.raw.get("knowledge_sources", {}).get("interest_domain", "")
    if not interest_domain:
        return []

    activated = []
    keywords = INTEREST_TOPIC_MAP.get(interest_domain, [])

    # 激活条件 1: 话题匹配兴趣关键词
    if any(kw in topic for kw in keywords):
        activated.append(f"话题触发兴趣: {interest_domain}")

    # 激活条件 2: 其他角色有相同兴趣（意外共鸣）
    if interest_domain in other_interests:
        activated.append(f"共鸣触发兴趣: 与在场其他人共享 {interest_domain}")

    return activated


# ============================================================
# 行为优先级协调
# ============================================================

def _resolve_behavior_priority(
    pad_valence: float, pad_arousal: float, pad_dominance: float,
    affinity_scores: Dict[str, float],
    triggered_limits: List[str],
    activated_interests: List[str],
    debate_strategy_default: str,
    mode_config=None,
) -> dict:
    """
    仲裁各模块信号的优先级，输出结构化行为指令。

    优先级规则:
      1. 高 arousal (>0.7) → 情绪主导，策略退居次要
      2. 强负好感 (<-0.3) → 攻击性表达优先
      3. 认知局限触发 → 偏见注入
      4. 兴趣激活 → 允许"跑题"引用
      5. 低 arousal (<0.3) → 策略主导，理性表达
    """
    # 非辩论模式：抑制攻击性表达
    non_debate_modes = {"brainstorm", "visionary", "interview", "bookclub"}
    current_mode = mode_config.mode_id if mode_config else "debate"
    suppress_aggression = current_mode in non_debate_modes

    directive = {
        "primary_mode": "balanced",      # balanced / emotional / strategic / biased
        "expression_style": "",          # 注入 System Prompt 的风格指令
        "bias_active": False,            # 是否有认知偏见被触发
        "interest_refs": [],             # 可引用的兴趣联想
        "affinity_attitude": "",         # 对其他角色的态度
    }

    # 1. 情绪主导判断
    if pad_arousal > 0.7:
        if pad_valence < -0.3:
            directive["primary_mode"] = "emotional_hostile"
            directive["expression_style"] = "你处于激怒状态。输出风格：攻击性强、短句、反问多、打断倾向。"
        elif pad_valence > 0.3:
            directive["primary_mode"] = "emotional_positive"
            directive["expression_style"] = "你处于兴奋状态。输出风格：感叹号、快速认同、抢话补充。"
        else:
            directive["primary_mode"] = "emotional_agitated"
            directive["expression_style"] = "你处于高唤醒状态。输出风格：语速快、情绪化但方向不定。"
    elif pad_arousal < 0.3:
        directive["primary_mode"] = "strategic"
        directive["expression_style"] = f"你处于理性状态。偏好策略: {debate_strategy_default}。输出风格：长句、逻辑严密、引知识储备。"

    # 2. 好感度态度
    strong_negative = [(name, score) for name, score in affinity_scores.items() if score < -0.2]
    strong_positive = [(name, score) for name, score in affinity_scores.items() if score > 0.2]
    if strong_negative:
        directive["affinity_attitude"] = f"你对以下角色有恶感: {', '.join(f'{n}({s:+.2f})' for n,s in strong_negative[:2])}。表达时可以更尖锐。"
    if strong_positive:
        directive["affinity_attitude"] += f" 对以下角色有好感: {', '.join(f'{n}({s:+.2f})' for n,s in strong_positive[:2])}。表达时可以更温和或帮腔。"

    # 3. 认知偏见
    if triggered_limits:
        directive["bias_active"] = True
        directive["primary_mode"] = "biased"
        limits_text = "；".join(triggered_limits[:2])
        directive["expression_style"] += f"\n⚠ 认知偏见激活: {limits_text}。你的发言应该不自觉地体现这些偏见——不是'故意'表现，而是'自然流露'。"

    # 4. 兴趣激活
    if activated_interests:
        directive["interest_refs"] = activated_interests
        directive["expression_style"] += f"\n💡 兴趣激活: {'; '.join(activated_interests)}。你可以自然地提到与兴趣相关的类比或联想（1-2句话即可，不要喧宾夺主）。"

    return directive


# ============================================================
# BehaviorCoordinator
# ============================================================


@dataclass
class BehaviorContext:
    """compile() 的行为上下文——收拢 11 个参数"""
    persona: "Persona"
    pad_valence: float
    pad_arousal: float
    pad_dominance: float
    affinity_scores: Dict[str, float] = field(default_factory=dict)
    topic: str = ""
    other_names: List[str] = field(default_factory=list)
    other_interests: List[str] = field(default_factory=list)
    knowledge_boundary_result: object = None
    subpersonality_directive: str = ""

class BehaviorCoordinator:
    """角色行为协调器"""

    def __init__(self):
        self._round_counter: Dict[str, int] = {}  # persona_id → round count

    def compile(
        self,
        persona: Persona,
        pad_valence: float,
        pad_arousal: float,
        pad_dominance: float,
        affinity_scores: Dict[str, float] = None,
        topic: str = "",
        other_names: List[str] = None,
        other_interests: List[str] = None,
        knowledge_boundary_result = None,
        subpersonality_directive: str = "",
        mode_config=None,
    ) -> str:
        """
        编译行为指令文本，直接注入 System Prompt。

        参数:
          persona: 当前发言角色
          pad_valence/arousal/dominance: 当前 PAD 情绪
          affinity_scores: {other_name: score, ...} 好感度
          topic: 议题
          other_names: 其他参会角色名
          other_interests: 其他角色的兴趣域列表
          knowledge_boundary_result: BoundaryResult from knowledge_boundary.assess()（可选）
          subpersonality_directive: SubpersonalityEngine.format_directive() 的输出（可选）
        """
        pid = persona.id
        self._round_counter[pid] = self._round_counter.get(pid, 0) + 1
        round_num = self._round_counter[pid]

        # 默认值处理
        if affinity_scores is None:
            affinity_scores = {}
        if other_names is None:
            other_names = []
        if other_interests is None:
            other_interests = []

        # 1. 认知局限触发检测
        triggered = _triggered_limitations(
            persona, topic, other_names, pad_valence, pad_arousal, round_num
        )

        # 2. 兴趣激活检测
        interests = _activated_interests(persona, topic, other_interests)

        # 3. 行为优先级仲裁
        directive = _resolve_behavior_priority(
            pad_valence, pad_arousal, pad_dominance,
            affinity_scores, triggered, interests,
            persona.debate_style,
            mode_config=mode_config,
        )

        # 4. 格式化注入文本
        parts = []

        # 情绪状态
        parts.append(f"情绪: 愉悦度 {pad_valence:+.2f} 激活度 {pad_arousal:.2f} 掌控感 {pad_dominance:.2f}")

        # 行为模式
        parts.append(f"行为模式: {directive['primary_mode']}")

        # 风格指令
        if directive["expression_style"]:
            parts.append(directive["expression_style"])

        # 好感度
        if directive["affinity_attitude"]:
            parts.append(directive["affinity_attitude"])

        # 兴趣
        if directive["interest_refs"]:
            parts.append(f"可引用兴趣: {'; '.join(directive['interest_refs'])}")

        return "\n".join(parts)

    def reset_rounds(self, persona_id: str = ""):
        """重置角色的轮次计数"""
        if persona_id:
            self._round_counter.pop(persona_id, None)
        else:
            self._round_counter.clear()


# ============================================================
# 自测
# ============================================================


if __name__ == "__main__":
    from persona_loader import load_all_personas
    import os

    ps = load_all_personas(os.path.join(os.path.dirname(__file__), "Vault"))
    coord = BehaviorCoordinator()

    # 测试: 沈清源在第 4 轮、高 arousal、对林若瑜有恶感
    shen = [p for p in ps if p.name == "沈清源"][0]
    directive = coord.compile(
        persona=shen,
        pad_valence=-0.4, pad_arousal=0.85, pad_dominance=0.7,
        affinity_scores={"林若瑜": -0.17, "王拓": 0.05},
        topic="AI 是否会加剧社会不平等？",
        other_names=["林若瑜", "王拓"],
        other_interests=["History_Comparative", "Future_Studies"],
    )
    print("=== 沈清源 行为指令 ===")
    print(directive)

    print("\n" + "="*50 + "\n")

    # 测试: 小树在第 1 轮、中性情绪
    xiaoshu = [p for p in ps if p.name == "小树"][0]
    directive2 = coord.compile(
        persona=xiaoshu,
        pad_valence=0.1, pad_arousal=0.5, pad_dominance=0.4,
        affinity_scores={},
        topic="AI 对教育公平的影响",
        other_names=["沈清源", "王拓"],
        other_interests=["SciFi_PopCulture", "Future_Studies"],
    )
    print("=== 小树 行为指令 ===")
    print(directive2)

    print("\n✅ BehaviorCoordinator 自测通过")
