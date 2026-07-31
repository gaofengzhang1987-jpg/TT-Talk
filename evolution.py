"""个体自演化引擎 — 基于跨场 pattern 累积的角色认知演化

替代原有的 7-file scatter (save_knowledge_gained / save_bias_state /
save_interest_hints / YAML growth_log / session_tracker growth_log)，
统一为单一 per-persona evolution ledger: _Knowledge/_evolution.jsonl。

三阶段模型:
  Observation  →  每场反思追加为 observation 行
  Accumulation →  跨场同义 pattern 聚类 (≥3次 → confirmed_trait)
  Mutation     →  confirmed_trait 注入 system_prompt 为演化特征
"""

import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional


class EvolutionLedger:
    """单角色演化账本，管理 _evolution.jsonl 的读写与 pattern 累积"""

    def __init__(self, knowledge_dir: str, persona_name: str = ""):
        self.knowledge_dir = knowledge_dir
        self.persona_name = persona_name
        self.path = os.path.join(knowledge_dir, "_evolution.jsonl")
        self.observations: List[dict] = []
        self.confirmed_traits: List[dict] = []
        self._load()

    # ── 持久化 ──────────────────────────────────────────────

    def _load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if entry.get("type") == "observation":
                    self.observations.append(entry)
                elif entry.get("type") == "confirmed_trait":
                    self.confirmed_traits.append(entry)

    def _append(self, entry: dict):
        os.makedirs(self.knowledge_dir, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ── Observation ─────────────────────────────────────────

    def record_session(
        self, cognitive_patterns: List[str], growth_edges: List[str],
        session_id: str, topic: str, date: Optional[str] = None,
    ):
        """将一场反思的认知模式和成长空间追加到 ledger"""
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        for pattern in cognitive_patterns:
            entry = {
                "type": "observation",
                "category": "cognitive_pattern",
                "pattern": pattern,
                "session": session_id,
                "topic": topic,
                "date": date,
            }
            self.observations.append(entry)
            self._append(entry)
        for edge in growth_edges:
            entry = {
                "type": "observation",
                "category": "growth_edge",
                "pattern": edge,
                "session": session_id,
                "topic": topic,
                "date": date,
            }
            self.observations.append(entry)
            self._append(entry)

    # ── Accumulation: 跨场 pattern 聚类 ─────────────────────

    def cluster_patterns(self, min_occurrences: int = 3) -> List[dict]:
        """对所有 observation 做语义聚类，≥min_occurrences 的升级为 confirmed_trait。

        聚类策略 (MV1): 提取中文关键词 n-gram 交集判断相似度。
        两 pattern 共享 ≥30% 的 2-gram → 归入同一 cluster。
        """
        if len(self.observations) < min_occurrences:
            return []

        def _ngrams(text: str, n: int = 2) -> set:
            chars = re.findall(r"[\u4e00-\u9fff]+", text)
            joined = "".join(chars)
            return {joined[i:i+n] for i in range(len(joined) - n + 1)} if len(joined) >= n else set()

        # 构建观测列表（同义去重：同一 pattern 文字只计一次）
        unique_patterns: Dict[str, dict] = {}
        for obs in self.observations:
            key = obs["pattern"].strip()
            if key not in unique_patterns:
                unique_patterns[key] = {"pattern": key, "sessions": []}
            unique_patterns[key]["sessions"].append(obs.get("session", ""))

        patterns = list(unique_patterns.values())
        clusters = []  # [{pattern, occurrences, cluster_members[], sessions}]
        assigned = set()

        for i, pi in enumerate(patterns):
            if i in assigned:
                continue
            gi = _ngrams(pi["pattern"])
            cluster = {
                "seed": pi["pattern"],
                "members": [pi],
                "sessions": list(set(pi["sessions"])),
            }
            assigned.add(i)
            for j, pj in enumerate(patterns):
                if j in assigned:
                    continue
                gj = _ngrams(pj["pattern"])
                if not gi or not gj:
                    continue
                overlap = len(gi & gj) / max(len(gi | gj), 1)
                if overlap >= 0.30:
                    cluster["members"].append(pj)
                    cluster["sessions"].extend(pj["sessions"])
                    assigned.add(j)
            cluster["sessions"] = list(set(cluster["sessions"]))
            cluster["occurrences"] = len(cluster["sessions"])
            clusters.append(cluster)

        # 阈值过滤 + 写入 confirmed_trait
        new_traits = []
        for cl in clusters:
            if cl["occurrences"] >= min_occurrences:
                # 用最长 pattern 作为代表
                representative = max(cl["members"], key=lambda m: len(m["pattern"]))["pattern"]
                trait = {
                    "type": "confirmed_trait",
                    "category": "signature_pattern",
                    "pattern": representative,
                    "occurrences": cl["occurrences"],
                    "cluster_size": len(cl["members"]),
                    "sessions": cl["sessions"],
                    "date": datetime.now().strftime("%Y-%m-%d"),
                }
                # 去重: 已有相似的 confirmed_trait 则跳过
                exists = False
                for ct in self.confirmed_traits:
                    ct_ng = _ngrams(ct.get("pattern", ""))
                    tr_ng = _ngrams(trait["pattern"])
                    if ct_ng and tr_ng:
                        overlap = len(ct_ng & tr_ng) / max(len(ct_ng | tr_ng), 1)
                        if overlap >= 0.30:
                            exists = True
                            break
                if not exists:
                    self.confirmed_traits.append(trait)
                    self._append(trait)
                    new_traits.append(trait)

        return new_traits

    # ── Mutation: system_prompt 文本生成 ────────────────────

    def evolution_context(self, max_recent: int = 3, max_traits: int = 3) -> str:
        """生成注入 system_prompt 的演化段落。

        优先级: confirmed_trait > 最近 observation。
        已确认的特征被视为"持久认知模式"，观察是"近期反馈"。
        """
        parts = []

        if self.confirmed_traits:
            parts.append("## 演化中的认知特征（跨场确认模式）\n")
            for t in self.confirmed_traits[-max_traits:]:
                occ = t.get("occurrences", "?")
                pattern = t.get("pattern", "")
                parts.append(f"- [签名特征] {pattern}（{occ}场出现）")
                parts.append("  你已在多场辩论中被观察到这一模式。它不是偶然行为，而是你的认知签名。")
                parts.append("  在讨论中，你无需刻意回避它——但要意识到它的存在。")
                parts.append("")

        recent = [o for o in self.observations if o.get("type") == "observation"][-max_recent:]
        if recent:
            if parts:
                parts.append("## 最近的场次观察\n")
            else:
                parts.append("## 最近的场次观察\n")
            for o in recent:
                topic = o.get("topic", "")
                pattern = o.get("pattern", "")
                date = o.get("date", "")
                cat = o.get("category", "")
                tag = "成长空间" if cat == "growth_edge" else "认知模式"
                parts.append(f"- [{date}] {topic}: [{tag}] {pattern}")

        return "\n".join(parts)

    def is_populated(self) -> bool:
        """是否有任何数据（观测或确认特征）"""
        return len(self.observations) > 0 or len(self.confirmed_traits) > 0



def cluster_patterns_batch(vault_root: str, min_occurrences: int = 3, min_observations: int = 10) -> dict:
    """扫描全池所有角色的 _evolution.jsonl，触发聚类。

    返回: {persona_name: new_traits_count}
    """
    import os as _os
    results = {}
    pool_dir = _os.path.join(vault_root, "01_Persona_Pool")
    if not _os.path.isdir(pool_dir):
        return results

    for root, dirs, files in _os.walk(pool_dir):
        for d in dirs:
            if d.endswith("_Knowledge"):
                kdir = _os.path.join(root, d)
                ledger_path = _os.path.join(kdir, "_evolution.jsonl")
                if not _os.path.isfile(ledger_path):
                    continue
                ledger = EvolutionLedger(kdir, d.replace("_Knowledge", ""))
                if len(ledger.observations) < min_observations:
                    continue
                new_traits = ledger.cluster_patterns(min_occurrences=min_occurrences)
                if new_traits:
                    results[ledger.persona_name] = len(new_traits)
                    print(f"  {ledger.persona_name}: {len(ledger.observations)} observations → {len(new_traits)} new traits")
    return results


def save_to_evolution(
    persona_name: str,
    knowledge_dir: str,
    cognitive_patterns: List[str],
    growth_edges: List[str],
    session_id: str,
    topic: str,
    date: Optional[str] = None,
) -> EvolutionLedger:
    """便捷函数：将一场反思写入 evolution ledger 并返回 ledger 实例"""
    ledger = EvolutionLedger(knowledge_dir, persona_name)
    ledger.record_session(cognitive_patterns, growth_edges, session_id, topic, date)
    return ledger


def get_evolution_context_for_persona(
    persona_name: str,
    knowledge_dir: str,
    max_recent: int = 3,
    max_traits: int = 3,
) -> str:
    """便捷函数：获取角色的演化 system_prompt 文本"""
    if not knowledge_dir or not os.path.isdir(knowledge_dir):
        return ""
    ledger = EvolutionLedger(knowledge_dir, persona_name)
    if not ledger.is_populated():
        return ""
    return ledger.evolution_context(max_recent=max_recent, max_traits=max_traits)

# ── 盲演进化 (Blind Evolution) ─────────────────────────────

from pydantic import BaseModel as _BaseModel, Field as _Field

class _BlindEvolutionOutput(_BaseModel):
    """盲演进化 LLM 响应模型"""
    narrative: str = _Field(description="80-120字的中文盲演 narrative")


def _find_persona_md(vault_root: str, persona_id: str):
    """在角色池中查找 persona .md 文件路径"""
    import os as _os
    pool_dir = _os.path.join(vault_root, "01_Persona_Pool")
    if not _os.path.isdir(pool_dir):
        return None
    for root, dirs, files in _os.walk(pool_dir):
        dirs[:] = [d for d in dirs if not d.endswith("_Knowledge") and d != ".knowledge_cache"]
        for fname in files:
            if not fname.endswith(".md"):
                continue
            fpath = _os.path.join(root, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    raw = f.read()
                if raw.startswith('---'):
                    # Quick grep for persona_id in frontmatter
                    _, fm, _ = raw.split('---', 2)
                    if f"id: {persona_id}" in fm:
                        return fpath
            except Exception:
                pass
    return None


def blind_evolve_persona(
    vault_root: str,
    persona_id: str,
    persona_name: str,
    pool_trends: str,
) -> str:
    """对单个沉睡角色执行盲演进化。

    用 LLM 生成一段 narrative 追加到该角色的 YAML blindspot_narrative 字段，
    标注 [pool-evolution YYYY-MM-DD] 前缀。只修改 persona.md，不触发 API 调用以外的副作用。

    Returns:
        追加的 narrative 文本（不含前缀标签）。失败返回空字符串。
    """
    import instructor as _inst
    from openai import OpenAI as _OpenAI
    from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
    import yaml as _yaml
    import frontmatter as _frontmatter

    md_path = _find_persona_md(vault_root, persona_id)
    if not md_path:
        return ""

    try:
        post = _frontmatter.load(md_path)
    except Exception:
        return ""

    current_blindspot = post.metadata.get("blindspot_narrative", "") or ""
    expertise = post.metadata.get("domain_expertise", []) or []
    blindspots = post.metadata.get("domain_blindspots", []) or []
    occupation = post.metadata.get("occupation", persona_name)

    # Build prompt
    expertise_str = ", ".join(expertise) if expertise else "未指定"
    blindspots_str = ", ".join(blindspots) if blindspots else "未指定"

    prompt = f"""你是一位角色演化设计师。以下角色长期未参与圆桌讨论，请根据环境趋势生成"盲演进化"narrative。

## 角色
- 名称: {persona_name}
- 职业: {occupation}
- 专长: {expertise_str}
- 盲区: {blindspots_str}
- 当前盲区描述: {current_blindspot[:200] or "（无）"}

## 近期环境趋势
{pool_trends}

## 要求
生成 80-120 字中文 narrative。该角色被动感知到这些趋势后，认知盲区发生微妙偏移。
用该角色的职业语言表达（如厨师用食材比喻，程序员用代码比喻）。
语气: 困惑、不安、或隐约好奇——不是"已经懂了"，是"开始注意到但还不理解"。
仅输出 narrative 文本。"""

    narrative = ""
    try:
        client = _inst.from_openai(
            _OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL),
            mode=_inst.Mode.JSON,
        )
        result = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            response_model=_BlindEvolutionOutput,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=200,
            temperature=0.7,
        )
        narrative = result.narrative.strip()
    except Exception:
        pass

    if not narrative:
        narrative = (
            f"近期圆桌讨论高频涉及 {pool_trends[:60]}。"
            f"作为{occupation}，你开始隐约意识到这些趋势与你所在的领域产生交叉。"
            f"你对此尚无系统理解，但已感到某种不安。"
        )

    # Append to frontmatter and write back
    date_tag = datetime.now().strftime("%Y-%m-%d")
    evolved = f"{current_blindspot}\n\n[pool-evolution {date_tag}] {narrative}" if current_blindspot else f"[pool-evolution {date_tag}] {narrative}"
    evolved = evolved.strip()

    # Write back: manually find/replace blindspot_narrative in YAML
    with open(md_path, 'r', encoding='utf-8') as _rf:
        raw = _rf.read()
    _, fm, body = raw.split('---', 2)
    lines = fm.split('\n')
    new_lines = []
    found = False
    for line in lines:
        if line.strip().startswith('blindspot_narrative:'):
            indent = len(line) - len(line.lstrip())
            new_lines.append(f'{" " * indent}blindspot_narrative: "{evolved}"')
            found = True
        else:
            new_lines.append(line)
    if not found:
        # Add before the body content ends
        new_lines.append(f'blindspot_narrative: "{evolved}"')
    new_fm = '\n'.join(new_lines)
    new_raw = f'---{new_fm}---{body}'
    with open(md_path, 'w', encoding='utf-8') as _wf:
        _wf.write(new_raw)

    return narrative


