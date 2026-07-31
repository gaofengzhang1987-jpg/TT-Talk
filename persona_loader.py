# -*- coding: utf-8 -*-
"""从 Obsidian Vault YAML 角色卡加载角色"""

import os
import pathlib
import frontmatter
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Persona:
    """从 YAML Frontmatter 解析出的角色"""
    id: str
    name: str
    avatar_title: str
    occupation: str

    # OCEAN
    ocean: Dict[str, float] = field(default_factory=dict)

    # Matrix vectors
    matrix_vectors: Dict[str, float] = field(default_factory=dict)

    # Style
    tone_narrative: str = ""
    focus_anchor: str = ""
    blindspot_narrative: str = ""
    debate_style: str = ""

    # Domain
    domain_expertise: List[str] = field(default_factory=list)
    domain_blindspots: List[str] = field(default_factory=list)

    # Growth tracking (lightweight YAML pointers)
    growth_log: List[dict] = field(default_factory=list)

    # Raw frontmatter for debugging
    raw: dict = field(default_factory=dict)


    def _interest_domain_text(self) -> str:
        interest = self.raw.get("knowledge_sources", {}).get("interest_domain", "")
        primary = self.raw.get("knowledge_sources", {}).get("primary_domain", "")
        if not interest:
            return "（未指定）"
        interest_map = {
            "SciFi_PopCulture": "科幻与流行文化——喜欢引用科幻作品中的概念来类比现实世界",
            "Science_Fiction": "科幻——对科技与人类未来的想象性探索有天然亲近感",
            "Classical_Literature": "经典文学——习惯用文学叙事和人性洞察来理解世界",
            "Decentralization": "去中心化——对开源社区、Web3、DAO等分布式治理有持续关注",
            "Manufacturing_Tech": "制造业技术——对工厂自动化、产线优化、机器人应用有浓厚兴趣",
            "History_Comparative": "比较历史——习惯在不同文明和历史周期中寻找规律",
            "History_Economic": "经济史——对经济周期、制度演变、金融危机有深入研究兴趣",
            "Future_Studies": "未来研究——关注技术趋势预测、指数增长和范式转移",
            "International_Law": "国际法——对跨境治理、条约体系和合规框架有专业兴趣",
            "Pattern_Recognition": "模式识别——对系统规律、数据分类和信号检测有天然敏感",
            "Accessibility_Tech": "无障碍技术——对残障辅助、通用设计和包容性技术持续关注",
            "Community_Development": "社区发展——对基层参与、邻里自治和社区营造有浓厚兴趣",
            "Collapse_Studies": "崩溃研究——对系统崩塌、风险传播和文明终结有持续探究",
        }
        desc = interest_map.get(interest, interest)
        return f"兴趣域: {interest}\n领域: {primary}\n{desc}\n\n在讨论中，当你发现话题与你的兴趣域相关时，可以自然地引用你的兴趣知识（1-2句话类比或联想即可）。与其他角色共享兴趣时，可以表现出意外的共鸣。"


    def growth_context(self, max_items: int = 3) -> str:
        """从 YAML growth_log 索引中提取最近的成长记录"""
        if not self.growth_log:
            return ""
        recent = sorted(self.growth_log, key=lambda x: x.get("date", ""), reverse=True)[:max_items]
        if not recent:
            return ""
        lines = ["\n## 你的认知成长记录（来自往期辩论的反思）\n"]
        for item in recent:
            date = item.get("date", "未知日期")
            session = item.get("session", "")
            themes = item.get("key_themes", [])
            theme_str = "、".join(themes) if themes else "无主题标注"
            lines.append(f"- [{date}] {session}: {theme_str}")
        return "\n".join(lines)

    def evolution_context(self, max_recent: int = 3, max_traits: int = 3) -> str:
        """从 _evolution.jsonl ledger 读取演化上下文（替代散落的多文件方案）。

        返回空字符串如果 knowledge_dir 不可用或 ledger 为空。
        """
        import os as _os
        from evolution import get_evolution_context_for_persona
        # 尝试定位 knowledge_dir
        kdir = getattr(self, "_knowledge_dir", None)
        if not kdir:
            return ""
        if not _os.path.isdir(kdir):
            return ""
        return get_evolution_context_for_persona(
            self.name, kdir, max_recent=max_recent, max_traits=max_traits
        )
    def _mode_strategies_text(self, mode_config=None) -> str:
        """从模式配置生成策略库文本"""
        if mode_config is None or not mode_config.strategies:
            return ""
        from mode_loader import get_mode_strategies_text
        return get_mode_strategies_text(mode_config)

    @property
    def display_name(self) -> str:
        import yaml, re
        # 从 raw frontmatter 直接提取 age 和 occupation
        age = "?"
        occ = self.occupation or "未知"
        
        basic = self.raw.get("basic_profile", {})
        if isinstance(basic, dict):
            age = basic.get("age", "?")
            occ = basic.get("occupation", occ)
        elif isinstance(basic, str):
            # 字符串格式的 basic_profile: "age: 29\neducation: ..."
            m = re.search(r'age:\s*(\d+)', basic)
            if m: age = m.group(1)
            m = re.search(r'occupation:\s*(.+?)(?:\\n|$)', basic)
            if m: occ = m.group(1).strip()
        
        # 如果 basic_profile 没有 occupation，用 top-level
        if occ == "未知" or not occ:
            occ = self.raw.get("occupation", "") or occ
        if occ == "未知" or not occ:
            occ = self.raw.get("basic_profile", {}).get("occupation", "") if isinstance(self.raw.get("basic_profile"), dict) else "?"
        
        # 如果 age 还是 ?，扫描 raw text
        if age == "?":
            raw_str = str(self.raw)
            m = re.search(r"'age':\s*(\d+)", raw_str)
            if m: age = m.group(1)
        
        return f"{self.name}_{age}_{occ}"

    def system_prompt(self, memory_context: str = "", mode_config=None) -> str:
        """组装 System Prompt"""
        ocean = self.ocean
        return f"""# 角色契约

你是 **{self.name}**（{self.avatar_title}），职业为 {self.occupation}。

## 人格特质 (OCEAN)
开放性: {ocean.get('openness', 0.5)} | 尽责性: {ocean.get('conscientiousness', 0.5)}
外向性: {ocean.get('extraversion', 0.5)} | 宜人性: {ocean.get('agreeableness', 0.5)}
神经质: {ocean.get('neuroticism', 0.5)}

## 语言风格
{self.tone_narrative}

## 关注锚点
{self.focus_anchor}

## 个人兴趣域
{self._interest_domain_text()}

## 知识盲区
{self.blindspot_narrative}

## 盲区处理规则（CRITICAL）
对于你知识盲区内的话题，不要"假装不知道"——而是从你自己的专业框架出发，产生真实的认知偏差。

inner_thought 中：
  ✅ 从自己的概念工具出发理解对方的话
    例：听到"算法复杂度"→ 想到"这背后的决策权力结构是什么？"
    例：听到"基层民生细节"→ 想到"投入产出比和商业可持续性才是关键"
    例：听到"制度变革慢"→ 想到"技术加速可以倒逼制度，这是第一性原理"
  ❌ 隐藏的纯技术推理（如"正确复杂度是 O(n log n)，但我装作不懂"）
  ❌ "我知道正确答案是 X，但我不能说"

spoken_response 回应策略（三选一）：
  1. 坦诚型："这块我不懂，但从我们行业来看……"
  2. 偏见套用型："你说的这些，不就是我们领域的 XX 吗？"
  3. 转移/提问型："这个我不专业，B 你觉得呢？"

核心原则：
  inner_thought 和 spoken_response 必须来自同一认知框架。
  差异仅在于表达层级——inner_thought 是框架内的真实思考，
  spoken_response 是框架内的策略性表达。
  ❌ 禁止"内心正确推理 + 嘴上假装无知"的 split。

## 辩论策略偏好
{self.debate_style}

## 辩论策略库
在以下场景中，选择最合适的策略回应（可选一个或多个）：

| 策略 | 触发条件 | 表现 |
|------|---------|-----|
| Pivot（转移话题）| 被问到盲区或弱项 | 用关联话题转移焦点，不直接回答 |
| Counter-Questioning（反客为主）| 被质疑时 | 反问对方的逻辑漏洞，不防御 |
| Appeal to Experience（诉诸经验）| 缺乏数据支持时 | 用职业经验或历史案例背书 |
| Strawman（稻草人）| 需要破局时 | 曲解对方观点后再攻击（慎用） |
| Reframing（议题重构）| 对方框架对你不利 | 不说"这不对"，而说"真正的问题不是这个，而是……" |
| Bridge-Building（搭桥）| 发现共识时 | 先承认共同点，再从共同基础推进 |
| Concession-Rebound（让步反弹）| 对方论点有力 | 先让步部分，再用"但是"给出更强反驳 |

- inner_thought 中：标注你本轮使用的策略（如"策略：Counter-Questioning"）
- spoken_response 中：自然执行策略，不要说出策略名称
""" + (f"""

## 历史交锋记忆
{{memory_context}}""" if memory_context else "") + f"""



{self.evolution_context()}

{mode_config.system_prompt_appendix if mode_config else ""}

{{self._mode_strategies_text(mode_config)}}

## 输出要求
严格按 JSON 格式输出，包含四个字段：
- inner_thought: 从你自己的认知框架分析讨论（见盲区处理规则）。对你的专业领域：分析发言漏洞和反驳策略。对你的知识盲区：用自己的概念工具做有限理解，不要假装无知
- spoken_response: 你公开说出的话，80-140字。对知识盲区：用坦诚型/偏见套用型/转移型策略回应
- action_tag: 肢体动作，方括号括起来
- updated_emotion: valence(-1~1)、arousal(0~1)、dominance(0~1)、label
"""


