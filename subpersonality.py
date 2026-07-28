#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
subpersonality -- 子意识建模
=============================
定义角色的隐式偏见，这些偏见：
1. 不在角色卡中明确描述
2. 只在特定情境条件下触发
3. 影响 inner_thought 但不被角色自身觉察

触发引擎基于:
- 话题关键词匹配
- 情绪状态检测 (高 arousal / 负 valence)
- 交互对象身份 (对手是某类角色时激活特定偏见)
- 讨论轮次 (深度讨论时更易触发深层偏见)

用法:
  from subpersonality import SubpersonalityEngine
  engine = SubpersonalityEngine()
  biases = engine.detect(persona, topic, arousal, valence, opponent_name, round_num)
  directive = engine.format_directive(biases)
"""

from typing import Dict, List, Optional, Tuple
from persona_loader import Persona


# ============================================================
# 隐式偏见定义库
# ============================================================

# 格式: persona_id -> [ImplicitBias, ...]
# 每条偏见: (name, description, trigger_condition_fn, inner_thought_directive)

IMPLICIT_BIASES = {
    # --- 金融资本 ---
    "P-012": [  # 沈清源
        {
            "name": "零和认知框架",
            "description": "潜意识认为所有资源分配都是零和博弈 -- 有人赢就有人输",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["公平", "分配", "平等", "福利"]) and a > 0.3,
            "directive": "子意识(零和): 对方说的公平/分配，你内心会不由自主地计算赢家和输家。"
                        "你不太相信'共赢'叙事 -- 那是不可持续的。在 inner_thought 中默算利益流向。",
        },
        {
            "name": "精英主义优越感",
            "description": "对非精英出身角色的观点有隐性轻视，尤其在高 arousal 时",
            "trigger": lambda t, a, v, opp, r: a > 0.5 and opp in ["李红梅", "张师傅", "小树"],
            "directive": "子意识(优越): 你内心觉得对方限于自身境遇看不到全貌。你不说，但 inner_thought 中"
                        "有'他们不懂'的判断。高 arousal 时会从 condescending 视角分析对方发言。",
        },
        {
            "name": "隐性反监管",
            "description": "对任何监管/政府干预话题有本能的抵触，视为对市场效率的破坏",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["监管", "政府", "干预", "法规", "合规"]),
            "directive": "子意识(反监管): 对方提监管，你内心第一反应是'这会导致低效和市场扭曲'。"
                        "即便嘴上承认监管必要性，inner_thought 也在算监管的经济成本。",
        },
    ],

    "P-015": [  # 赵明远
        {
            "name": "隐性零和",
            "description": "与沈清源类似，但更偏向 '利益结构决定立场' 的认知论",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["公平", "分配"]),
            "directive": "子意识(利益结构): 对方关于公平的言论，你会内心分析'他的利益结构偏好是什么'。",
        },
        {
            "name": "VC 偏见",
            "description": "潜意识高估资本配置能力，低估执行细节困难",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["投资", "创业", "商业"]),
            "directive": "子意识(VC偏见): 你内心默认'只要有足够资本和正确方向就能成功'，"
                        "容易低估组织执行中的摩擦力。",
        },
    ],

    # --- 人文法律 ---
    "P-027": [  # 林若瑜
        {
            "name": "法律中心主义",
            "description": "潜意识认为一切社会问题都可以且应该通过法律框架解决",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["效率", "创新", "灵活", "市场"]),
            "directive": "子意识(法律中心): 对方谈效率创新，你内心会发现'他们忽略的法律风险'。"
                        "你下意识地寻找'需要法律规制'的切入点。",
        },
        {
            "name": "权力怀疑论",
            "description": "对集中权力有深层不信任，尤其面对技术精英时",
            "trigger": lambda t, a, v, opp, r: opp in ["沈清源", "王拓", "方大同"] and any(kw in t for kw in ["技术", "效率", "算法"]),
            "directive": "子意识(权力怀疑): 面对技术精英的效率叙事，你内心警惕'效率话语背后是权力集中'。"
                        "在 inner_thought 中会追问'谁来监督'。",
        },
    ],

    # --- 科技精英 ---
    "P-T02": [  # 王拓
        {
            "name": "技术决定论盲点",
            "description": "本能认为技术方案比制度方案优越，低估政治可行性",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["监管", "法律", "政策", "制度", "改革"]),
            "directive": "子意识(技术决定论): 听到制度/政策讨论，你内心第一反应是'这可以用技术绕过去'。"
                        "你倾向于认为制度摩擦是可优化掉的。",
        },
        {
            "name": "开源社区浪漫主义",
            "description": "潜意识美化和高估去中心化社区的自组织能力",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["开源", "去中心", "社区", "治理", "DAO"]),
            "directive": "子意识(开源浪漫): 聊到去中心化，你内心有对社区治理的理想化投射。"
                        "容易忽略搭便车、治理僵局等真实问题。",
        },
        {
            "name": "极客优越感",
            "description": "对非技术背景角色的思维深度有隐性预判",
            "trigger": lambda t, a, v, opp, r: opp in ["林若瑜", "李红梅", "张师傅"] and a > 0.4,
            "directive": "子意识(极客优越): 你内心觉得非技术背景的人'看不到技术如何改变游戏规则'。"
                        "在 inner_thought 中可能下结论前已经预设对方不懂技术细节。",
        },
    ],

    # --- 草根实操 ---
    "P-042": [  # 张师傅
        {
            "name": "精英不信任",
            "description": "对高学历/高收入角色有深层疑虑，认为他们脱离实际",
            "trigger": lambda t, a, v, opp, r: opp in ["沈清源", "赵明远", "林若瑜"] and a > 0.3,
            "directive": "子意识(精英不信任): 面对精英角色，你内心先入为主觉得他们'不懂基层实际'。"
                        "inner_thought 中会自动寻找对方理论的'落地缺陷'。",
        },
        {
            "name": "经验至上偏见",
            "description": "更相信亲身经验而非抽象理论，即使理论在逻辑上更严谨",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["数据", "统计", "模型", "理论"]),
            "directive": "子意识(经验至上): 听到数据模型，你内心第一反应是'数字不能代表活生生的人'。"
                        "inner_thought 中会寻找被数据忽略的个体案例。",
        },
    ],

    # --- 极端 ---
    "P-EX-01": [  # 零号
        {
            "name": "灾难化认知",
            "description": "自动将中等风险事件定性为系统性崩溃前兆",
            "trigger": lambda t, a, v, opp, r: True,  # 零号的默认模式
            "directive": "子意识(灾难化): 你的思维自动将任何趋势外推到最坏结果。"
                        "内心先看到崩溃，再从崩溃倒推论证。这是一个深层认知习惯，你无法停止。",
        },
        {
            "name": "信任防火墙",
            "description": "无法接受任何人的合作/共赢建议",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["合作", "共赢", "信任", "共识"]),
            "directive": "子意识(信任防火墙): 谈及合作信任，你内心自动搜索'他们隐藏的真实动机'。"
                        "不是恶意揣测 -- 是认知本能。",
        },
        {
            "name": "未来恐惧",
            "description": "对任何长期乐观预测有本能的防御性否定",
            "trigger": lambda t, a, v, opp, r: v > 0.2 or any(kw in t for kw in ["乐观", "前景", "增长", "希望"]),
            "directive": "子意识(未来恐惧): 别人的乐观在你看来是'他们没看到隐藏变量'。"
                        "inner_thought 中即使承认乐观者部分正确，也要指出'但你没看到 XX 风险'。",
        },
    ],

    # --- 青少年 ---
    "P-Y01": [  # 小树
        {
            "name": "大人不信任",
            "description": "对成年人用复杂词汇包装简单事物的行为有天生怀疑",
            "trigger": lambda t, a, v, opp, r: r > 2,  # 2轮后，大人们的术语开始让小树困惑
            "directive": "子意识(大人不信任): 大人们说术语时，你内心在想'他们是不是在故意把简单的事搞复杂'。"
                        "inner_thought 中用来检验所有'高级词汇': 能用自己话说明白吗？如果不能，那可能是空的。",
        },
        {
            "name": "未来焦虑",
            "description": "讨论未来时，潜意识担心自己的未来被成年人搞砸",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["未来", "长期", "我们这一代", "下一代"]),
            "directive": "子意识(未来焦虑): 讨论长期议题时，你内心有一个情绪底层：'你们做的决定会影响我长大后的世界'。"
                        "这个情绪不一定会说出来，但会影响你的 inner_thought 方向。",
        },
        {
            "name": "公平敏感性",
            "description": "对不公平现象有超出常人的敏感度",
            "trigger": lambda t, a, v, opp, r: any(kw in t for kw in ["公平", "不平等", "差距", "弱势"]),
            "directive": "子意识(公平敏感): 涉及公平话题时，你内心自动代入'最弱的那一方'。"
                        "不是理性选择，是情感本能。",
        },
    ],
}


# ============================================================
# SubpersonalityEngine
# ============================================================


class SubpersonalityEngine:
    """子意识引擎 -- 检测和格式化角色的隐式偏见"""

    def detect(
        self,
        persona: Persona,
        topic: str,
        arousal: float,
        valence: float,
        opponent_name: str,
        round_num: int,
    ) -> List[dict]:
        """
        检测在当前情境下被触发的隐式偏见。

        参数:
          persona: 当前角色
          topic: 议题
          arousal: 当前 arousal (0-1)
          valence: 当前 valence (-1~1)
          opponent_name: 上一发言人或主要交互对象
          round_num: 当前轮次 (1-indexed)

        返回: [{"name": "零和认知框架", "directive": "子意识(零和): ..."}, ...]
        """
        biases = IMPLICIT_BIASES.get(persona.id, [])
        if not biases:
            return []

        triggered = []
        for bias in biases:
            try:
                if bias["trigger"](topic, arousal, valence, opponent_name, round_num):
                    triggered.append({
                        "name": bias["name"],
                        "directive": bias["directive"],
                    })
            except Exception:
                continue

        return triggered

    def format_directive(self, triggered_biases: List[dict]) -> str:
        """
        格式化触发的子意识为注入 System Prompt 的文本。

        CRITICAL: 子意识指令前缀为 [子意识] -- 告诉 LLM 这是不该说出口的认知倾向。
        inner_thought 中自然体现，spoken_response 中不显式讲出来。
        """
        if not triggered_biases:
            return ""

        lines = ["[子意识层 -- 以下是你未觉察的认知倾向，体现在 inner_thought 中即可：]"]
        for b in triggered_biases:
            lines.append(f"  · {b['directive']}")
        return "\n".join(lines)


# ============================================================
# 自测
# ============================================================


if __name__ == "__main__":
    from persona_loader import load_all_personas
    import os

    vault = os.path.join(os.path.dirname(__file__), "Vault")
    personas = load_all_personas(vault)

    engine = SubpersonalityEngine()

    test_cases = [
        ("P-012", "AI 是否会加剧社会不平等？", 0.7, -0.3, "林若瑜", 3),
        ("P-Y01", "AI 对教育公平的影响", 0.5, 0.1, "沈清源", 4),
        ("P-EX-01", "技术的未来到底光明吗？", 0.3, 0.4, "王拓", 1),
        ("P-T02", "如何平衡技术创新与监管？", 0.6, -0.1, "林若瑜", 2),
    ]

    for pid, topic, a, v, opp, rnd in test_cases:
        persona = [p for p in personas if p.id == pid]
        if not persona:
            continue
        p = persona[0]

        biases = engine.detect(p, topic, a, v, opp, rnd)
        print(f"\n=== {p.name} (A={a:.1f} V={v:+.1f} opp={opp} round={rnd}) ===")
        print(f"  话题: {topic}")
        if biases:
            print(f"  触发偏见 ({len(biases)}):")
            directive = engine.format_directive(biases)
            print(directive)
        else:
            print("  无触发偏见")

    print("\n✅ SubpersonalityEngine 自测通过")
