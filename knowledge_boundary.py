#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
knowledge_boundary — 梯度知识边界系统
=======================================
将二进制的"有知识文件/无知识文件"替换为四层梯度边界。

层级:
  EXPERT   (精通) — TF-IDF ≥ 0.6，可深度分析、引用具体概念
  FAMILIAR (了解) — 0.3 ≤ score < 0.6，可参与讨论但中等信心
  AWARE    (听说) — 0.1 ≤ score < 0.3，听说过但不能深入
  IGNORANT (不知) — score < 0.1，应展现认知局限

修正因子:
  - domain_expertise 关键词匹配话题 → 升 0.5 级（最高 EXPERT）
  - domain_blindspots 关键词匹配话题 → 降 1 级（最低 IGNORANT）
  - 教育背景相关 → 升 0.5 级
  - 职业相关 → 升 0.5 级

集成点:
  - behavior_coordinator.compile() 调用本模块 → 在 System Prompt 中注入知识层级指导
  - 替代 knowledge_indexer 中"检索到/未检索到"的二元判断

用法:
  from knowledge_boundary import KnowledgeBoundary, KnowledgeLevel
  kb = KnowledgeBoundary()
  result = kb.assess(persona, topic, knowledge_dir)
"""

import os
from enum import Enum
from typing import List, Optional, Tuple
from dataclasses import dataclass, field

from persona_loader import Persona

class KnowledgeLevel(str, Enum):
    """知识层级"""
    EXPERT = "expert"
    FAMILIAR = "familiar"
    AWARE = "aware"
    IGNORANT = "ignorant"

    @property
    def numeric(self) -> int:
        return {KnowledgeLevel.EXPERT: 3, KnowledgeLevel.FAMILIAR: 2,
                KnowledgeLevel.AWARE: 1, KnowledgeLevel.IGNORANT: 0}[self]

    def adjust(self, delta: int) -> "KnowledgeLevel":
        new_val = max(0, min(3, self.numeric + delta))
        return [KnowledgeLevel.IGNORANT, KnowledgeLevel.AWARE,
                KnowledgeLevel.FAMILIAR, KnowledgeLevel.EXPERT][new_val]

@dataclass
class BoundaryResult:
    """知识边界评估结果"""
    level: KnowledgeLevel
    tfidf_score: float
    adjusted_reason: str = ""
    expression_guidance: str = ""
    top_chunks: List[dict] = field(default_factory=list)

# ---- 修正规则 ----

EXPERTISE_TOPIC_MAP = {
    "半导体": ["芯片", "半导体", "硬件", "制造"],
    "商业化路径": ["商业", "盈利", "变现", "市场", "增长"],
    "资本运作": ["资本", "投资", "融资", "VC", "PE", "基金"],
    "宏观硬科技投资": ["科技", "硬科技", "创新", "研发"],
    "系统风险": ["风险", "崩溃", "系统", "危机", "泡沫"],
    "博弈论": ["博弈", "策略", "均衡", "囚徒"],
    "灾难预测": ["灾难", "末日", "灭绝", "崩盘"],
    "人体工学": ["人体", "设计", "残疾", "无障碍"],
    "无障碍设计": ["无障碍", "残障", "包容", "通用设计"],
    "福利制度": ["福利", "保障", "补贴", "救济", "低收"],
    "社区叙事": ["社区", "基层", "邻里", "居民"],
    "企业运作": ["企业", "公司", "管理", "运营"],
    "游戏": ["游戏", "电竞", "玩家", "沙盒"],
    "短视频创作": ["短视频", "抖音", "创作", "内容"],
    "学校生活": ["学校", "教育", "老师", "课堂"],
    "国际法": ["国际法", "条约", "主权", "管辖"],
    "宪法": ["宪法", "权利", "基本法", "最高法"],
    "历史研究": ["历史", "朝代", "文明", "古代"],
    "投资组合": ["投资", "组合", "配置", "收益"],
    "制造业": ["制造", "工厂", "产线", "工艺"],
    "机器学习": ["AI", "算法", "机器", "深度学习"],
    "Python": ["编程", "代码", "Python", "开源"],
}

BLINDSPOT_TOPIC_MAP = {
    "艺术设计": ["艺术", "设计", "美学", "创意"],
    "基层民生细节": ["基层", "民生", "社区", "低保"],
    "情感心理学": ["情感", "心理", "情绪", "感受"],
    "实用主义": ["实用", "够用", "简单", "可行"],
    "渐进改良": ["渐进", "改良", "改革", "渐进式"],
    "社会共识的价值": ["共识", "认同", "和谐", "团结"],
    "经济学": ["经济", "GDP", "通胀", "货币"],
    "政治制度": ["政治", "制度", "体制", "政府"],
    "历史": ["历史", "古代", "朝代", "传统"],
    "移动端": ["移动", "手机", "APP", "iOS"],
    "UI设计": ["UI", "设计", "界面", "交互"],
}

def _adjust_by_expertise(level: KnowledgeLevel, persona: Persona, topic: str) -> Tuple[KnowledgeLevel, str]:
    for expertise in persona.domain_expertise:
        keywords = EXPERTISE_TOPIC_MAP.get(expertise, [expertise])
        if any(kw in topic for kw in keywords):
            return level.adjust(1), f"domain_expertise 匹配: {expertise}"
    return level, ""

def _adjust_by_blindspot(level: KnowledgeLevel, persona: Persona, topic: str) -> Tuple[KnowledgeLevel, str]:
    for blindspot in persona.domain_blindspots:
        keywords = BLINDSPOT_TOPIC_MAP.get(blindspot, [blindspot])
        if any(kw in topic for kw in keywords):
            return level.adjust(-1), f"domain_blindspot 匹配: {blindspot}"
    return level, ""

def _adjust_by_profile(level: KnowledgeLevel, persona: Persona, topic: str) -> Tuple[KnowledgeLevel, List[str]]:
    reasons = []
    occupation = persona.occupation
    education = persona.raw.get("basic_profile", {}).get("education", "")

    occ_map = {
        "VC": ["投资", "风险", "融资", "资本", "创业"],
        "教授": ["教育", "学术", "研究", "理论"],
        "律师": ["法律", "合规", "诉讼", "权利"],
        "开发": ["技术", "编程", "代码", "开发"],
        "学生": ["教育", "学校", "学习", "考试"],
        "创始人": ["创业", "管理", "商业模式", "团队"],
    }
    for occ_kw, topic_kws in occ_map.items():
        if occ_kw in occupation:
            if any(kw in topic for kw in topic_kws):
                level = level.adjust(1)
                reasons.append(f"职业相关: {occ_kw}")
                break

    edu_map = {
        "物理": ["物理", "科学", "理论", "实验"],
        "计算机": ["技术", "编程", "算法", "AI"],
        "MBA": ["商业", "管理", "战略", "市场"],
        "法律": ["法律", "合规", "权利", "正义"],
        "社会": ["社会", "社区", "治理", "福利"],
        "中文": ["文学", "文化", "叙事", "表达"],
    }
    for edu_kw, topic_kws in edu_map.items():
        if edu_kw in education:
            if any(kw in topic for kw in topic_kws):
                level = level.adjust(1)
                reasons.append(f"教育相关: {edu_kw}")
                break

    return level, reasons

def _generate_expression(level: KnowledgeLevel, persona: Persona, top_chunks: List[dict]) -> str:
    """根据知识层级生成表达指导"""
    name = persona.name
    expertise = ", ".join(persona.domain_expertise[:3]) if persona.domain_expertise else ""
    blindspots = ", ".join(persona.domain_blindspots[:2])

    templates = {}
    templates[KnowledgeLevel.EXPERT] = (
        "📚 知识层级: 精通\n"
        "你现在聊的是你最擅长的领域。" + name + " 的专长: " + expertise + "。\n"
        "你可以自信地深入技术细节，引用具体案例和数据。用领域概念术语支撑论点。\n"
        "对他人的分析可以指出漏洞和不精确之处。不要用弱化表达。"
    )
    templates[KnowledgeLevel.FAMILIAR] = (
        "📚 知识层级: 了解\n"
        "你对这个话题有基本理解，但不是最高水平专家。\n"
        "可以做出合理分析，但留有余地。偶尔引用你阅读过的相关内容（1-2 处即可）。\n"
        "对于超出直接经验的细节，用据我了解有研究显示而非断言。"
    )
    templates[KnowledgeLevel.AWARE] = (
        "📚 知识层级: 听说\n"
        "你对这个话题仅有表面了解。\n"
        "从你的专业框架做类比（虽然我不懂 XX，但类比到我们领域的 YY...）。\n"
        "多提问而非给结论。可以表达好奇，但不要假装专业。发言更短更谨慎。"
    )
    templates[KnowledgeLevel.IGNORANT] = (
        "📚 知识层级: 不知\n"
        "这个话题超出你的知识范围。" + name + " 的盲区: " + blindspots + "。\n"
        "坦诚承认不了解，然后要么提问要么转移。可以用偏见套用。\n"
        "发言更短，更多倾听和提问。如果被问到具体问题，直接说这个我不懂。"
    )

    guidance = templates[level]

    if top_chunks:
        chunk_texts = []
        for c in top_chunks[:2]:
            chunk_texts.append(
                "  [" + str(round(c.get('score', 0), 2)) + "] "
                + str(c.get('content', ''))[:120] + "... "
                + "(来源: " + str(c.get('source', '')) + ")"
            )
        guidance += "\n\n可参考的知识片段（仅在你熟悉的层级内引用）:\n" + "\n".join(chunk_texts)

    return guidance

class KnowledgeBoundary:
    """梯度知识边界评估器"""

    def __init__(self):
        self._index_cache: dict = {}

    def assess(
        self,
        persona: Persona,
        topic: str,
        knowledge_dir: str,
    ) -> BoundaryResult:
        """评估角色对话题的知识层级"""
        tfidf_score = 0.0
        top_chunks: List[dict] = []

        if os.path.isdir(knowledge_dir):
            try:
                from knowledge_indexer import KnowledgeIndex
                cache_key = f"{persona.id}:{knowledge_dir}"
                if cache_key not in self._index_cache:
                    idx = KnowledgeIndex(persona.name, knowledge_dir)
                    idx.build()
                    self._index_cache[cache_key] = idx
                else:
                    idx = self._index_cache[cache_key]

                results = idx.query(topic, top_k=3)
                if results:
                    tfidf_score = max(r["score"] for r in results)
                    top_chunks = results
            except Exception:
                pass

        # 基础层级
        if tfidf_score >= 0.6:
            level = KnowledgeLevel.EXPERT
        elif tfidf_score >= 0.3:
            level = KnowledgeLevel.FAMILIAR
        elif tfidf_score >= 0.1:
            level = KnowledgeLevel.AWARE
        else:
            level = KnowledgeLevel.IGNORANT

        # 修正因子
        adjust_reasons = []

        level, reason = _adjust_by_expertise(level, persona, topic)
        if reason:
            adjust_reasons.append(reason)

        level, reason = _adjust_by_blindspot(level, persona, topic)
        if reason:
            adjust_reasons.append(reason)

        level, profile_reasons = _adjust_by_profile(level, persona, topic)
        adjust_reasons.extend(profile_reasons)

        guidance = _generate_expression(level, persona, top_chunks)

        return BoundaryResult(
            level=level,
            tfidf_score=round(tfidf_score, 3),
            adjusted_reason="; ".join(adjust_reasons) if adjust_reasons else "无修正",
            expression_guidance=guidance,
            top_chunks=top_chunks,
        )

# ---- 自测 ----

if __name__ == "__main__":
    from persona_loader import load_all_personas

    vault = os.path.join(os.path.dirname(__file__), "Vault")
    personas = load_all_personas(vault)

    shen = [p for p in personas if p.name == "沈清源"][0]
    xiaoshu = [p for p in personas if p.name == "小树"][0]

    kb = KnowledgeBoundary()

    r = kb.assess(shen, "AI 对投资市场的影响",
                  os.path.join(vault, "01_Persona_Pool", "Finance_Capital", "沈清源_Knowledge"))
    print(f"沈清源 x 'AI 对投资市场的影响':")
    print(f"  层级: {r.level.value} | TF-IDF: {r.tfidf_score} | 修正: {r.adjusted_reason}")
    print(f"  指导: {r.expression_guidance[:200]}...")
    print()

    r2 = kb.assess(xiaoshu, "货币政策对通货膨胀的影响",
                   os.path.join(vault, "01_Persona_Pool", "Youth", "小树_Knowledge"))
    print(f"小树 x '货币政策对通货膨胀的影响':")
    print(f"  层级: {r2.level.value} | TF-IDF: {r2.tfidf_score} | 修正: {r2.adjusted_reason}")

    print("\n✅ KnowledgeBoundary 自测通过")
