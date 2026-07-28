# -*- coding: utf-8 -*-
"""
MemoryStore — mem0 API 兼容的轻量记忆层
=========================================
V1 方案：JSON 文件存储 + 关键词匹配检索。
V2 升级路径：替换为 mem0 Memory() 实例，API 完全兼容。

API 兼容 mem0.Memory：
  - add(messages, user_id, metadata) → dict
  - search(query, user_id, top_k, threshold) → list[dict]
  - get_all(user_id) → list[dict]

存储结构:
  Vault/memory/{persona_id}.json → [MemoryEntry, ...]
"""

import json
import os
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional


# ============================================================
# 数据模型
# ============================================================


@dataclass
class MemoryEntry:
    """单条记忆"""
    id: str                     # 唯一 ID
    memory: str                 # 记忆文本
    user_id: str                # persona_id
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""        # ISO 时间戳
    updated_at: str = ""        # ISO 时间戳

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def create(cls, memory: str, user_id: str, metadata: Optional[Dict] = None) -> "MemoryEntry":
        now = datetime.now().isoformat()
        return cls(
            id=f"{user_id}_{int(time.time() * 1000)}",
            memory=memory,
            user_id=user_id,
            metadata=metadata or {},
            created_at=now,
            updated_at=now,
        )


# ============================================================
# MemoryStore
# ============================================================


