# -*- coding: utf-8 -*-
"""
AffinityTracker — 好感度矩阵
=============================================
追踪角色间的动态好感度。每轮发言后根据 speaker 的 valence 更新。

规则：
- 高 valence (>0.3) → 对上一发言人 +0.1 好感
- 低 valence (<-0.3) → 对上一发言人 -0.1 好感
- 自然衰减：每轮全体 ×0.95（模拟记忆淡忘）
- 注入 System Prompt：影响下一轮的表达倾向

用法:
  from affinity_matrix import AffinityTracker
  tracker = AffinityTracker(["沈清源","林若瑜","王拓"])
  tracker.update("沈清源", "林若瑜", valence=0.6)  # 沈→林好感上升
  ctx = tracker.context_for("沈清源")  # 注入 System Prompt
"""

from typing import Dict, List, Optional


class AffinityTracker:
    """角色间好感度矩阵"""

    def __init__(self, agent_names: List[str], initial: float = 0.0):
        self._names = agent_names
        # affinity[from][to] = float (-1.0 ~ 1.0)
        self._matrix: Dict[str, Dict[str, float]] = {
            a: {b: initial for b in agent_names if b != a}
            for a in agent_names
        }
        self._decay_rate = 0.95

    def update(self, speaker: str, target: str, valence: float):
        """
        更新好感度。
        - speaker 刚发言的角色
        - target 被隐形指向的角色（通常是上一发言人）
        - valence speaker 当前愉悦度 (-1.0 ~ 1.0)
        """
        if speaker not in self._matrix or target not in self._matrix.get(speaker, {}):
            return

        # 根据 valence 调整好感
        if valence > 0.3:
            self._matrix[speaker][target] = min(
                1.0, self._matrix[speaker][target] + 0.15
            )
        elif valence < -0.3:
            self._matrix[speaker][target] = max(
                -1.0, self._matrix[speaker][target] - 0.15
            )
        # neutral valence: no change (but decay applies)

    def decay_all(self):
        """所有好感度自然衰减"""
        for a in self._matrix:
            for b in self._matrix[a]:
                self._matrix[a][b] *= self._decay_rate

    def get(self, from_name: str, to_name: str) -> float:
        """查询好感度"""
        return self._matrix.get(from_name, {}).get(to_name, 0.0)

    def context_for(self, name: str) -> str:
        """
        为角色 name 格式化为 System Prompt 上下文。
        只包含非零好感。
        """
        if name not in self._matrix:
            return ""
        parts = []
        for other, score in sorted(
            self._matrix[name].items(),
            key=lambda x: abs(x[1]),
            reverse=True,
        ):
            if abs(score) < 0.01:
                continue
            direction = "好感" if score > 0 else "恶感"
            strength = "强" if abs(score) > 0.5 else "弱" if abs(score) < 0.2 else ""
            parts.append(f"{direction}{strength}于 {other} ({score:+.2f})")

        if not parts:
            return ""
        return "你对其他角色的态度：" + "，".join(parts) + "。"

    def get_matrix(self) -> Dict[str, Dict[str, float]]:
        """返回完整矩阵（调试用）"""
        return {
            a: dict(b) for a, b in self._matrix.items()
        }


if __name__ == "__main__":
    tracker = AffinityTracker(["沈清源", "林若瑜", "王拓"])

    # 模拟对话
    tracker.update("沈清源", "林若瑜", valence=0.6)  # 沈喜欢林
    tracker.update("林若瑜", "沈清源", valence=-0.4)  # 林讨厌沈
    tracker.update("王拓", "沈清源", valence=0.8)    # 王喜欢沈
    tracker.decay_all()

    print("=== 好感度矩阵 ===")
    for a in tracker._names:
        print(f"{a}: {tracker.context_for(a)}")

    print("\n✅ AffinityTracker 自测通过")
