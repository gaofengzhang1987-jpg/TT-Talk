# Plan: character_audit.py --health 数据正确性修复

> SDD Phase 2 · 2026-07-31 · 对应 `tasks/spec-character-audit-health.md`

## 组件依赖

```text
build_health_report(personas, tracker, niche_map)   # 纯计算
├── persona_key(persona)                           # persona_id / id / p.id 归一化
├── usage_from_sessions(tracker, persona_keys)     # 出场统计
├── growth_counts(tracker)                         # 成长条目统计
└── niche_for(persona, niche_map)                  # niche_map → domain 兜底

cmd_health()
└── 读取 Vault JSON + load_all_personas
    → build_health_report → 打印格式化报告
```

## 实现顺序

1. 在 `character_audit.py` 新增纯函数 `build_health_report` 及 key/niche 归一化。
2. 重构 `cmd_health` 调用纯函数，保持输出版式不变。
3. 补全 `niche_map.json` 缺失角色映射。
4. 新增 `tests/test_character_audit.py`。
5. 跑 `pytest tests/ -q` 全量回归。

## 任务清单

- [x] Task 1: 实现纯函数健康报告计算
  - Acceptance: `build_health_report` 返回 usage/flags/niche/coverage/empty 结构化数据
  - Verify: 新增测试通过
  - Files: `character_audit.py`

- [x] Task 2: 重构 CLI 输出，保留现有版式
  - Acceptance: `python character_audit.py --health` 不再有 schema 导致的 Unknown
  - Verify: 手动运行命令检查输出
  - Files: `character_audit.py`

- [x] Task 3: 补全 niche_map.json
  - Acceptance: 51 个角色均可在 niche_map 或 domain 兜底下归入生态位
  - Verify: `build_health_report` 中 Unknown 为空
  - Files: `Vault/00_System_Specs/niche_map.json`

- [x] Task 4: 新增测试并全量回归
  - Acceptance: 测试覆盖 key 归一化、阈值、niche 兜底、覆盖率
  - Verify: `python -m pytest tests/ -q` 全部通过
  - Files: `tests/test_character_audit.py`
