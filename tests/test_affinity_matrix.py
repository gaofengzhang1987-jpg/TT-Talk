"""AffinityTracker 单元测试"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from affinity_matrix import AffinityTracker


class TestAffinityUpdate:
    def test_positive_valence_increases_affinity(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("A", "B", valence=0.6)
        assert tracker.get("A", "B") == pytest.approx(0.15)

    def test_negative_valence_decreases_affinity(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("A", "B", valence=-0.6)
        assert tracker.get("A", "B") == pytest.approx(-0.15)

    def test_neutral_valence_no_change(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("A", "B", valence=0.1)
        assert tracker.get("A", "B") == pytest.approx(0.0)

    def test_affinity_clamped_at_1(self):
        tracker = AffinityTracker(["A", "B"])
        for _ in range(20):
            tracker.update("A", "B", valence=0.9)
        assert tracker.get("A", "B") <= 1.0

    def test_affinity_clamped_at_minus_1(self):
        tracker = AffinityTracker(["A", "B"])
        for _ in range(20):
            tracker.update("A", "B", valence=-0.9)
        assert tracker.get("A", "B") >= -1.0


class TestAffinityDecay:
    def test_decay_reduces_all_affinities(self):
        tracker = AffinityTracker(["A", "B", "C"])
        tracker.update("A", "B", valence=0.8)
        tracker.update("B", "C", valence=-0.8)
        before_ab = tracker.get("A", "B")
        before_bc = tracker.get("B", "C")
        tracker.decay_all()
        assert abs(tracker.get("A", "B")) < abs(before_ab)
        assert abs(tracker.get("B", "C")) < abs(before_bc)

    def test_decay_converges_to_zero(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("A", "B", valence=0.8)
        for _ in range(100):
            tracker.decay_all()
        assert abs(tracker.get("A", "B")) < 0.01


class TestAffinityContext:
    def test_context_includes_nonzero_affinities(self):
        tracker = AffinityTracker(["A", "B", "C"])
        tracker.update("A", "B", valence=0.9)
        tracker.update("A", "C", valence=-0.9)
        ctx = tracker.context_for("A")
        assert "好感" in ctx
        assert "恶感" in ctx
        assert "B" in ctx
        assert "C" in ctx

    def test_context_excludes_near_zero(self):
        tracker = AffinityTracker(["A", "B"])
        ctx = tracker.context_for("A")
        assert ctx == ""  # 所有 affinity 接近 0

    def test_context_contains_score_values(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("A", "B", valence=0.8)
        ctx = tracker.context_for("A")
        assert "+0.15" in ctx


class TestAffinityEdge:
    def test_nonexistent_speaker(self):
        tracker = AffinityTracker(["A", "B"])
        tracker.update("X", "Y", valence=0.5)  # 不应崩溃

    def test_get_nonexistent_pair(self):
        tracker = AffinityTracker(["A", "B"])
        assert tracker.get("X", "Y") == 0.0

    def test_multiple_updates_accumulate(self):
        tracker = AffinityTracker(["A", "B"])
        for _ in range(5):
            tracker.update("A", "B", valence=0.8)
        assert tracker.get("A", "B") > 0.10  # 累积了多次
