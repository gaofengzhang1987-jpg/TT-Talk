"""模式感知 system_prompt 测试"""
from persona_loader import load_all_personas, Persona
from mode_loader import load_mode
from pathlib import Path

VAULT_ROOT = str(Path(__file__).parent.parent / "Vault")


class TestModeSystemPrompts:

    @classmethod
    def setup_class(cls):
        cls.all_p = load_all_personas(VAULT_ROOT)
        cls.p = cls.all_p[0]  # use first valid persona

    def test_visionary_prompt_has_mode_rules(self):
        mc = load_mode("visionary")
        sp = self.p.system_prompt(mode_config=mc)
        assert "可能性空间" in sp or "不追求" in sp, "visionary mode rules missing"

    def test_crisis_prompt_has_mode_rules(self):
        mc = load_mode("crisis")
        sp = self.p.system_prompt(mode_config=mc)
        assert "连锁反应" in sp or "缓解方案" in sp, "crisis mode rules missing"

    def test_interview_prompt_has_mode_rules(self):
        mc = load_mode("interview")
        sp = self.p.system_prompt(mode_config=mc)
        assert "主持" in sp or "提问" in sp or "引导" in sp, "interview mode rules missing"

    def test_bookclub_prompt_has_mode_rules(self):
        mc = load_mode("bookclub")
        sp = self.p.system_prompt(mode_config=mc)
        assert "材料" in sp or "解读" in sp or "原文" in sp, "bookclub mode rules missing"

    def test_debate_prompt_is_default(self):
        sp = self.p.system_prompt()  # no mode_config
        assert "圆桌辩论" not in sp, "default prompt should not have debate-specific rules"