def blind_evolve_batch(
    vault_root: str,
    dormant_threshold: int = 8,
) -> dict:
    """批量盲演：对 ≥dormant_threshold 场未出场的角色逐个执行盲演进化。

    Returns:
        {persona_name: narrative_text} 字典
    """
    import os as _os, json as _json
    from persona_loader import load_all_personas

    # 1. 获取所有角色
    try:
        all_personas = load_all_personas(vault_root)
    except Exception:
        return {}

    # 2. 读取 session_tracker 获取出场统计
    tracker_path = _os.path.join(vault_root, "00_System_Specs", "session_tracker.json")
    usage = {}
    session_topics = []
    if _os.path.exists(tracker_path):
        try:
            with open(tracker_path, 'r', encoding='utf-8') as f:
                tracker = _json.load(f)
            for s in tracker.get("sessions", []):
                session_topics.append(s.get("topic", ""))
                for pid in s.get("personas", []):
                    usage[pid] = usage.get(pid, 0) + 1
        except Exception:
            pass

    # 3. 提取近期趋势摘要
    recent_topics = session_topics[-10:] if len(session_topics) >= 10 else session_topics
    pool_trends = "、".join(recent_topics[-5:]) if recent_topics else "（无近期议题数据）"
    if len(pool_trends) > 200:
        pool_trends = pool_trends[:200] + "..."

    # 4. 扫描沉睡角色
    total_sessions = len(session_topics)
    if total_sessions < dormant_threshold:
        return {}

    results = {}
    for p in all_personas:
        usage_count = usage.get(p.id, 0)
        if usage_count > 0:
            continue
        narrative = blind_evolve_persona(
            vault_root, p.id, p.name, pool_trends,
        )
        if narrative:
            results[p.name] = narrative
            print(f"  {p.name} ({p.id}): blind evolved")

    return results
