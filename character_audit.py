#!/usr/bin/env python3
from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL
# -*- coding: utf-8 -*-
"""
character_audit — 角色审计脚本
==============================
每 N 场（默认 10 场）辩论后，为指定角色生成一份审计报告：
  - 列出最近 N 场辩论中的 Reflection 摘要
  - 列出知识增长清单（新增文件 + 兴趣入口）
  - 列出偏见强度变化趋势
  - AI 给出建议：是否微调 domain_expertise、focus_anchor、cognitive_limitations

这是一个手动的、低频的工具。最终决策权归用户。

用法:
  python character_audit.py 沈清源
  python character_audit.py --all  # 审计所有角色
"""

import argparse
import os
import sys
from datetime import datetime
from typing import Dict, List

from persona_loader import load_all_personas, Persona
from deepseek_client import DeepSeekChatCompletionClient

VAULT_ROOT = os.path.join(os.path.dirname(__file__), "Vault")


def find_persona(name: str) -> tuple:
    """查找角色卡及其知识目录"""
    personas = load_all_personas(VAULT_ROOT)
    for p in personas:
        if p.name == name:
            # 查找知识目录
            kdir = ""
            pool_dir = os.path.join(VAULT_ROOT, "01_Persona_Pool")
            for root, dirs, _ in os.walk(pool_dir):
                dirs[:] = [d for d in dirs if not d.endswith("_Knowledge") and d != ".knowledge_cache"]
                kdir_candidate = os.path.join(root, f"{name}_Knowledge")
                if os.path.isdir(kdir_candidate):
                    kdir = kdir_candidate
                    break
            return p, kdir
    return None, ""


def gather_growth_data(persona: Persona, knowledge_dir: str) -> dict:
    """收集一个角色的所有成长数据"""
    data = {
        "name": persona.name,
        "occupation": persona.occupation,
        "age": persona.raw.get("basic_profile", {}).get("age", "?"),
        "growth_log": persona.growth_log,
        "knowledge_files": [],
        "bias_state": "",
        "interest_hints": [],
        "cognitive_reflections": [],
    }

    # 知识目录文件
    if knowledge_dir and os.path.isdir(knowledge_dir):
        for fname in sorted(os.listdir(knowledge_dir)):
            if fname.endswith(".md"):
                fpath = os.path.join(knowledge_dir, fname)
                if fname == "00_偏见状态.md":
                    with open(fpath, "r", encoding="utf-8") as f:
                        data["bias_state"] = f.read()[:1000]
                elif "兴趣入口" in fname:
                    data["interest_hints"].append(fname)
                elif "认知反思" in fname:
                    data["cognitive_reflections"].append(fname)
                data["knowledge_files"].append(fname)

    return data


def generate_audit_report(persona_data: dict) -> str:
    """LLM 生成审计报告"""
    import instructor
    from openai import OpenAI

    client = instructor.from_openai(
        OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com",
        ),
        mode=instructor.Mode.JSON,
    )

    prompt = f"""你是一位角色审计专家。请审核以下角色在多次辩论后的成长轨迹。

## 角色信息
- 姓名: {persona_data['name']}
- 职业: {persona_data['occupation']}
- 年龄: {persona_data['age']}
- 参与场次: {len(persona_data['growth_log'])} 场

## 成长记录
"""
    for log in persona_data['growth_log'][-5:]:
        prompt += f"- [{log.get('date', '?')}] {log.get('session', '')}: {', '.join(log.get('key_themes', []))}\n"

    prompt += f"""

## 知识库状态
- 总文件数: {len(persona_data['knowledge_files'])}
- 认知反思: {len(persona_data['cognitive_reflections'])} 篇
- 兴趣入口: {len(persona_data['interest_hints'])} 条

## 偏见状态
{persona_data['bias_state'][:800] or '无'}

## 请生成如下 JSON:
{{"summary": "角色成长一句话总结",
 "suggested_expertise_additions": ["建议添加的专业领域（空列表=无建议）"],
 "suggested_focus_adjustments": "是否建议微调关注锚点？不需要就说无需调整",
 "suggested_blindspot_adjustments": "是否有认知局限出现松动？不需要就说无变化",
 "growth_rate": "slow/moderate/fast",
 "notable_changes": ["3-5个值得注意的变化"]}}
"""

    from pydantic import BaseModel
    from typing import Optional

    class AuditReport(BaseModel):
        summary: str
        suggested_expertise_additions: List[str]
        suggested_focus_adjustments: str
        suggested_blindspot_adjustments: str
        growth_rate: str
        notable_changes: List[str]

    try:
        result: AuditReport = client.chat.completions.create(
            model="deepseek-chat",
            response_model=AuditReport,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=800,
            temperature=0.3,
        )
        return format_audit_display(result, persona_data['name'])
    except Exception as e:
        return f"审计失败: {e}"


