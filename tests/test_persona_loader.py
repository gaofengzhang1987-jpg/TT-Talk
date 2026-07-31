# -*- coding: utf-8 -*-
"""persona_loader OCEAN schema 归一化回归测试"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from persona_loader import load_all_personas


VAULT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Vault")
OCEAN_KEYS = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")


def test_all_loaded_personas_have_ocean():
    personas = load_all_personas(VAULT)
    assert personas, "角色池不应为空"
    missing = [p.name for p in personas if not all(k in p.ocean for k in OCEAN_KEYS)]
    assert not missing, f"以下角色缺少完整 OCEAN: {missing}"


def test_schema_variants_are_normalized():
    personas = {p.name: p for p in load_all_personas(VAULT)}

    # 顶层 ocean
    assert personas["弦子"].ocean["openness"] == 0.95
    # 顶层大写 OCEAN
    assert personas["唐婉清"].ocean["openness"] == 0.85
    # personality.OCEAN
    assert personas["方可为"].ocean["agreeableness"] == 0.8
    # personality 直接内联
    assert personas["小满"].ocean["neuroticism"] == 0.4
    # 拼写修复后的 personality.OCEAN
    assert personas["秦正心"].ocean["openness"] == 0.55


def test_top_level_basic_profile_fallback():
    personas = {p.name: p for p in load_all_personas(VAULT)}
    basic = personas["陆辞"].raw["basic_profile"]
    assert basic["occupation"] == "独立书店老板/业余哲学研究者"
    assert basic["education"] == "复旦大学哲学系肄业"
    assert basic["age"] == 45


def test_blindspots_schema_variants_are_normalized():
    personas = {p.name: p for p in load_all_personas(VAULT)}
    assert "宏观经济" in personas["阿坤"].domain_blindspots
    assert "科技投资" in personas["老洪"].domain_blindspots
    assert "量化分析和数据驱动决策；不信任“测量”能捕捉人类的经验" in personas["陆辞"].domain_blindspots
    assert any("政策分析" in x for x in personas["花姐"].domain_blindspots)
