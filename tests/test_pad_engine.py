"""pad_engine 单元测试 (TDD)"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from pad_engine import (
    decay_emotion,
    is_high_arousal,
    format_emotion_context,
    format_emotion_for_style,
    BASELINE_AROUSAL,
    BASELINE_VALENCE,
    BASELINE_DOMINANCE,
)


class TestDecay:
    def test_high_arousal_converges_to_baseline_not_zero(self):
        """高 arousal 收敛到基线而非 0"""
        a = 0.9
        for _ in range(10):
            _, a, _ = decay_emotion(0.5, a, 0.5)
        assert a >= 0.25  # 不应低于基线太多

    def test_extreme_valence_decays(self):
        """极端 valence 向基线衰减"""
        v, _, _ = decay_emotion(-0.9, 0.5, 0.5)
        assert -0.9 < v < -0.7  # 缓解但不立刻平复

    def test_baseline_convergence(self):
        """基线值本身不变"""
        v, a, d = decay_emotion(
            BASELINE_VALENCE, BASELINE_AROUSAL, BASELINE_DOMINANCE
        )
        assert abs(v - BASELINE_VALENCE) < 0.01
        assert abs(a - BASELINE_AROUSAL) < 0.01
        assert abs(d - BASELINE_DOMINANCE) < 0.01

    def test_output_in_range(self):
        """输出始终在合法范围"""
        v, a, d = decay_emotion(1.0, 1.0, 1.0)
        assert -1.0 <= v <= 1.0
        assert 0.0 <= a <= 1.0
        assert 0.0 <= d <= 1.0

    def test_output_in_range_negative(self):
        """负 valence 也不溢出"""
        v, a, d = decay_emotion(-1.0, 0.0, 0.0)
        assert -1.0 <= v <= 1.0
        assert 0.0 <= a <= 1.0
        assert 0.0 <= d <= 1.0

    def test_arousal_decays_faster_than_valence(self):
        """Arousal 衰减快于 Valence"""
        v, a, _ = decay_emotion(0.9, 0.9, 0.5)
        # arousal 从 0.9 衰减比 valence 从 0.9 衰减更多
        arousal_drop = 0.9 - a
        valence_drop = 0.9 - v
        assert arousal_drop > valence_drop

    def test_multi_round_trajectory(self):
        """6 轮轨迹验证"""
        v, a, d = 0.8, 0.9, 0.7
        trajectory_arousal = [a]
        for _ in range(6):
            v, a, d = decay_emotion(v, a, d)
            trajectory_arousal.append(a)

        # 单调递减
        for i in range(len(trajectory_arousal) - 1):
            assert trajectory_arousal[i] >= trajectory_arousal[i + 1]

        # 最终不归零
        assert trajectory_arousal[-1] > 0.25


class TestThreshold:
    def test_high_arousal_detected(self):
        assert is_high_arousal(0.8) is True

    def test_low_arousal_not_detected(self):
        assert is_high_arousal(0.3) is False


class TestFormatting:
    def test_emotion_context_contains_values(self):
        ctx = format_emotion_context(0.5, 0.7, 0.6)
        assert "+0.50" in ctx or "0.50" in ctx
        assert "0.70" in ctx
        assert "0.60" in ctx

    def test_high_arousal_style(self):
        s = format_emotion_for_style(-0.3, 0.8, 0.5)
        assert "激怒" in s or "攻击" in s

    def test_rational_style(self):
        s = format_emotion_for_style(0.0, 0.2, 0.5)
        assert "理性" in s

    def test_excited_style(self):
        s = format_emotion_for_style(0.5, 0.8, 0.5)
        assert "兴奋" in s

    def test_cold_style(self):
        s = format_emotion_for_style(-0.5, 0.2, 0.5)
        assert "冷漠" in s
