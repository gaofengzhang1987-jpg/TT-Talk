#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mode_loader — 多模式圆桌配置加载器
===================================
从 Vault/05_Modes/*.yaml 加载会议模式配置。

用法:
  from mode_loader import load_mode, list_modes, MODE_COOLDOWN_FACTOR
  config = load_mode("brainstorm")
  modes = list_modes()
"""

import os
import yaml
from dataclasses import dataclass, field
from typing import Dict, List, Optional


VAULT_ROOT = os.path.join(os.path.dirname(__file__), "Vault")
MODES_DIR = os.path.join(VAULT_ROOT, "05_Modes")

# Q5 决策：共享冷却 × 模式系数
MODE_COOLDOWN_FACTOR = {
    "debate": 1.0,
    "crisis": 1.0,
    "brainstorm": 0.5,
    "visionary": 0.5,
    "interview": 0.3,
    "bookclub": 0.5,
}


@dataclass
class ModeConfig:
    """单个模式的完整配置"""
    mode_id: str
    mode_name: str
    description: str = ""

    # 选人策略
    selector_strategy: str = "default"
    tension_weight: float = 1.0
    diversity_weight: float = 0.0
    extreme_avoid: bool = False
    min_participants: int = 3
    max_participants: int = 3

    # 发言策略
    strategies: List[dict] = field(default_factory=list)

    # 结束条件
    end_type: str = "fixed_rounds"
    min_rounds: int = 2
    convergence_threshold: int = 3

    # 评估维度
    eval_dimensions: Dict[str, dict] = field(default_factory=dict)

    # 模式规则（注入 System Prompt）
    system_prompt_appendix: str = ""

    # 原始数据
    raw: dict = field(default_factory=dict)


def _parse_yaml(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_mode(mode_id: str) -> Optional[ModeConfig]:
    """
    加载指定模式的配置。

    参数:
      mode_id: 模式 ID，不区分大小写。如 "debate", "brainstorm", "visionary"

    返回:
      ModeConfig 或 None（模式不存在时）
    """
    mode_id_lower = mode_id.lower()
    fpath = os.path.join(MODES_DIR, f"{mode_id_lower}.yaml")
    if not os.path.exists(fpath):
        return None

    data = _parse_yaml(fpath)
    sel = data.get("selector", {})
    end = data.get("end_condition", {})
    ev = data.get("evaluation", {}).get("dimensions", {})

    return ModeConfig(
        mode_id=data.get("mode_id", mode_id_lower),
        mode_name=data.get("mode_name", mode_id_lower),
        description=data.get("description", ""),
        selector_strategy=sel.get("strategy", "default"),
        tension_weight=sel.get("tension_weight", 1.0),
        diversity_weight=sel.get("diversity_weight", 0.0),
        extreme_avoid=sel.get("extreme_avoid", False),
        min_participants=sel.get("min_participants", 3),
        max_participants=sel.get("max_participants", 3),
        strategies=data.get("strategies", []),
        end_type=end.get("type", "fixed_rounds"),
        min_rounds=end.get("min_rounds", 2),
        convergence_threshold=end.get("convergence_threshold", 3),
        eval_dimensions=ev,
        system_prompt_appendix=data.get("system_prompt_appendix", ""),
        raw=data,
    )


def list_modes() -> List[ModeConfig]:
    """列出所有可用的模式配置"""
    modes = []
    if os.path.isdir(MODES_DIR):
        for fname in sorted(os.listdir(MODES_DIR)):
            if fname.endswith(".yaml"):
                mode_id = fname.replace(".yaml", "")
                config = load_mode(mode_id)
                if config:
                    modes.append(config)
    return modes


def get_mode_strategies_text(config: ModeConfig) -> str:
    """将模式特定策略格式化为 System Prompt 文本"""
    if not config.strategies:
        return ""
    lines = ["## 本场会议的策略库\n"]
    for s in config.strategies:
        name = s.get("name", "")
        trigger = s.get("trigger", "")
        desc = s.get("description", "")
        lines.append(f"| {name} | {trigger} | {desc} |")
    return "\n".join(lines)


# ============================================================
# 自测
# ============================================================


if __name__ == "__main__":
    modes = list_modes()
    if not modes:
        print("⚠ 未找到任何模式配置。请创建 Vault/05_Modes/*.yaml")
    else:
        print(f"已加载 {len(modes)} 个模式:")
        for m in modes:
            sel = m.selector_strategy
            end = m.end_type
            print(f"  [{m.mode_id}] {m.mode_name}: {m.description[:50]}...")
            print(f"       选人: {sel} | 结束: {end} | 参与: {m.min_participants}-{m.max_participants} 人")
        print(f"\n冷却系数: {MODE_COOLDOWN_FACTOR}")