def format_audit_display(report, name: str) -> str:
    """格式化审计报告为控制台输出"""
    lines = [
        f"\n{'='*60}",
        f"  🔍 {name} 的角色审计报告",
        f"{'='*60}",
        f"",
        f"📊 总结: {report.summary}",
        f"📈 成长速度: {report.growth_rate}",
        f"",
        f"⭐ 显著变化:",
    ]
    for c in report.notable_changes:
        lines.append(f"  · {c}")
    lines.append("")

    if report.suggested_expertise_additions:
        lines.append(f"🛠 建议添加专长: {', '.join(report.suggested_expertise_additions)}")

    lines.append(f"🎯 关注锚点建议: {report.suggested_focus_adjustments}")
    lines.append(f"🧠 盲区调整建议: {report.suggested_blindspot_adjustments}")
    lines.append(f"\n{'='*60}\n")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="角色审计工具")
    parser.add_argument("name", nargs="?", help="角色名")
    parser.add_argument("--all", action="store_true", help="审计所有有成长记录的角色")
    parser.add_argument("--health", action="store_true", help="池级健康度仪表盘")
    args = parser.parse_args()

    if args.health:
        cmd_health()
        return

    if args.all:
        personas = load_all_personas(VAULT_ROOT)
        targets = [(p.name, None) for p in personas if p.growth_log]
    elif args.name:
        targets = [(args.name, None)]
    else:
        print("请指定角色名或使用 --all")
        sys.exit(1)

    for name, _ in targets:
        persona, kdir = find_persona(name)
        if not persona:
            print(f"❌ 未找到角色: {name}")
            continue

        data = gather_growth_data(persona, kdir)

        total_sessions = len(data['growth_log'])
        total_files = len(data['knowledge_files'])
        print(f"\n{name}: {total_sessions} 场辩论, {total_files} 个知识文件, "
              f"{len(data['cognitive_reflections'])} 篇反思, "
              f"{len(data['interest_hints'])} 条兴趣入口")

        if total_sessions == 0:
            print("  ⚠ 尚无成长记录，跳过审计")
            continue

        report = generate_audit_report(data)
        print(report)




def cmd_health():
    """角色池健康度仪表盘"""
    import json, os
    from pathlib import Path
    from collections import Counter

    VAULT_ROOT = str(Path(__file__).parent / "Vault")
    from persona_loader import load_all_personas
    all_p = load_all_personas(VAULT_ROOT)

    tracker_path = os.path.join(VAULT_ROOT, "00_System_Specs", "session_tracker.json")
    if not os.path.exists(tracker_path):
        print("No session tracker found.")
        return

    with open(tracker_path) as f:
        tracker = json.load(f)

    sessions = tracker.get("sessions", [])
    total_sessions = len(sessions)

    # Build usage map
    usage = Counter()
    for s in sessions:
        for pid in s.get("personas", []):
            usage[pid] += 1

    # Build niche map from niche_map.json
    niche_map = {}
    niche_path = os.path.join(VAULT_ROOT, "00_System_Specs", "niche_map.json")
    if os.path.exists(niche_path):
        with open(niche_path) as f:
            nm = json.load(f)
        for pid, info in nm.items():
            niche_map[pid] = info.get("niche", "Unknown")
    # Fallback for personas not in niche_map
    for p in all_p:
        if p.id not in niche_map:
            niche_map[p.id] = "Unknown"

    # Group by niche
    niche_personas = {}
    for p in all_p:
        niche = niche_map.get(p.id, "Unknown")
        if niche not in niche_personas:
            niche_personas[niche] = []
        niche_personas[niche].append(p)

    print(f"\n角色池健康度报告 ({total_sessions} 场)")
    print("=" * 60)

    # Niche coverage
    recent_n = min(10, total_sessions)
    recent_niches = set()
    for s in sessions[-recent_n:]:
        for pid in s.get("personas", []):
            recent_niches.add(niche_map.get(pid, "Unknown"))
    print(f"\n生态位覆盖率 (近{recent_n}场): {len(recent_niches)}/{len(niche_personas)}")

    # Usage by niche
    print(f"\n出场频率 (生态位分组):")
    for niche, personas in sorted(niche_personas.items()):
        total = sum(usage.get(p.id, 0) for p in personas)
        bar = "█" * min(20, total) + "░" * max(0, 20 - min(20, total))
        tag = ""
        if total == 0 and total_sessions >= 8:
            tag = " ← COLD"
        elif total > 15:
            tag = " ← HOT"
        print(f"  {bar} {niche} ({len(personas)}人, {total}次){tag}")

    # Cold/sleeping/hot flags
    print(f"\n角色状态标记:")
    cold = []
    sleeping = []
    hot = []
    growth = tracker.get("growth_log", {})
    for p in all_p:
        u = usage.get(p.id, 0)
        g = len(growth.get(p.id, []))
        if u == 0 and total_sessions >= 8:
            if g == 0:
                sleeping.append(p)
            else:
                cold.append(p)
        elif u > 15 and g < 5:
            hot.append(p)

    if sleeping:
        print(f"  💤 沉睡 ({len(sleeping)}): {', '.join(p.name for p in sleeping)}")
    if cold:
        print(f"  🧊 冷却 ({len(cold)}): {', '.join(p.name for p in cold)}")
    if hot:
        print(f"  🔥 过曝 ({len(hot)}): {', '.join(p.name for p in hot)}")

    # Empty niches
    empty = [n for n, ps in niche_personas.items() if sum(usage.get(p.id, 0) for p in ps) == 0]
    if empty:
        print(f"\n空置生态位 ({len(empty)}): {', '.join(empty)}")

    print()


if __name__ == "__main__":
    main()
