# -*- coding: utf-8 -*-
"""
select_speaker — SelectorGroupChat 自定义发言调度器
=====================================================
提供 QuotaTracker（发言配额）和 create_selector_func（选人逻辑）。

选人策略优先级:
  1. 反驳例外（上一发言人点名其他角色）
  2. 平衡感知（发言次数最少的优先）
  3. 对撞优先（vector 距离最大 tiebreak）
  4. 配额优先（剩余配额最多 tiebreak）
"""

import math
import random
from typing import Dict, List, Optional, Sequence

try:
    from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage
    MessageType = BaseAgentEvent | BaseChatMessage
except ImportError:
    MessageType = object


class QuotaTracker:
    """发言配额追踪器。"""

    def __init__(self, agent_names: List[str], quota_per_agent: int = 3):
        if not agent_names:
            raise ValueError("agent_names 不能为空")
        if quota_per_agent < 1:
            raise ValueError("quota_per_agent 必须 >= 1")
        self._quota_per_agent = quota_per_agent
        self._remaining: Dict[str, int] = {name: quota_per_agent for name in agent_names}
        self.total_spoken: Dict[str, int] = {name: 0 for name in agent_names}
        self._refresh_count = 0

    def can_speak(self, name: str) -> bool:
        return self._remaining.get(name, 0) > 0

    def consume(self, name: str):
        if name not in self._remaining:
            raise KeyError(f"未知角色: {name}")
        if self._remaining[name] <= 0:
            raise ValueError(f"{name} 配额已耗尽")
        self._remaining[name] -= 1
        self.total_spoken[name] += 1

    def all_exhausted(self) -> bool:
        return all(v <= 0 for v in self._remaining.values())

    def refresh_all(self):
        for name in self._remaining:
            self._remaining[name] = self._quota_per_agent
        self._refresh_count += 1

    def remaining(self, name: str) -> int:
        return self._remaining.get(name, 0)

    @property
    def refresh_count(self) -> int:
        return self._refresh_count


# ============================================================
# 工具函数
# ============================================================

def _get_last_speaker(messages: Sequence) -> Optional[str]:
    for msg in reversed(messages):
        if hasattr(msg, 'source') and msg.source:
            return msg.source
    return None


def _get_last_content(messages: Sequence) -> str:
    for msg in reversed(messages):
        if hasattr(msg, 'content'):
            c = msg.content
            if isinstance(c, str):
                return c
            if hasattr(c, 'public_text'):
                return c.public_text()
            if hasattr(c, 'spoken_response'):
                return c.spoken_response
    return ""


def _detect_rebuttal_target(
    last_content: str, agent_names: List[str],
    last_speaker: str, rebuttal_used_this_refresh: bool,
) -> Optional[str]:
    if rebuttal_used_this_refresh:
        return None
    if not last_content or not last_speaker:
        return None
    for name in agent_names:
        if name != last_speaker and name in last_content:
            return name
    return None


def _euclidean_distance(a: Dict[str, float], b: Dict[str, float]) -> float:
    keys = set(a.keys()) | set(b.keys())
    if not keys:
        return 0.0
    return math.sqrt(sum((a.get(k, 0.0) - b.get(k, 0.0)) ** 2 for k in keys))


def _pick_tension_max(
    candidates: List[str], last_speaker: str,
    vectors: Dict[str, Dict[str, float]],
) -> str:
    if not candidates:
        return ""
    if last_speaker not in vectors or len(candidates) == 1:
        return candidates[0]
    last_vec = vectors[last_speaker]
    best = candidates[0]
    best_dist = -1.0
    for c in candidates:
        if c not in vectors:
            continue
        d = _euclidean_distance(last_vec, vectors[c])
        if d > best_dist:
            best_dist = d
            best = c
    return best


def _pick_most_quota(candidates: List[str], tracker: QuotaTracker) -> str:
    return max(candidates, key=lambda n: tracker.remaining(n))


def _pick_with_balance(
    candidates: List[str], last_speaker: str,
    vectors: Dict[str, Dict[str, float]], tracker: QuotaTracker,
) -> str:
    """平衡感知选人: 1.最低发言数, 2.对撞tiebreak, 3.配额兜底"""
    if not candidates:
        return ""
    if len(candidates) == 1:
        return candidates[0]
    min_count = min(tracker.total_spoken.get(c, 0) for c in candidates)
    low = [c for c in candidates if tracker.total_spoken.get(c, 0) == min_count]
    if len(low) == 1:
        return low[0]
    if vectors and last_speaker in vectors:
        return _pick_tension_max(low, last_speaker, vectors)
    return _pick_most_quota(low, tracker)


# ============================================================
# create_selector_func
# ============================================================

def create_selector_func(
    agent_names: List[str],
    matrix_vectors_all: Optional[Dict[str, Dict[str, float]]] = None,
    quota_per_agent: int = 3,
    neutral_agent: Optional[str] = None,
    oceon_profiles: Optional[Dict[str, Dict[str, float]]] = None,
    interruption_threshold: float = 0.65,
    extreme_agents: Optional[List[str]] = None,
) -> callable:
    if oceon_profiles is None:
        oceon_profiles = {}
    if extreme_agents is None:
        extreme_agents = []
    if matrix_vectors_all is None:
        matrix_vectors_all = {}
        matrix_vectors_all = {}

    tracker = QuotaTracker(agent_names, quota_per_agent)
    last_speaker: Optional[str] = None
    rebuttal_used_this_refresh = False

    def selector_func(messages: Sequence[MessageType]) -> Optional[str]:
        nonlocal last_speaker, rebuttal_used_this_refresh

        current_last = _get_last_speaker(messages)
        if current_last:
            last_speaker = current_last

        if tracker.all_exhausted():
            tracker.refresh_all()
            rebuttal_used_this_refresh = False

        # 抢话机制：检测是否有角色 arousal × extraversion > 阈值
        if last_speaker and oceon_profiles:
            for name in agent_names:
                if name == last_speaker or not tracker.can_speak(name):
                    continue
                oceon = oceon_profiles.get(name, {})
                desire = 0.5 * oceon.get("extraversion", 0.5) + 0.5 * 0.5
                if desire > interruption_threshold:
                    tracker.consume(name)
                    last_speaker = name
                    return name

        # 反驳例外
        if last_speaker:
            last_content = _get_last_content(messages)
            rebuttal_target = _detect_rebuttal_target(
                last_content, agent_names, last_speaker, rebuttal_used_this_refresh
            )
            if rebuttal_target and tracker.can_speak(rebuttal_target):
                tracker.consume(rebuttal_target)
                rebuttal_used_this_refresh = True
                last_speaker = rebuttal_target
                return rebuttal_target

        # 过滤候选人
        candidates = [n for n in agent_names if n != last_speaker and tracker.can_speak(n)]

        if not candidates:
            tracker.refresh_all()
            rebuttal_used_this_refresh = False
            candidates = [n for n in agent_names if n != last_speaker and tracker.can_speak(n)]
            if not candidates:
                fallback = [n for n in agent_names if tracker.can_speak(n)]
                if fallback:
                    candidates = fallback

        if not candidates:
            return None

        # 首轮
        if last_speaker is None:
            if neutral_agent and neutral_agent in candidates:
                choice = neutral_agent
            else:
                choice = random.choice(candidates)
            tracker.consume(choice)
            last_speaker = choice
            return choice

        # 平衡感知选人
        choice = _pick_with_balance(candidates, last_speaker, matrix_vectors_all, tracker)
        if choice:
            tracker.consume(choice)
            last_speaker = choice
            return choice
        return None

    selector_func.tracker = tracker
    return selector_func
