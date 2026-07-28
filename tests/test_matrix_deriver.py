# -*- coding: utf-8 -*-
"""matrix_deriver 单元测试"""

import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from matrix_deriver import derive_matrix, _keyword_derive
from persona_loader import load_all_personas

VAULT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Vault")

@pytest.fixture(scope="module")
def personas():
    return {p.name: p for p in load_all_personas(VAULT)}


class TestKeywordDerive:
    def test_returns_five_dims(self, personas):
        shen = personas["沈清源"]
        result = _keyword_derive(shen)
        assert len(result) == 5

    def test_all_in_range(self, personas):
        for p in personas.values():
            result = _keyword_derive(p)
            for k, v in result.items():
                assert -1.0 <= v <= 1.0, f"{p.name}.{k} = {v} 超出范围"

    def test_shen_efficiency_oriented(self, personas):
        shen = personas["沈清源"]
        result = _keyword_derive(shen)
        assert result["axiology_efficiency"] < -0.3, "沈清源应偏向效率"

    def test_xiaoshu_long_term(self, personas):
        xiaoshu = personas["小树"]
        result = _keyword_derive(xiaoshu)
        assert result["temporal_long"] < -0.3, "小树应有长期视野"

    def test_linghao_high_risk_sensitive(self, personas):
        linghao = personas["零号"]
        result = _keyword_derive(linghao)
        assert result["axiology_efficiency"] < 0, "零号应偏向效率导向"


class TestDeriveMatrix:
    def test_keyword_fallback(self, personas):
        shen = personas["沈清源"]
        result = derive_matrix(shen, use_llm=False)
        assert len(result) == 5

    def test_different_characters_different(self, personas):
        shen = personas["沈清源"]
        xiaoshu = personas["小树"]
        r1 = derive_matrix(shen, use_llm=False)
        r2 = derive_matrix(xiaoshu, use_llm=False)
        diffs = sum(1 for k in r1 if abs(r1[k] - r2[k]) > 0.1)
        assert diffs >= 2, f"两个角色应有显著差异，实际差异维度: {diffs}"


class TestPairDistances:
    def test_minimum_pair_distance(self, personas):
        names = list(personas.keys())
        vectors = {n: derive_matrix(personas[n], use_llm=False) for n in names}
        min_dist = float("inf")
        min_pair = ""
        for i in range(len(names)):
            for j in range(i+1, len(names)):
                dist = sum((vectors[names[i]][k] - vectors[names[j]][k])**2 for k in vectors[names[i]])**0.5
                if dist < min_dist:
                    min_dist = dist
                    min_pair = f"{names[i]}-{names[j]}"
        assert min_dist > 0.01, f"最近配对 {min_pair} 距离 {min_dist:.3f} 过近"

    def test_all_pairs_have_distance(self, personas):
        names = list(personas.keys())
        for i in range(len(names)):
            for j in range(i+1, len(names)):
                v1 = derive_matrix(personas[names[i]], use_llm=False)
                v2 = derive_matrix(personas[names[j]], use_llm=False)
                dist = sum((v1[k] - v2[k])**2 for k in v1)**0.5
                assert dist > 0, f"{names[i]}-{names[j]} 完全相同"

    def test_linghao_baidu_distinct(self, personas):
        """零号应有极端值以区别于其他角色"""
        linghao = derive_matrix(personas["零号"], use_llm=False)
        extremes = sum(1 for k, v in linghao.items() if abs(v) > 0.6)
        assert extremes >= 1, f"零号应有极端维度，实际极端维度数: {extremes}"
