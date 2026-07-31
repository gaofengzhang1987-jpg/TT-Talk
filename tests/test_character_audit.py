# -*- coding: utf-8 -*-
"""character_audit --health 数据计算单元测试"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from persona_loader import Persona
from character_audit import build_health_report


def _persona(id_: str, name: str, domain: str, raw_id: str = None) -> Persona:
    raw = {"domain": domain}
    if raw_id:
        raw["id"] = raw_id
    else:
        raw["persona_id"] = id_
    return Persona(id=id_, name=name, avatar_title="", occupation="", raw=raw)


def _fixture():
    personas = [
        _persona("P-012", "沈清源", "Finance_Capital"),
        _persona("弦子.md", "弦子", "Creative_Audio", raw_id="P-CR01"),
        _persona("P-051", "王拓", "Tech_Elites"),
        _persona("沉睡.md", "沉睡角色", "Time_Deep", raw_id="P-SLP01"),
    ]
    sessions = [{"personas": ["P-051", "P-012"]}, {"personas": ["P-051", "P-012"]}]
    sessions += [{"personas": ["P-051"]} for _ in range(14)]
    sessions.append({"personas": ["P-051", "P-CR01"]})
    tracker = {
        "sessions": sessions,
        "growth_log": {
            "P-012": [1, 2, 3, 4, 5],
            "P-051": [1],
        },
    }
    niche_map = {
        "P-012": {"niche": "Finance_Capital"},
        "P-051": {"niche": "Tech_Elites"},
    }
    return personas, tracker, niche_map


def test_legacy_id_maps_to_persona():
    personas, tracker, niche_map = _fixture()
    report = build_health_report(personas, tracker, niche_map)
    assert report["usage"]["弦子"] == 1
    assert report["usage"]["沈清源"] == 2
    assert report["usage"]["王拓"] == 17


def test_niche_falls_back_to_domain():
    personas, tracker, niche_map = _fixture()
    report = build_health_report(personas, tracker, niche_map)
    assert report["niche_by_name"]["弦子"] == "Creative_Audio"
    assert report["niche_by_name"]["沉睡角色"] == "Time_Deep"
    assert "Unknown" not in report["niche_by_name"].values()


def test_status_flags():
    personas, tracker, niche_map = _fixture()
    report = build_health_report(personas, tracker, niche_map)
    assert report["cold"] == ["沈清源"]
    assert report["sleeping"] == ["沉睡角色"]
    assert report["hot"] == ["王拓"]


def test_recent_coverage_and_empty_niches():
    personas, tracker, niche_map = _fixture()
    report = build_health_report(personas, tracker, niche_map)
    assert report["recent_n"] == 10
    assert report["recent_niches"] == {"Tech_Elites", "Creative_Audio"}
    assert report["empty_niches"] == ["Time_Deep"]
