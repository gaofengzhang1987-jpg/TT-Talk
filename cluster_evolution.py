"""池级批量 pattern 聚类 — 扫描全池所有 _evolution.jsonl 并触发跨场聚类。

用法:
  python cluster_evolution.py              # 扫描全池
  python cluster_evolution.py --dry-run    # 仅报告，不写入
  python cluster_evolution.py --min-obs 5  # 自定义阈值
"""

import argparse
import os
from pathlib import Path

from evolution import cluster_patterns_batch

VAULT_ROOT = str(Path(__file__).parent / "Vault")


def main():
    parser = argparse.ArgumentParser(description="池级批量 evolution pattern 聚类")
    parser.add_argument("--dry-run", action="store_true", help="仅报告，不写入")
    parser.add_argument("--min-obs", type=int, default=10, help="最少 observation 数才触发聚类（默认 10）")
    parser.add_argument("--min-occurrences", type=int, default=3, help="pattern 最少出现次数才升级为 trait（默认 3）")
    args = parser.parse_args()

    print(f"扫描角色池 evolution ledger...")
    print(f"  阈值: >= {args.min_obs} observations, >= {args.min_occurrences} occurrences")
    if args.dry_run:
        print(f"  [DRY RUN — 不写入]")
    print()

    # dry-run 模式下，暂时禁用写入
    if args.dry_run:
        # 只做统计，不调用 cluster_patterns（因为会写入）
        _scan_only(VAULT_ROOT, args.min_obs)
        return

    results = cluster_patterns_batch(
        VAULT_ROOT,
        min_occurrences=args.min_occurrences,
        min_observations=args.min_obs,
    )

    if results:
        print(f"\n完成: {len(results)} 个角色产生了新的 confirmed_trait")
        for name, count in results.items():
            print(f"  {name}: +{count} traits")
    else:
        print(f"\n无角色达到聚类阈值。")


def _scan_only(vault_root: str, min_obs: int):
    """dry-run: 仅统计，不写入"""
    from evolution import EvolutionLedger
    pool_dir = os.path.join(vault_root, "01_Persona_Pool")
    total_ledgers = 0
    eligible = 0
    for root, dirs, files in os.walk(pool_dir):
        for d in dirs:
            if d.endswith("_Knowledge"):
                kdir = os.path.join(root, d)
                lp = os.path.join(kdir, "_evolution.jsonl")
                if os.path.isfile(lp):
                    total_ledgers += 1
                    ledger = EvolutionLedger(kdir)
                    obs_count = len(ledger.observations)
                    if obs_count >= min_obs:
                        eligible += 1
                        print(f"  {d.replace('_Knowledge', '')}: {obs_count} observations (eligible)")
    print(f"\n统计: {total_ledgers} ledgers, {eligible} eligible")


if __name__ == "__main__":
    main()