class MemoryStore:
    """mem0 API 兼容的轻量记忆存储"""

    def __init__(self, storage_dir: str = ""):
        if not storage_dir:
            storage_dir = os.path.join(os.path.dirname(__file__), "Vault", "memory")
        self._dir = storage_dir
        os.makedirs(self._dir, exist_ok=True)

    def _file_path(self, user_id: str) -> str:
        safe_name = re.sub(r'[^\w\-]', '_', user_id)
        return os.path.join(self._dir, f"{safe_name}.json")

    def _load(self, user_id: str) -> List[MemoryEntry]:
        fpath = self._file_path(user_id)
        if not os.path.exists(fpath):
            return []
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            return [MemoryEntry(**item) for item in data]
        except (json.JSONDecodeError, TypeError):
            return []

    def _save(self, user_id: str, entries: List[MemoryEntry]):
        fpath = self._file_path(user_id)
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump([e.to_dict() for e in entries], f, ensure_ascii=False, indent=2)

    # ---- mem0 兼容 API ----

    def add(
        self,
        messages: Any,
        *,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        run_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[Any] = None,
        **kwargs,
    ) -> List[dict]:
        """
        添加记忆。兼容 mem0 Memory.add() 签名。
        messages 可以是 str 或 list[dict]。
        """
        if isinstance(messages, list):
            # 将 chat messages 拼接为记忆文本
            texts = []
            for m in messages:
                role = m.get("role", "user")
                content = m.get("content", "")
                texts.append(f"[{role}] {content}")
            memory_text = "\n".join(texts)
        else:
            memory_text = str(messages)

        if not user_id:
            user_id = "default"

        entry = MemoryEntry.create(
            memory=memory_text,
            user_id=user_id,
            metadata={
                **(metadata or {}),
                "agent_id": agent_id,
                "run_id": run_id,
            },
        )

        entries = self._load(user_id)
        entries.append(entry)
        self._save(user_id, entries)
        return [entry.to_dict()]

    def search(
        self,
        query: str,
        *,
        user_id: Optional[str] = None,
        top_k: int = 5,
        threshold: float = 0.0,
        filters: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> List[dict]:
        """
        搜索记忆。兼容 mem0 Memory.search() 签名。
        使用关键词匹配（Jaccard 相似度 + 关键词命中）。
        V2 升级：替换为 mem0 的语义向量检索。
        """
        entries = self._load(user_id or "default")

        if not entries or not query:
            return []

        # 分词
        def tokenize(text: str) -> set:
            # 中文按字分词 + 英文按空格
            tokens = set()
            for ch in text:
                if '\u4e00' <= ch <= '\u9fff' or ch.isalnum():
                    tokens.add(ch.lower())
            for word in text.lower().split():
                tokens.add(word)
            return tokens

        query_tokens = tokenize(query)

        scored = []
        for entry in entries:
            entry_tokens = tokenize(entry.memory)
            if not entry_tokens:
                continue

            # Jaccard 相似度
            intersection = query_tokens & entry_tokens
            union = query_tokens | entry_tokens
            jaccard = len(intersection) / max(len(union), 1)

            # 关键词命中加权
            keyword_bonus = 0.0
            query_keywords = query.lower().split()
            memory_lower = entry.memory.lower()
            for kw in query_keywords:
                if kw in memory_lower:
                    keyword_bonus += 0.15

            score = min(jaccard + keyword_bonus, 1.0)

            if score >= threshold:
                entry_dict = entry.to_dict()
                entry_dict["score"] = round(score, 3)
                scored.append((score, entry_dict))

        # 按分数降序排列
        scored.sort(key=lambda x: x[0], reverse=True)

        # 过滤（支持 metadata 过滤）
        results = []
        for score, entry_dict in scored:
            if filters:
                match = True
                for k, v in filters.items():
                    if k not in str(entry_dict.get("metadata", {})):
                        match = False
                        break
                if not match:
                    continue
            results.append(entry_dict)
            if len(results) >= top_k:
                break

        return results

    def get_all(
        self,
        *,
        user_id: Optional[str] = None,
        **kwargs,
    ) -> List[dict]:
        """获取用户所有记忆"""
        entries = self._load(user_id or "default")
        return [e.to_dict() for e in entries]

    def clear(self, user_id: Optional[str] = None):
        """清除某用户的所有记忆"""
        if user_id:
            fpath = self._file_path(user_id)
            if os.path.exists(fpath):
                os.remove(fpath)
        else:
            for fname in os.listdir(self._dir):
                if fname.endswith(".json"):
                    os.remove(os.path.join(self._dir, fname))


# ============================================================
# 便捷函数：发言格式化 + 上下文注入
# ============================================================


def format_turn_memory(
    speaker_name: str,
    persona_id: str,
    spoken_response: str,
    action_tag: str,
    emotion: dict,
    session_id: str,
    round_num: int,
    mode_id: str = "",
) -> str:
    """格式化单轮发言为记忆文本"""
    return (
        f"[{speaker_name}] {action_tag}：{spoken_response}\n"
        f"  情绪: {emotion.get('label', 'unknown')} "
        f"(V:{emotion.get('valence', 0):+.1f} "
        f"A:{emotion.get('arousal', 0):.1f} "
        f"D:{emotion.get('dominance', 0):.1f})"
    )


def build_memory_context(
    store: MemoryStore,
    persona_id: str,
    other_persona_ids: List[str],
    top_k: int = 3,
) -> str:
    """
    为角色组装历史记忆上下文。
    在 System Prompt 注入前调用。
    """
    context_parts = []

    for other_id in other_persona_ids:
        query = f"与 {other_id} 的交锋"
        past = store.search(
            query=query,
            user_id=persona_id,
            top_k=top_k,
            threshold=0.05,  # 低阈值以捕获多条目
        )
        if past:
            memories_text = "\n".join(
                f"  - {m['memory'][:200]}"
                for m in past
            )
            # Add mode labels to context
            mode_texts = []
            for m in past:
                mem_text = m['memory'][:200]
                mem_mode = m.get('metadata', {}).get('mode', '')
                mode_tag = f" [{mem_mode}]" if mem_mode else ""
                mode_texts.append(f"  -{mode_tag} {mem_text}")
            context_parts.append(
                f"\n[历史记忆] 你曾与 {other_id} 有以下交锋（模式标签帮助你判断哪些是情境性的、哪些是人格性的）：\n" + "\n".join(mode_texts)
            )

    return "\n".join(context_parts) if context_parts else ""


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        store = MemoryStore(tmpdir)

        # add
        r = store.add(
            messages="沈清源对林若瑜的教育公平观点提出质疑，认为问题本质是资源分配效率。",
            user_id="P-012",
            metadata={"session_id": "s1", "round": 1},
        )
        print("add:", len(r), "entries")

        r = store.add(
            messages="林若瑜反驳沈清源，指出撤点并校的历史教训，强调数据支持不应替代人文关怀。",
            user_id="P-027",
            metadata={"session_id": "s1", "round": 1},
        )
        print("add:", len(r), "entries")

        # search
        results = store.search("教育公平 撤点并校", user_id="P-027", top_k=3)
        print(f"\nsearch '教育公平 撤点并校' → {len(results)} results:")
        for r in results:
            print(f"  score={r['score']:.3f}: {r['memory'][:100]}...")

        # get_all
        all_mem = store.get_all(user_id="P-012")
        print(f"\nget_all P-012: {len(all_mem)} entries")

        # build context
        ctx = build_memory_context(store, "P-012", ["P-027"])
        print(f"\nmemory_context:\n{ctx[:300]}")

        print("\n✅ MemoryStore 自测通过")
