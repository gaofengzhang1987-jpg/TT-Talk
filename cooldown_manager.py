# -*- coding: utf-8 -*-
"""
cooldown_manager — 角色冷却 + 成长追踪
=========================================
冷却: 记录每场辩论的参会角色，自动排除连续 2 次出场的角色
成长: 将 Session-End Reflection 洞察写回角色卡 belief_certainty

数据文件: Vault/00_System_Specs/session_tracker.json
"""

import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional, Set


class CooldownTracker:
    """角色冷却追踪器"""

    def __init__(self, tracker_path: str):
        self.path = tracker_path
        self.data = self._load()
        self.niche_map = self._load_niche_map()

    def _load(self) -> dict:
        if os.path.exists(self.path):
            try:
                with open(self.path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                pass
        return {
            "sessions": [],           # [{topic, timestamp, personas: [id, ...]}, ...]
            "cooldown_counts": {},     # {persona_id: remaining_cooldown_sessions}
            "growth_log": {},          # {persona_id: [{insight, session_id, timestamp}, ...]}
        }

    def _load_niche_map(self) -> dict:
        """加载生态位元数据映射 {persona_id: {niche, niche_count}}"""
        niche_path = os.path.join(os.path.dirname(self.path), "niche_map.json")
        if os.path.exists(niche_path):
            try:
                with open(niche_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                pass
        return {}

    def _get_niche_count(self, persona_id: str) -> int:
        """返回角色所在生态位的人数。默认 2（保守假设为非单人位）"""
        info = self.niche_map.get(persona_id, {})
        return info.get("niche_count", 2)

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def record_session(self, topic: str, persona_ids: List[str], mode_id: str = "debate"):
        """记录一场新会话。mode_id 用于应用模式冷却系数。"""
        from mode_loader import MODE_COOLDOWN_FACTOR
        factor = MODE_COOLDOWN_FACTOR.get(mode_id, 1.0)
        base_cooldown = int(2 * factor)
        """记录一场新会话"""
        session = {
            "topic": topic,
            "timestamp": datetime.now().isoformat(),
            "personas": persona_ids,
        }
        self.data["sessions"].append(session)

        # 更新冷却计数
        for pid in persona_ids:
            self.data["cooldown_counts"][pid] = base_cooldown

        # 减少其他角色的冷却计数
        for pid in list(self.data["cooldown_counts"].keys()):
            if pid not in persona_ids:
                self.data["cooldown_counts"][pid] -= 1
                if self.data["cooldown_counts"][pid] <= 0:
                    del self.data["cooldown_counts"][pid]

        # 只保留最近 20 场
        if len(self.data["sessions"]) > 20:
            self.data["sessions"] = self.data["sessions"][-20:]

        self._save()

    def get_excluded_ids(self) -> Set[str]:
        """返回硬排除的角色 ID（单人位永不被硬排除，仅软冷却降权）"""
        excluded = set(self.data["cooldown_counts"].keys())
        # 移除单人位角色（这些角色只用软冷却）
        return {pid for pid in excluded if self._get_niche_count(pid) > 1}

    def get_usage_count(self, persona_id: str) -> int:
        """返回角色历史出场次数"""
        count = 0
        for s in self.data.get("sessions", []):
            if persona_id in s.get("personas", []):
                count += 1
        return count

    def get_soft_cooldown_multiplier(self, persona_id: str, niche_count: int = None) -> float:
        """软冷却降权系数。冷却期内评分×0.7（单人位×0.85），未冷却返回1.0"""
        remaining = self.data.get("cooldown_counts", {}).get(persona_id, 0)
        if remaining <= 0:
            return 1.0
        # 单人位保护: 冷却惩罚更轻
        nc = niche_count if niche_count is not None else self._get_niche_count(persona_id)
        if nc <= 1:
            return 0.85
        return 0.70

    def get_rotation_bonus(self, persona_id: str, threshold: int = 8) -> float:
        """长期未出场角色获得轮转bonus。≥threshold场未选→+0.30加权"""
        sessions = self.data.get("sessions", [])
        if len(sessions) < threshold:
            return 0.0
        last_n = sessions[-threshold:]
        for s in last_n:
            if persona_id in s.get("personas", []):
                return 0.0  # 最近threshold场内有出场
        return 0.30


    def record_growth(self, persona_id: str, persona_name: str,
                      cognitive_patterns: List[str], growth_edges: List[str]):
        """记录角色成长洞察"""
        if persona_id not in self.data["growth_log"]:
            self.data["growth_log"][persona_id] = []

        session_id = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        for pattern in cognitive_patterns:
            self.data["growth_log"][persona_id].append({
                "insight": pattern,
                "session_id": session_id,
                "timestamp": datetime.now().isoformat(),
                "type": "cognitive_pattern",
            })
        for edge in growth_edges:
            self.data["growth_log"][persona_id].append({
                "insight": edge,
                "session_id": session_id,
                "timestamp": datetime.now().isoformat(),
                "type": "growth_edge",
            })

        self._save()

    def get_growth_context(self, persona_id: str, max_items: int = 3) -> str:
        """获取角色最近的成长洞察（用于 System Prompt 注入）"""
        items = self.data.get("growth_log", {}).get(persona_id, [])
        if not items:
            return ""
        recent = sorted(items, key=lambda x: x["timestamp"], reverse=True)[:max_items]
        parts = ["\n## 你的认知成长记录\n"]
        for item in recent:
            label = "认知模式" if item["type"] == "cognitive_pattern" else "成长空间"
            parts.append(f"- [{label}] {item['insight']}")
        return '\n'.join(parts)

    def update_yaml_growth_log(self, persona_id: str, persona_name: str,
                              vault_root: str, session_topic: str,
                              insights_files: List[str], key_themes: List[str]):
        """
        更新角色卡 YAML 的 growth_log 索引（轻量指针）。

        不写入完整洞察内容——只写日期、议题和文件指针。
        完整洞察内容存储在 {Name}_Knowledge/ 目录下的 Markdown 文件中。
        """
        import frontmatter
        from datetime import datetime

        # 查找角色卡路径
        pool_dir = os.path.join(vault_root, "01_Persona_Pool")
        persona_file = None
        for root, dirs, files in os.walk(pool_dir):
            dirs[:] = [d for d in dirs if not d.endswith("_Knowledge") and d != ".knowledge_cache"]
            for f in files:
                if f == f"{persona_name}.md":
                    persona_file = os.path.join(root, f)
                    break
            if persona_file:
                break

        if not persona_file or not os.path.exists(persona_file):
            return False

        # 读取 YAML
        post = frontmatter.load(persona_file)
        meta = post.metadata

        # 更新 growth_log
        if "growth_log" not in meta:
            meta["growth_log"] = []

        entry = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "session": session_topic,
            "insights_files": insights_files,
            "key_themes": key_themes,
        }
        meta["growth_log"].append(entry)

        # 写回
        with open(persona_file, 'w', encoding='utf-8') as f:
            f.write(frontmatter.dumps(post))

        return True

    def get_cooldown_status(self, persona_ids: List[str]) -> str:
        """格式化冷却状态供显示"""
        parts = []
        for pid in persona_ids:
            count = self.data["cooldown_counts"].get(pid, 0)
            if count > 0:
                parts.append(f"{pid}(冷却 {count} 场)")
        return ", ".join(parts) if parts else "无"