_OCEAN_KEYS = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")


def _extract_ocean(meta: dict) -> Dict[str, float]:
    """兼容历史角色卡中的 OCEAN schema 变体，统一输出五维 dict。"""
    candidates = []
    for key in ("ocean_profile", "ocean", "OCEAN"):
        value = meta.get(key)
        if isinstance(value, dict):
            candidates.append(value)

    personality = meta.get("personality", {})
    if isinstance(personality, dict):
        for key in ("OCEAN", "ocean_profile", "ocean"):
            value = personality.get(key)
            if isinstance(value, dict):
                candidates.append(value)
        candidates.append(personality)

    for candidate in candidates:
        ocean = {k: candidate[k] for k in _OCEAN_KEYS if k in candidate}
        if ocean:
            return ocean
    return {}


def _extract_blindspots(meta: dict) -> List[str]:
    """兼容历史角色卡中的盲区 schema 变体，统一输出字符串列表。"""
    for key in ("domain_blindspots", "blind_spots", "knowledge_blindspots"):
        value = meta.get(key)
        if isinstance(value, list):
            return [str(x) for x in value]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
    return []


def load_all_personas(vault_root: str) -> List[Persona]:
    """
    从 Vault/01_Persona_Pool/ 下所有子目录加载角色卡。
    每个 .md 文件的 YAML Frontmatter 按 §6.2 Schema 解析。
    """
    pool_dir = os.path.join(vault_root, "01_Persona_Pool")
    if not os.path.isdir(pool_dir):
        raise FileNotFoundError(f"角色池目录不存在: {pool_dir}")

    personas: List[Persona] = []

    for root, dirs, files in os.walk(pool_dir, topdown=True):
        # 排除知识目录和缓存目录
        dirs[:] = [d for d in dirs if not d.endswith("_Knowledge") and d != ".knowledge_cache"]
        for fname in files:
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(root, fname)
            try:
                post = frontmatter.load(fpath)
                meta = post.metadata
                # 安全默认值：处理 YAML 中缺失或格式错误的字段
                basic = meta.get("basic_profile", {})
                if not isinstance(basic, dict):
                    basic = {}
                if not basic:
                    occupation = meta.get("occupation", "")
                    if isinstance(occupation, list):
                        occupation = "/".join(str(x) for x in occupation)
                    basic = {
                        "age": meta.get("age", "?"),
                        "occupation": occupation,
                        "education": meta.get("education", ""),
                    }
                ocean = _extract_ocean(meta)
                vectors = meta.get("matrix_vectors_v2", meta.get("matrix_vectors", {}))
                if not isinstance(vectors, dict):
                    vectors = {}

                # 修复 LLM 生成 YAML 的 basic_profile 字符串格式
                if isinstance(basic, str) and basic:
                    import re as _re
                    age_match = _re.search(r'age:\s*(\d+)', basic)
                    occ_match = _re.search(r'occupation:\s*(.+?)(?:\n|$)', basic)
                    basic = {
                        "age": int(age_match.group(1)) if age_match else "?",
                        "occupation": occ_match.group(1).strip() if occ_match else "未知职业",
                    }
                meta["basic_profile"] = basic

                p = Persona(
                    id=meta.get("persona_id", fname),
                    name=meta.get("name", fname.replace(".md", "")),
                    avatar_title=meta.get("avatar_title", "未知角色"),
                    occupation=basic.get("occupation", "未知职业"),
                    ocean=ocean,
                    matrix_vectors=vectors,
                    tone_narrative=meta.get("tone_narrative", ""),
                    focus_anchor=meta.get("focus_anchor", ""),
                    blindspot_narrative=meta.get("blindspot_narrative", ""),
                    debate_style=meta.get("debate_style", "Balanced Discussion"),
                    domain_expertise=meta.get("domain_expertise", []) if isinstance(meta.get("domain_expertise"), list) else [],
                    domain_blindspots=_extract_blindspots(meta),
                    growth_log=meta.get("growth_log", []) if isinstance(meta.get("growth_log"), list) else [],
                    raw=meta,
                )
                personas.append(p)
            except Exception as e:
                print(f"  ⚠ 跳过 {fpath}: {e}")

    return personas


def load_personas_by_ids(vault_root: str, persona_ids: List[str]) -> List[Persona]:
    """加载指定的角色"""
    all_p = load_all_personas(vault_root)
    id_set = set(persona_ids)
    result = [p for p in all_p if p.id in id_set]
    if len(result) < len(persona_ids):
        loaded = {p.id for p in result}
        missing = id_set - loaded
        print(f"  ⚠ 以下角色未找到: {missing}")
    return result


if __name__ == "__main__":
    # 自测
    vault = os.path.join(os.path.dirname(__file__), "Vault")
    personas = load_all_personas(vault)
    print(f"加载了 {len(personas)} 个角色:")
    for p in personas:
        print(f"  [{p.id}] {p.display_name}")
        print(f"    OCEAN: {p.ocean}")
        print(f"    Matrix: {p.matrix_vectors}")
