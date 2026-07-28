# -*- coding: utf-8 -*-
"""reflection 单元测试"""

import os, sys, tempfile, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from reflection import (
    ReflectionResult, InsightItem, BiasIntensityChange,
    save_reflection_to_knowledge, save_knowledge_gained,
    save_bias_state, save_interest_hints,
)

class TestModels:
    def test_reflection_result_creation(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=["模式A"], growth_edges=["盲区B"], insights=[])
        assert r.persona_name == "test"
        assert len(r.cognitive_patterns) == 1

    def test_new_fields_default(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[])
        assert r.knowledge_gained == []
        assert r.bias_intensity_changes == []
        assert r.new_interest_hints == []

    def test_bias_change_model(self):
        bc = BiasIntensityChange(bias_name="零和", was_challenged=True, intensity_change="slightly_weakened", evidence="第3轮")
        assert bc.was_challenged
        assert bc.intensity_change == "slightly_weakened"


class TestSaveFunctions:
    def test_save_reflection(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=["模式A"], growth_edges=["盲区B"], insights=[
            InsightItem(focal_point="f", insight="i", evidence="e")
        ])
        with tempfile.TemporaryDirectory() as d:
            p = save_reflection_to_knowledge(r, "test", d, "topic", "s1")
            assert os.path.exists(p)
            with open(p) as f:
                assert "模式A" in f.read()

    def test_save_knowledge_gained(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[],
                             knowledge_gained=["学到A", "学到B"])
        with tempfile.TemporaryDirectory() as d:
            files = save_knowledge_gained(r, d, "topic", "s1")
            assert len(files) == 2

    def test_save_bias_state(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[],
                             bias_intensity_changes=[
                                 BiasIntensityChange(bias_name="零和", was_challenged=True,
                                                     intensity_change="slightly_weakened", evidence="ev")
                             ])
        with tempfile.TemporaryDirectory() as d:
            p = save_bias_state(r, d)
            assert os.path.exists(p)
            with open(p) as f:
                content = f.read()
                assert "零和" in content
                assert "slightly_weakened" in content

    def test_save_bias_state_no_changes(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[])
        with tempfile.TemporaryDirectory() as d:
            p = save_bias_state(r, d)
            assert os.path.exists(p)

    def test_save_interest_hints(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[],
                             new_interest_hints=["对教育经济产生兴趣"])
        with tempfile.TemporaryDirectory() as d:
            files = save_interest_hints(r, d, "s1")
            assert len(files) == 1

    def test_save_empty_hints(self):
        r = ReflectionResult(persona_name="test", cognitive_patterns=[], growth_edges=[], insights=[])
        with tempfile.TemporaryDirectory() as d:
            files = save_interest_hints(r, d, "s1")
            assert files == []
