# -*- coding: utf-8 -*-
"""select_speaker 模块单元测试"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from select_speaker import (
    QuotaTracker,
    create_selector_func,
    _euclidean_distance,
    _detect_rebuttal_target,
    _pick_tension_max,
    _get_last_speaker,
    _get_last_content,
)


# ============================================================
# A1: QuotaTracker 基础测试
# ============================================================


class TestQuotaTracker:
    def test_init(self):
        qt = QuotaTracker(["A", "B", "C"], quota_per_agent=3)
        assert qt.remaining("A") == 3
        assert qt.remaining("B") == 3
        assert qt.can_speak("A")
        assert not qt.all_exhausted()

    def test_consume_and_exhaust(self):
        qt = QuotaTracker(["A", "B"], quota_per_agent=2)
        qt.consume("A")
        qt.consume("A")
        assert not qt.can_speak("A")
        assert qt.can_speak("B")
        assert not qt.all_exhausted()
        qt.consume("B")
        qt.consume("B")
        assert qt.all_exhausted()

    def test_refresh(self):
        qt = QuotaTracker(["A"], quota_per_agent=2)
        qt.consume("A")
        qt.consume("A")
        assert qt.all_exhausted()
        qt.refresh_all()
        assert qt.remaining("A") == 2
        assert not qt.all_exhausted()

    def test_consume_tracks_total(self):
        qt = QuotaTracker(["A", "B"], quota_per_agent=3)
        qt.consume("A")
        qt.consume("A")
        qt.consume("B")
        assert qt.total_spoken["A"] == 2
        assert qt.total_spoken["B"] == 1

    def test_consume_errors(self):
        qt = QuotaTracker(["A"], quota_per_agent=1)
        qt.consume("A")
        with pytest.raises(ValueError):
            qt.consume("A")  # 配额已耗尽
        with pytest.raises(KeyError):
            qt.consume("X")  # 未知角色

    def test_refresh_count(self):
        qt = QuotaTracker(["A", "B"], quota_per_agent=1)
        assert qt.refresh_count == 0
        qt.consume("A")
        qt.consume("B")
        assert qt.all_exhausted()
        qt.refresh_all()
        assert qt.refresh_count == 1


# ============================================================
# A2: QuotaTracker 边界测试
# ============================================================


class TestQuotaEdge:
    def test_multi_refresh_cycle(self):
        qt = QuotaTracker(["A", "B", "C"], quota_per_agent=3)
        # 第一轮：全部消耗 → refresh
        for _ in range(9):
            for n in ["A", "B", "C"]:
                if qt.can_speak(n):
                    qt.consume(n)
                    break
        assert qt.all_exhausted()
        qt.refresh_all()
        assert not qt.all_exhausted()
        assert qt.remaining("A") == 3

    def test_empty_agent_names(self):
        with pytest.raises(ValueError):
            QuotaTracker([], quota_per_agent=3)

    def test_zero_quota(self):
        with pytest.raises(ValueError):
            QuotaTracker(["A"], quota_per_agent=0)

    def test_single_agent(self):
        qt = QuotaTracker(["A"], quota_per_agent=5)
        for _ in range(5):
            qt.consume("A")
        assert qt.total_spoken["A"] == 5
        assert qt.all_exhausted()


# ============================================================
# B1: selector_func 逻辑测试
# ============================================================


def _make_msg(source: str, content: str):
    """创建模拟消息对象"""
    class FakeMsg:
        pass
    m = FakeMsg()
    m.source = source
    m.content = content
    return m


class TestSelectorFunc:
    def test_first_turn_neutral(self):
        """首轮选中立角色"""
        selector = create_selector_func(
            ["沈清源", "林若瑜", "王拓"],
            neutral_agent="林若瑜",
        )
        result = selector([])
        assert result == "林若瑜"

    def test_first_turn_random_without_neutral(self):
        """首轮无中立角色 → 随机但应该是有效角色"""
        selector = create_selector_func(
            ["A", "B", "C"],
        )
        result = selector([])
        assert result in ["A", "B", "C"]

    def test_tension_pick(self):
        """对撞优先：沈清源说完后应选林若瑜（最大距离）"""
        vectors = {
            "沈清源": {"tech": 0.8, "capital": 0.9, "risk": 0.7, "time": 0.8},
            "林若瑜": {"tech": -0.7, "capital": -0.5, "risk": 0.3, "time": 0.6},
            "王拓": {"tech": 0.95, "capital": 0.3, "risk": 0.9, "time": 0.95},
        }
        selector = create_selector_func(
            ["沈清源", "林若瑜", "王拓"],
            matrix_vectors_all=vectors,
            neutral_agent="沈清源",
        )
        # 首轮：沈清源
        r1 = selector([])
        assert r1 == "沈清源"
        # 第二轮：对撞优先 → 林若瑜（距离最大）
        r2 = selector([_make_msg("沈清源", "AI 改变社会结构")])
        assert r2 == "林若瑜"

    def test_rebuttal_exception(self):
        """反驳例外：沈清源点名王拓 → 王拓优先回应"""
        vectors = {
            "沈清源": {"t": 0.8, "c": 0.9},
            "林若瑜": {"t": -0.7, "c": -0.5},
            "王拓": {"t": 0.95, "c": 0.3},
        }
        selector = create_selector_func(
            ["沈清源", "林若瑜", "王拓"],
            matrix_vectors_all=vectors,
            neutral_agent="沈清源",
        )
        # 首轮：沈清源
        selector([])
        # 沈清源发言点名王拓
        r = selector([_make_msg("沈清源", "王拓你怎么看这个数据漏洞？")])
        assert r == "王拓"  # 反驳例外优先于对撞优先

    def test_rebuttal_once_per_refresh(self):
        """反驳例外每轮 refresh 最多 1 次"""
        vectors = {
            "A": {"x": 1.0},
            "B": {"x": -1.0},
            "C": {"x": 0.0},
        }
        selector = create_selector_func(
            ["A", "B", "C"],
            matrix_vectors_all=vectors,
            neutral_agent="A",
        )
        # 首轮 A
        selector([])
        # A 点名 B → B 回应（反驳例外触发）
        r1 = selector([_make_msg("A", "B 你同意吗？")])
        assert r1 == "B"
        # B 回应后又点名 A → 反驳例外本轮已用，不应再触发
        r2 = selector([
            _make_msg("A", "B 你同意吗？"),
            _make_msg("B", "A 你说得不对！"),
        ])
        assert r2 == "C"  # 反驳已用，平衡优先 → C最低发言(0次)


# ============================================================
# B2: 平衡性测试
# ============================================================


class TestBalance:
    def test_fifteen_turns_balance(self):
        """15 次选人中每人发言 3-7 次"""
        vectors = {
            "沈清源": {"tech": 0.8, "capital": 0.9, "risk": 0.7, "time": 0.8},
            "林若瑜": {"tech": -0.7, "capital": -0.5, "risk": 0.3, "time": 0.6},
            "王拓": {"tech": 0.95, "capital": 0.3, "risk": 0.9, "time": 0.95},
        }
        selector = create_selector_func(
            ["沈清源", "林若瑜", "王拓"],
            matrix_vectors_all=vectors,
            neutral_agent="林若瑜",
        )
        msgs = []
        for _ in range(15):
            next_speaker = selector(msgs)
            assert next_speaker is not None
            msgs.append(_make_msg(next_speaker, f"{next_speaker}的发言"))

        counts = selector.tracker.total_spoken
        for name in ["沈清源", "林若瑜", "王拓"]:
            assert 3 <= counts[name] <= 7, (
                f"{name} 发言 {counts[name]} 次，超出 [3, 7] 范围"
            )

    def test_missing_vectors_default(self):
        """缺少 matrix_vectors 时不崩溃"""
        selector = create_selector_func(
            ["A", "B", "C"],
            neutral_agent="A",
        )
        selector([])
        r = selector([_make_msg("A", "hello")])
        assert r in ["B", "C"]


# ============================================================
# 工具函数测试
# ============================================================


class TestUtils:
    def test_euclidean_same(self):
        assert _euclidean_distance({"a": 1.0}, {"a": 1.0}) == 0.0

    def test_euclidean_diff(self):
        d = _euclidean_distance({"a": 0.0}, {"a": 3.0})
        assert d == pytest.approx(3.0)

    def test_euclidean_missing_key(self):
        d = _euclidean_distance({"a": 1.0}, {"b": 1.0})
        assert d == pytest.approx(1.414, abs=0.01)

    def test_detect_rebuttal_hit(self):
        r = _detect_rebuttal_target(
            "王拓你怎么看？", ["沈清源", "林若瑜", "王拓"], "沈清源", False
        )
        assert r == "王拓"

    def test_detect_rebuttal_miss(self):
        r = _detect_rebuttal_target(
            "AI 改变社会结构", ["沈清源", "林若瑜", "王拓"], "沈清源", False
        )
        assert r is None

    def test_detect_rebuttal_used(self):
        r = _detect_rebuttal_target(
            "王拓你怎么看？", ["沈清源", "林若瑜", "王拓"], "沈清源", True
        )
        assert r is None  # rebuttal_used_this_refresh=True

    def test_detect_rebuttal_self(self):
        r = _detect_rebuttal_target(
            "我沈清源认为", ["沈清源", "林若瑜"], "沈清源", False
        )
        assert r is None  # 不匹配自己

    def test_get_last_speaker(self):
        msgs = [_make_msg("A", "hello"), _make_msg("B", "world")]
        assert _get_last_speaker(msgs) == "B"

    def test_get_last_content(self):
        msgs = [_make_msg("A", "hello"), _make_msg("B", "world")]
        assert _get_last_content(msgs) == "world"
