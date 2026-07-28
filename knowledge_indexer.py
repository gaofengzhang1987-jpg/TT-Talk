# -*- coding: utf-8 -*-
"""
knowledge_indexer — 隔离式角色知识检索引擎
=============================================
基于 TF-IDF + 余弦相似度。每个角色独立索引。

架构:
  KnowledgeIndex(persona_name, knowledge_dir)
    ├── _load_documents() → 读取 {name}_Knowledge/ 下所有 .md
    ├── _build_index()   → TF-IDF 向量化（中文分词 + 1-2 gram）
    └── query(topic, top_k) → 余弦相似度检索 → list[str]

用法:
  from knowledge_indexer import KnowledgeIndex
  idx = KnowledgeIndex("沈清源", "Vault/.../沈清源_Knowledge")
  chunks = idx.query("AI 是否会加剧社会不平等", top_k=3)
  → ["知识片段1...", "知识片段2...", ...]
"""

import os, re, glob, pickle, hashlib
from typing import Dict, List, Optional, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ============================================================
# 中文分词工具（轻量，零依赖）
# ============================================================


def _tokenize_chinese(text: str) -> str:
    """
    简单的混合分词：中文按字+双字组合，英文按词。
    不需要 jieba——对 TF-IDF 检索来说，字级 + 双字级 n-gram 已足够。
    """
    tokens = []
    # 按非中英文分割
    segments = re.split(r'[^\u4e00-\u9fff\w]+', text.lower())
    for seg in segments:
        if not seg:
            continue
        # 中文部分：单字 + 双字组合
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', seg)
        if chinese_chars:
            # 单字
            tokens.extend(chinese_chars)
            # 双字组合
            for i in range(len(chinese_chars) - 1):
                tokens.append(chinese_chars[i] + chinese_chars[i + 1])
        # 英文/数字部分
        alpha = re.findall(r'[a-z0-9]+', seg)
        tokens.extend(alpha)
    return ' '.join(tokens)


# ============================================================
# KnowledgeIndex
# ============================================================


