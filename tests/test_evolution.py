"""EvolutionLedger 演变引擎测试"""

import json
import os
import tempfile
from evolution import EvolutionLedger, save_to_evolution, get_evolution_context_for_persona


class TestEvolutionLedger:

    def test_empty_ledger(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            assert not ledger.is_populated()
            assert ledger.evolution_context() == ""

    def test_record_and_read(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            ledger.record_session(
                ["倾向于用权力分析框架解构技术议题"],
                ["对技术实施的具体约束关注不足"],
                session_id="20260728-001", topic="AI 应该被监管吗？",
                date="2026-07-28",
            )
            assert ledger.is_populated()
            assert len(ledger.observations) == 2
            ctx = ledger.evolution_context()
            assert "权力分析框架" in ctx
            assert "具体约束" in ctx

    def test_multiple_sessions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            for i in range(5):
                ledger.record_session(
                    [f"session-{i} pattern A"], [],
                    session_id=f"sess-{i}", topic=f"topic-{i}",
                )
            assert len(ledger.observations) == 5

    def test_cluster_simple_repetition(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            for i in range(3):
                ledger.record_session(
                    ["倾向于用权力分析框架解构技术议题"], [],
                    session_id=f"sess-{i}", topic=f"topic-{i}",
                )
            traits = ledger.cluster_patterns(min_occurrences=3)
            assert len(traits) == 1
            assert traits[0]["occurrences"] == 3
            assert len(ledger.confirmed_traits) == 1

    def test_cluster_below_threshold(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            ledger.record_session(["pattern A"], [], "s-1", "t-1")
            ledger.record_session(["pattern B"], [], "s-2", "t-2")
            traits = ledger.cluster_patterns(min_occurrences=3)
            assert len(traits) == 0

    def test_evolution_context_with_traits(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            ledger.confirmed_traits.append({
                "type": "confirmed_trait",
                "category": "signature_pattern",
                "pattern": "过度依赖权力分析框架",
                "occurrences": 3,
            })
            ctx = ledger.evolution_context()
            assert "演化中的认知特征" in ctx
            assert "签名特征" in ctx

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = EvolutionLedger(tmpdir, "测试角色")
            ledger.record_session(["test pattern"], [], "s-1", "topic")
            ledger2 = EvolutionLedger(tmpdir, "测试角色")
            assert ledger2.is_populated()
            assert len(ledger2.observations) == 1


class TestSaveToEvolution:

    def test_save_to_evolution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger = save_to_evolution(
                "测试角色", tmpdir,
                ["cognitive pattern 1"], ["growth edge 1"],
                session_id="s-1", topic="test",
            )
            assert isinstance(ledger, EvolutionLedger)
            assert len(ledger.observations) == 2

    def test_get_evolution_context_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ctx = get_evolution_context_for_persona("test", tmpdir)
            assert ctx == ""
