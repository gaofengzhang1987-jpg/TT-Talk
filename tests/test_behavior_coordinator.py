# -*- coding: utf-8 -*-
"""behavior_coordinator 单元测试"""

import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from behavior_coordinator import (
    BehaviorCoordinator,
    _triggered_limitations,
    _activated_interests,
    _resolve_behavior_priority,
)
from persona_loader import load_all_personas

VAULT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Vault")

@pytest.fixture(scope="module")
def personas():
    return {p.name: p for p in load_all_personas(VAULT)}

@pytest.fixture
def coord():
    return BehaviorCoordinator()


class TestCognitiveLimits:
    def test_shen_puritan_capital_fairness_triggers(self, personas):
        shen = personas["沈清源"]
        triggered = _triggered_limitations(shen, "AI 是否会加剧社会不平等？", ["林若瑜"], -0.3, 0.7, 3)
        assert len(triggered) > 0, "高 arousal + 公平话题应该触发认知局限"

    def test_shen_low_arousal_no_trigger(self, personas):
        shen = personas["沈清源"]
        triggered = _triggered_limitations(shen, "AI 技术发展趋势", ["王拓"], 0.1, 0.2, 1)
        assert len(triggered) == 0, "低 arousal + 技术话题不应触发社会和公平相关局限"


class TestInterestActivation:
    def test_shen_scifi_topic_match(self, personas):
        shen = personas["沈清源"]
        activated = _activated_interests(shen, "AI 是否会让人类像科幻电影里一样被奴役？", [])
        assert len(activated) > 0, "科幻话题应触发沈清源的 SciFi 兴趣"

    def test_xiaoshu_no_match(self, personas):
        xiaoshu = personas["小树"]
        activated = _activated_interests(xiaoshu, "货币政策分析", [])
        assert len(activated) == 0

    def test_resonance_activation(self, personas):
        shen = personas["沈清源"]
        activated = _activated_interests(shen, "科幻电影中的 AI 伦理", ["SciFi_PopCulture"])
        assert any("共鸣" in a for a in activated), "共享兴趣应触发共鸣"


class TestPriorityResolution:
    def test_high_arousal_hostile(self):
        d = _resolve_behavior_priority(-0.4, 0.85, 0.7, {"林若瑜": -0.3}, [], [], "Data Challenge")
        assert d["primary_mode"] == "emotional_hostile"

    def test_low_arousal_strategic(self):
        d = _resolve_behavior_priority(0.1, 0.2, 0.5, {}, [], [], "Honest Questioning")
        assert d["primary_mode"] == "strategic"

    def test_bias_active_with_limits(self):
        d = _resolve_behavior_priority(0.2, 0.2, 0.5, {}, ["资本与效率偏见"], [], "Data Challenge")
        assert d["bias_active"] is True
        assert d["primary_mode"] == "biased"


class TestCompile:
    def test_compile_returns_string(self, coord, personas):
        shen = personas["沈清源"]
        result = coord.compile(shen, -0.2, 0.5, 0.5, {}, "测试议题", ["林若瑜"], [])
        assert isinstance(result, str)
        assert "情绪" in result

    def test_compile_with_affinity(self, coord, personas):
        shen = personas["沈清源"]
        result = coord.compile(shen, 0.1, 0.5, 0.5, {"林若瑜": 0.3}, "测试议题", ["林若瑜"], [])
        assert "好感" in result.lower() or "affinity" in result.lower()

    def test_compile_with_interests(self, coord, personas):
        shen = personas["沈清源"]
        result = coord.compile(shen, 0.1, 0.5, 0.5, {}, "科幻电影中的 AI", ["林若瑜"], [])
        assert "SciFi" in result or "兴趣" in result

    def test_round_counter_increments(self, coord, personas):
        shen = personas["沈清源"]
        coord.compile(shen, 0.1, 0.5, 0.5, {}, "话题", [], [])
        assert coord._round_counter[shen.id] == 1