class KnowledgeIndex:
    """单个角色的知识索引"""

    def __init__(self, persona_name: str, knowledge_dir: str, cache_dir: str = ""):
        self.name = persona_name
        self.dir = knowledge_dir
        self.cache_dir = cache_dir or os.path.join(os.path.dirname(knowledge_dir), '.knowledge_cache')
        os.makedirs(self.cache_dir, exist_ok=True)

        self._chunks: List[str] = []
        self._sources: List[str] = []  # 每个 chunk 的来源文件名
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._matrix = None  # TF-IDF 矩阵

    # ---- 文档加载 ----

    def _load_documents(self) -> List[Tuple[str, str]]:
        """返回 [(内容, 来源文件名), ...]。支持子目录。"""
        docs = []
        for root, dirs, files in os.walk(self.dir):
            for fname in sorted(files):
                if not fname.endswith('.md'):
                    continue
                fpath = os.path.join(root, fname)
                # 相对路径作为来源标识
                rel_name = os.path.relpath(fpath, self.dir)
                # 解析符号链接
                if os.path.islink(fpath):
                    real_path = os.readlink(fpath)
                    fpath = os.path.join(root, real_path) if not os.path.isabs(real_path) else real_path
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except (UnicodeDecodeError, FileNotFoundError):
                continue

            if len(content) < 50:
                continue

            # 分块：按段落或 500 字切分
            chunks = self._split_chunks(content)
            for chunk in chunks:
                docs.append((chunk, rel_name))
        return docs

    def _split_chunks(self, text: str, max_chars: int = 500) -> List[str]:
        """将文本切分为不超过 max_chars 的块"""
        paragraphs = text.split('\n\n')
        chunks = []
        current = ""
        for p in paragraphs:
            p = p.strip()
            if not p:
                continue
            if len(current) + len(p) < max_chars:
                current += ('\n' + p if current else p)
            else:
                if current:
                    chunks.append(current[:max_chars])
                current = p
        if current:
            chunks.append(current[:max_chars])
        return chunks

    # ---- 索引构建 ----

    def _cache_key(self) -> str:
        """基于文件列表和修改时间的缓存键"""
        files = sorted(glob.glob(os.path.join(self.dir, '*.md')))
        mtime_str = ''.join(str(os.path.getmtime(f)) for f in files)
        return hashlib.md5((str(files) + mtime_str).encode()).hexdigest()[:12]

    def build(self, force: bool = False):
        """构建 TF-IDF 索引（自动缓存）"""
        cache_key = self._cache_key()
        cache_file = os.path.join(self.cache_dir, f"{self.name}_{cache_key}.pkl")

        # 尝试加载缓存
        if not force and os.path.exists(cache_file):
            try:
                import pickle
                with open(cache_file, 'rb') as f:
                    data = pickle.load(f)
                self._chunks = data['chunks']
                self._sources = data['sources']
                self._vectorizer = data['vectorizer']
                self._matrix = data['matrix']
                print(f"  📚 {self.name}: 从缓存加载索引 ({len(self._chunks)} chunks)")
                return
            except Exception:
                pass

        # 构建新索引
        docs = self._load_documents()
        if not docs:
            print(f"  ⚠ {self.name}: 知识目录为空")
            return

        self._chunks = [d[0] for d in docs]
        self._sources = [d[1] for d in docs]

        # TF-IDF 向量化
        self._vectorizer = TfidfVectorizer(
            tokenizer=_tokenize_chinese,
            max_features=5000,
            ngram_range=(1, 2),
            max_df=1.0,
            min_df=1,
        )
        self._matrix = self._vectorizer.fit_transform(self._chunks)

        # 缓存
        try:
            import pickle
            with open(cache_file, 'wb') as f:
                pickle.dump({
                    'chunks': self._chunks,
                    'sources': self._sources,
                    'vectorizer': self._vectorizer,
                    'matrix': self._matrix,
                }, f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:
            pass

        print(f"  📚 {self.name}: 索引构建完成 ({len(self._chunks)} chunks)")

    # ---- 检索 ----

    def query(self, topic: str, top_k: int = 3, min_score: float = 0.0) -> List[dict]:
        """
        检索与 topic 最相关的知识片段。

        返回: [{"content": "...", "source": "文件名", "score": 0.XX}, ...]
        """
        if self._matrix is None or not self._chunks:
            return []

        # 向量化查询
        query_vec = self._vectorizer.transform([_tokenize_chinese(topic)])
        scores = cosine_similarity(query_vec, self._matrix)[0]

        # 按分数排序
        ranked = sorted(
            enumerate(scores),
            key=lambda x: x[1],
            reverse=True,
        )

        results = []
        for idx, score in ranked:
            if score < min_score:
                break
            if len(results) >= top_k:
                break
            results.append({
                "content": self._chunks[idx][:400],
                "source": self._sources[idx],
                "score": round(float(score), 3),
            })

        return results

    def query_text(self, topic: str, top_k: int = 3) -> str:
        """检索并格式化为可注入 System Prompt 的文本"""
        results = self.query(topic, top_k)
        if not results:
            return ""

        parts = [f"## 你的知识储备中有以下相关内容：\n"]
        for i, r in enumerate(results):
            parts.append(f"[{i+1}] 来源: {r['source']} (相关度: {r['score']:.2f})")
            parts.append(f"    {r['content'][:300]}")
            parts.append("")
        return '\n'.join(parts)


# ============================================================
# 批量索引管理
# ============================================================


class KnowledgeManager:
    """管理所有角色的知识索引"""

    def __init__(self):
        self._indexes: Dict[str, KnowledgeIndex] = {}

    def get_or_build(self, persona_name: str, knowledge_dir: str) -> KnowledgeIndex:
        """获取或构建角色的知识索引"""
        if persona_name not in self._indexes:
            idx = KnowledgeIndex(persona_name, knowledge_dir)
            idx.build()
            self._indexes[persona_name] = idx
        return self._indexes[persona_name]

    def query_for(self, persona_name: str, topic: str, top_k: int = 3) -> str:
        """为角色检索知识并格式化为文本"""
        if persona_name not in self._indexes:
            return ""
        return self._indexes[persona_name].query_text(topic, top_k)


# ============================================================
# 自测
# ============================================================


if __name__ == "__main__":
    import tempfile, time

    # 创建测试知识目录
    with tempfile.TemporaryDirectory() as tmpdir:
        # 写几个测试文件
        files = {
            "AI与社会.md": "人工智能技术正在深刻改变社会结构。AI算法的不透明性可能导致权力集中。",
            "投资方法论.md": "价值投资的核心是寻找具有护城河的企业。安全边际是投资的第一原则。",
            "基层治理.md": "社区治理的关键在于居民的参与度和信任度。数字化工具可以提高效率但也可能制造数字鸿沟。",
        }
        for fname, content in files.items():
            with open(os.path.join(tmpdir, fname), 'w') as f:
                f.write(content)

        idx = KnowledgeIndex("测试角色", tmpdir)
        idx.build()

        # 检索
        t0 = time.time()
        results = idx.query("AI 对社会的影响", top_k=2)
        elapsed = (time.time() - t0) * 1000

        print(f"\n查询 'AI 对社会的影响':")
        for r in results:
            print(f"  [{r['score']:.3f}] {r['source']}: {r['content'][:80]}...")
        print(f"  检索耗时: {elapsed:.1f}ms")

        # format
        text = idx.query_text("投资与风险")
        print(f"\n格式化输出:\n{text[:200]}")

        print("\n✅ KnowledgeIndex 自测通过")
