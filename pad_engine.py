# -*- coding: utf-8 -*-
"""
pad_engine — PAD 三维情绪衰减引擎
=====================================
基于 PAD (Pleasure-Arousal-Dominance) 模型。

核心公式（带基线吸引力）：
  new = current × decay_rate + (1 - decay_rate) × baseline

  Valence:  0.85 × current + 0.15 × 0.10  (基线中性偏正 0.10)
  Arousal:  0.70 × current + 0.30 × 0.30  (基线低唤醒 0.30)
  Dominance:0.80 × current + 0.20 × 0.50  (基线中性 0.50)

设计意图：
  - Arousal 衰减最快（0.70）——激动消退快
  - Valence 衰减最慢（0.85）——情绪基调稳定
  - Dominance 中等（0.80）——控制感变化适度
  - 基线吸引力防止"全员归零"——情绪趋近基线而非 0

与设计文档 §8.4 的差异：
  原: Arousal × 0.8, Valence × 0.9（纯乘法，无基线）
  新: 乘法衰减 + 基线引力（解决 Q5 指出的"全员冷静"问题）

用法:
  from pad_engine import decay_emotion, format_emotion_context
  v, a, d = decay_emotion(0.8, 0.9, 0.7)
  ctx = format_emotion_context(v, a, d)
"""

from dataclasses import dataclass
from typing import Tuple


# ============================================================
# 衰减参数
# ============================================================


# 衰减速率（1.0 = 不衰减, 0.0 = 立即归基线）
DECAY_RATE_VALENCE = 0.85
DECAY_RATE_AROUSAL = 0.70
DECAY_RATE_DOMINANCE = 0.80

# 基线值（情绪长期趋近的目标值）
BASELINE_VALENCE = 0.10   # 中性偏正
BASELINE_AROUSAL = 0.30   # 低唤醒（平静但警觉）
BASELINE_DOMINANCE = 0.50  # 中性控制感

# 高唤醒阈值（触发"情绪失控"语言特征）
AROUSAL_HIGH_THRESHOLD = 0.70


# ============================================================
# 核心函数
# ============================================================


def decay_emotion(
    valence: float,
    arousal: float,
    dominance: float,
) -> Tuple[float, float, float]:
    """
    对 PAD 三维情绪应用一轮衰减。

    参数范围: valence ∈ [-1, 1], arousal ∈ [0, 1], dominance ∈ [0, 1]
    返回同范围的值。
    """
    new_valence = valence * DECAY_RATE_VALENCE + (1 - DECAY_RATE_VALENCE) * BASELINE_VALENCE
    new_arousal = arousal * DECAY_RATE_AROUSAL + (1 - DECAY_RATE_AROUSAL) * BASELINE_AROUSAL
    new_dominance = dominance * DECAY_RATE_DOMINANCE + (1 - DECAY_RATE_DOMINANCE) * BASELINE_DOMINANCE

    # 裁剪到合法范围
    new_valence = max(-1.0, min(1.0, new_valence))
    new_arousal = max(0.0, min(1.0, new_arousal))
    new_dominance = max(0.0, min(1.0, new_dominance))

    return (new_valence, new_arousal, new_dominance)


def is_high_arousal(arousal: float) -> bool:
    """判断是否处于高唤醒状态（触发语言特征变化）"""
    return arousal >= AROUSAL_HIGH_THRESHOLD


def format_emotion_context(valence: float, arousal: float, dominance: float) -> str:
    """
    格式化情绪上下文，注入 System Prompt。
    供下一轮发言时 LLM 感知当前情绪。
    """
    arousal_label = "高亢" if is_high_arousal(arousal) else "平静"
    valence_label = "愉悦" if valence > 0.3 else ("不悦" if valence < -0.3 else "中性")
    dominance_label = "主导" if dominance > 0.6 else ("顺从" if dominance < 0.4 else "中性")

    return (
        f"你当前的情绪状态：愉悦度 {valence:+.2f}({valence_label})，"
        f"激活度 {arousal:.2f}({arousal_label})，"
        f"掌控感 {dominance:.2f}({dominance_label})。"
    )


def format_emotion_for_style(valence: float, arousal: float, dominance: float) -> str:
    """
    格式化情绪 → 语言风格映射提示。
    对应设计文档 §8.3 的映射规则。
    """
    if arousal >= 0.6 and valence <= -0.2:
        return "你处于激怒状态。输出风格：攻击性强、短句、反问多。"
    elif arousal <= 0.3 and valence <= -0.2:
        return "你处于冷漠状态。输出风格：阴阳怪气、用词冷淡。"
    elif arousal >= 0.6 and valence >= 0.3:
        return "你处于兴奋状态。输出风格：感叹号、快速认同、抢话补充。"
    elif arousal <= 0.3 and -0.2 <= valence <= 0.3:
        return "你处于理性状态。输出风格：长句为主、逻辑严密。"
    else:
        return ""


# ============================================================
# 自测
# ============================================================


if __name__ == "__main__":
    # 测试高 arousal 衰减
    v, a, d = 0.8, 0.9, 0.7
    for i in range(6):
        print(f"  Turn {i}: V={v:+.2f} A={a:.2f} D={d:.2f} | {format_emotion_context(v, a, d)}")
        if i < 5:
            v, a, d = decay_emotion(v, a, d)

    print(f"\n  6 轮后收敛值: V={v:+.2f} (baseline={BASELINE_VALENCE}), A={a:.2f} (baseline={BASELINE_AROUSAL}), D={d:.2f} (baseline={BASELINE_DOMINANCE})")
    print(f"  Arousal 是否归零: {'❌ 是' if a < 0.05 else '✅ 否'}")
