#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_knowledge — my_KG → TT-Talk 知识分发脚本
================================================
从 /Users/hz/Desktop/my_KG 选择性地将知识文件分发到指定角色的 _Knowledge/ 目录。

设计原则:
  - 不是全量同步，而是选择性分发
  - 支持手动指定目标角色（--to 沈清源,林若瑜）
  - 支持自动匹配（--auto）：根据文件内容与角色的 expertise/blindspot 自动推荐
  - 支持 dry-run 预览（--dry-run）

用法:
  # 列出所有可用角色
  python sync_knowledge.py --list-characters

  # 预览：自动匹配哪些角色应该接收某个文件
  python sync_knowledge.py --source "my_KG/02_Concepts_B/概念_xxx.md" --auto --dry-run

  # 手动分发到指定角色
  python sync_knowledge.py --source "my_KG/02_Concepts_B/概念_xxx.md" --to 沈清源,林若瑜

  # 批量分发整个目录
  python sync_knowledge.py --source "my_KG/01_Raw_A/某本书.md" --auto
"""

import argparse
import os
import re
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from persona_loader import load_all_personas, Persona

MY_KG_ROOT = os.path.expanduser("~/Desktop/my_KG")
VAULT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Vault")
PERSONA_POOL = os.path.join(VAULT_ROOT, "01_Persona_Pool")

# ============================================================
# 角色发现
# ============================================================

def list_all_characters() -> List[Persona]:
    """列出所有固定池角色（排除客座专家）"""
    all_p = load_all_personas(VAULT_ROOT)
    return [p for p in all_p if not p.id.startswith("G-")]

def list_characters_with_details():
    """列出角色及其 expertise/blindspot"""
    chars = list_all_characters()
    print(f"\n{'='*70}")
    print(f"  角色池 ({len(chars)} 人)")
    print(f"{'='*70}\n")
    for p in sorted(chars, key=lambda x: x.name):
        expertise = ", ".join(p.domain_expertise[:3]) if p.domain_expertise else "无"
        blindspots = ", ".join(p.domain_blindspots[:2]) if p.domain_blindspots else "无"
        kdir = find_knowledge_dir(p.name)
        kcount = count_md_files(kdir)
        print(f"  [{p.id}] {p.display_name}")
        print(f"      专长: {expertise}")
        print(f"      盲区: {blindspots}")
        print(f"      知识: {kcount} 个文件")
        print()

# ============================================================
# 知识目录工具
# ============================================================

def find_knowledge_dir(name: str) -> str:
    """查找角色的 _Knowledge/ 目录"""
    for root, dirs, _ in os.walk(PERSONA_POOL):
        dirs[:] = [d for d in dirs if d.endswith("_Knowledge") or d == ".knowledge_cache" or not d.startswith(".")]
        kdir = os.path.join(root, f"{name}_Knowledge")
        if os.path.isdir(kdir):
            return kdir
    return ""

def count_md_files(directory: str) -> int:
    if not directory or not os.path.isdir(directory):
        return 0
    return len([f for f in os.listdir(directory) if f.endswith(".md")])

# ============================================================
# 自动匹配引擎
# ============================================================

# 专长关键词 → 文件内容关键词映射
EXPERTISE_FILE_MAP = {
    "半导体": ["芯片", "半导体", "硬件", "制造", "集成电路"],
    "商业化路径": ["商业", "盈利", "变现", "市场", "增长", "商业模式"],
    "资本运作": ["资本", "投资", "融资", "VC", "PE", "基金", "并购"],
    "宏观硬科技投资": ["科技", "硬科技", "创新", "研发", "技术投资"],
    "系统风险": ["风险", "崩溃", "系统", "危机", "泡沫", "系统性"],
    "博弈论": ["博弈", "策略", "均衡", "囚徒", "纳什"],
    "灾难预测": ["灾难", "末日", "灭绝", "崩盘", "风险预测"],
    "投资组合": ["投资", "组合", "配置", "收益", "资产"],
    "宏观经济": ["宏观", "经济", "GDP", "通胀", "货币", "财政"],
    "制造业": ["制造", "工厂", "产线", "工艺", "生产"],
    "机器学习": ["AI", "算法", "机器学习", "深度学习", "神经网络"],
    "Python": ["编程", "代码", "Python", "开源", "开发"],
    "金融": ["金融", "银行", "信贷", "利率", "债券"],
    "历史研究": ["历史", "朝代", "文明", "古代", "史"],
    "国际法": ["国际法", "条约", "主权", "管辖", "跨境"],
    "宪法": ["宪法", "权利", "基本法", "最高法", "立法"],
    "人体工学": ["人体", "设计", "残疾", "无障碍"],
    "无障碍设计": ["无障碍", "残障", "包容", "通用设计", "辅助"],
    "福利制度": ["福利", "保障", "补贴", "救济", "社保"],
    "社区叙事": ["社区", "基层", "邻里", "居民", "自治"],
    "企业运作": ["企业", "公司", "管理", "运营", "组织"],
    "游戏": ["游戏", "电竞", "玩家", "娱乐"],
    "短视频创作": ["短视频", "抖音", "创作", "内容", "自媒体"],
    "学校生活": ["学校", "教育", "老师", "课堂", "学生"],
    "数据结构": ["数据", "算法", "编程", "结构"],
}

BLINDSPOT_FILE_MAP = {
    "经济学": ["经济", "GDP", "通胀", "货币", "宏观"],
    "政治制度": ["政治", "制度", "体制", "政府", "治理"],
    "历史": ["历史", "朝代", "文明", "古代", "史"],
    "艺术设计": ["艺术", "设计", "美学", "创意", "视觉"],
    "基层民生细节": ["基层", "民生", "社区", "低保", "福利"],
    "情感心理学": ["情感", "心理", "情绪", "感受", "共情"],
    "实用主义": ["实用", "够用", "简单", "可行", "最小"],
    "渐进改良": ["渐进", "改良", "改革", "循序渐进"],
    "移动端": ["移动", "手机", "APP", "iOS", "安卓"],
    "UI设计": ["UI", "设计", "界面", "交互", "UX"],
}

def extract_file_keywords(filepath: str) -> Set[str]:
    """提取文件内容关键词"""
    keywords = set()
    # 从文件名提取
    basename = os.path.basename(filepath).replace(".md", "").lower()
    for word in re.split(r'[_\-\s]+', basename):
        if len(word) >= 2 and not word.isdigit():
            keywords.add(word)

    # 从文件内容前 2000 字提取
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read(2000).lower()
        for word in re.findall(r'[\u4e00-\u9fff]{2,4}', content):
            keywords.add(word)
    except Exception:
        pass

    return keywords

def score_character_match(persona: Persona, filepath: str) -> Tuple[float, str]:
    """
    计算角色与文件的匹配分。

    返回: (score, reason)
    - +1.0 ~ +0.5: 强烈推荐（专长高度匹配）
    - +0.5 ~ 0.0: 弱推荐
    - 0.0 ~ -0.5: 不推荐（盲区）
    - < -0.5: 强烈不推荐
    """
    keywords = extract_file_keywords(filepath)
    if not keywords:
        return 0.0, "无法提取关键词"

    reasons = []

    # 专长匹配
    expertise_hits = 0
    for exp in persona.domain_expertise:
        match_kws = EXPERTISE_FILE_MAP.get(exp, [exp])
        if any(kw in keywords for kw in match_kws):
            expertise_hits += 1
            reasons.append(f"专长匹配: {exp}")

    # 盲区检测
    blindspot_hits = 0
    for bs in persona.domain_blindspots:
        match_kws = BLINDSPOT_FILE_MAP.get(bs, [bs])
        if any(kw in keywords for kw in match_kws):
            blindspot_hits += 1
            reasons.append(f"盲区冲突: {bs}")

    # 计算分数
    score = min(expertise_hits * 0.3, 1.0) - min(blindspot_hits * 0.4, 1.0)
    return score, "; ".join(reasons) if reasons else "无明确匹配"

def auto_match(filepath: str, threshold: float = -0.5) -> Dict[str, dict]:
    """
    自动匹配：返回 {角色名: {score, reason, persona}, ...}
    所有 score >= threshold 的角色都会返回。
    """
    chars = list_all_characters()
    results = {}
    for p in chars:
        score, reason = score_character_match(p, filepath)
        if score >= threshold:
            results[p.name] = {
                "score": round(score, 2),
                "reason": reason,
                "persona": p,
            }
    return dict(sorted(results.items(), key=lambda x: x[1]["score"], reverse=True))

# ============================================================
# 分发操作
# ============================================================

def distribute_file(
    source: str,
    targets: List[str],
    dry_run: bool = False,
) -> Dict[str, bool]:
    """
    将源文件分发到目标角色的知识目录。

    返回: {角色名: 是否成功}
    """
    if not os.path.isfile(source):
        print(f"❌ 源文件不存在: {source}")
        return {}

    fname = os.path.basename(source)
    results = {}
    chars = {p.name: p for p in list_all_characters()}

    for target_name in targets:
        kdir = find_knowledge_dir(target_name)
        if not kdir:
            print(f"  ⚠ {target_name}: 未找到知识目录")
            results[target_name] = False
            continue

        dest = os.path.join(kdir, fname)
        if os.path.exists(dest) and not dry_run:
            # 不覆盖已有文件，生成带时间戳的版本
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            dest = os.path.join(kdir, f"{os.path.splitext(fname)[0]}_{ts}.md")

        if dry_run:
            action = "跳过(已存在)" if os.path.exists(dest.replace(f"_{datetime.now().strftime('%Y%m%d')}", "")) else "将复制"
            print(f"  📋 {target_name}: {action} → {os.path.basename(dest)}")
        else:
            shutil.copy2(source, dest)
            print(f"  ✅ {target_name}: 已分发 → {os.path.basename(dest)}")

        results[target_name] = True

    return results

def distribute_directory(
    source_dir: str,
    targets: List[str],
    dry_run: bool = False,
):
    """分发整个目录的 .md 文件"""
    if not os.path.isdir(source_dir):
        print(f"❌ 源目录不存在: {source_dir}")
        return

    md_files = []
    for root, _, files in os.walk(source_dir):
        for f in files:
            if f.endswith(".md") and not f.startswith("."):
                md_files.append(os.path.join(root, f))

    if not md_files:
        print(f"❌ 目录下无 .md 文件: {source_dir}")
        return

    print(f"\n📂 源目录: {source_dir}")
    print(f"  共 {len(md_files)} 个 .md 文件")
    print(f"  目标角色: {', '.join(targets)}")
    print(f"  模式: {'DRY-RUN（预览）' if dry_run else '正式分发'}")
    print()

    for fpath in md_files:
        relative = os.path.relpath(fpath, source_dir)
        print(f"  📄 {relative}")
        distribute_file(fpath, targets, dry_run=dry_run)
        print()

# ============================================================
# 交互式分发
# ============================================================

def interactive_distribute(filepath: str):
    """交互式分发：展示自动匹配结果，让用户选择目标角色"""
    matches = auto_match(filepath, threshold=-1.0)

    print(f"\n📄 文件: {os.path.basename(filepath)}")
    print(f"{'='*70}")
    print(f"  自动匹配结果（按推荐度排序）:")
    print()

    recommended = []
    neutral = []
    not_recommended = []

    for name, info in matches.items():
        score = info["score"]
        line = f"  [{info['score']:+.2f}] {name} ({info['persona'].avatar_title}) — {info['reason']}"
        if score > 0:
            recommended.append(line)
        elif score >= -0.5:
            neutral.append(line)
        else:
            not_recommended.append(line)

    if recommended:
        print("  🟢 推荐:")
        for line in recommended:
            print(line)
        print()

    if neutral:
        print("  🟡 中立:")
        for line in neutral:
            print(line)
        print()

    if not_recommended:
        print("  🔴 不推荐（盲区冲突）:")
        for line in not_recommended:
            print(line)
        print()

    # 交互选择
    all_names = list(matches.keys())
    print(f"请输入目标角色名（用逗号分隔），或输入 'all' 选择所有推荐角色，或 'q' 退出:")
    print(f"  可用角色: {', '.join(all_names)}")

    choice = input("> ").strip()
    if choice.lower() == 'q':
        print("已取消")
        return
    elif choice.lower() == 'all':
        targets = list(recommended.keys()) if recommended else all_names
    else:
        targets = [n.strip() for n in choice.split(",") if n.strip() in all_names]

    if not targets:
        print("未选择任何角色")
        return

    distribute_file(filepath, targets)

# ============================================================
# 主入口
# ============================================================

def resolve_source_path(path: str) -> str:
    """解析源路径（支持相对路径和 ~ 展开）"""
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return path
    # 相对路径：先尝试相对于 MY_KG_ROOT
    rel_to_mykg = os.path.join(MY_KG_ROOT, path)
    if os.path.exists(rel_to_mykg):
        return rel_to_mykg
    # 再尝试相对于当前目录
    rel_to_cwd = os.path.join(os.getcwd(), path)
    if os.path.exists(rel_to_cwd):
        return rel_to_cwd
    return path

def main():
    parser = argparse.ArgumentParser(
        description="my_KG → TT-Talk 角色知识分发工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python sync_knowledge.py --list-characters
  python sync_knowledge.py --source "02_Concepts_B/概念_xxx.md" --auto --dry-run
  python sync_knowledge.py --source "~/Desktop/my_KG/02_Concepts_B/概念_xxx.md" --to 沈清源,林若瑜
  python sync_knowledge.py --source "01_Raw_A" --auto
  python sync_knowledge.py -i "02_Concepts_B/概念_xxx.md"
        """,
    )
    parser.add_argument("--source", "-s", help="源文件或目录路径（支持相对于 my_KG 的路径）")
    parser.add_argument("--to", "-t", help="目标角色名（逗号分隔），如 '沈清源,林若瑜'")
    parser.add_argument("--auto", "-a", action="store_true", help="自动匹配角色")
    parser.add_argument("--dry-run", "-n", action="store_true", help="预览模式，不实际复制")
    parser.add_argument("--list-characters", "-l", action="store_true", help="列出所有可用角色")
    parser.add_argument("-i", "--interactive", help="交互式分发（指定单个文件路径）")

    args = parser.parse_args()

    # 列出角色
    if args.list_characters:
        list_characters_with_details()
        return

    # 交互式
    if args.interactive:
        filepath = resolve_source_path(args.interactive)
        interactive_distribute(filepath)
        return

    # 批量分发
    if not args.source:
        print("❌ 请指定 --source 参数，或使用 --help 查看用法")
        sys.exit(1)

    source = resolve_source_path(args.source)
    if not os.path.exists(source):
        print(f"❌ 源路径不存在: {source}")
        sys.exit(1)

    # 确定目标角色
    targets: List[str] = []

    if args.to:
        targets = [n.strip() for n in args.to.split(",")]
        # 验证角色名
        all_names = {p.name for p in list_all_characters()}
        invalid = [n for n in targets if n not in all_names]
        if invalid:
            print(f"⚠ 未知角色: {', '.join(invalid)}")
            targets = [n for n in targets if n in all_names]
        if not targets:
            print("❌ 无有效目标角色")
            sys.exit(1)

    elif args.auto:
        if os.path.isfile(source):
            matches = auto_match(source, threshold=0.01)
            targets = list(matches.keys())
            print(f"\n自动匹配结果:")
            for name, info in matches.items():
                print(f"  [{info['score']:+.2f}] {name} — {info['reason']}")
            if not targets:
                print("❌ 无角色匹配此文件")
                sys.exit(1)
        else:
            # 目录模式：对每个文件做 auto-match，汇总
            print(f"📂 扫描目录: {source}")
            targets = {p.name for p in list_all_characters()}
            targets = list(targets)

    else:
        print("❌ 请指定 --to 或 --auto 来确定目标角色")
        sys.exit(1)

    # 执行分发
    mode = "DRY-RUN（预览）" if args.dry_run else "正式分发"
    print(f"\n{'='*70}")
    print(f"  {mode}")
    print(f"  源: {source}")
    print(f"  目标: {', '.join(targets)} ({len(targets)} 人)")
    print(f"{'='*70}\n")

    if os.path.isfile(source):
        distribute_file(source, targets, dry_run=args.dry_run)
    else:
        distribute_directory(source, targets, dry_run=args.dry_run)

    print(f"\n✅ 完成")

if __name__ == "__main__":
    main()
