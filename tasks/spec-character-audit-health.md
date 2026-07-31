# Spec: character_audit.py --health 数据正确性修复

## Objective

让 `python character_audit.py --health` 输出的角色池健康度数据与
`Vault/00_System_Specs/session_tracker.json`、`niche_map.json` 和角色卡 YAML 一致。

当前问题：
- 17 个角色卡用顶层 `id:`，loader 只读 `persona_id`，导致这些角色在健康报告中显示为 `Unknown`。
- `niche_map.json` 缺失这 17 个新 id，且含一个错误键 `?`。
- COLD/沉睡判定基于“总出场为 0”，不符合任务定义“COLD = 最近 8 场未选”。
- 健康报告没有自动化测试。

## Tech Stack

- Python 3.12（项目现有环境）
- `argparse` / `json` / `pathlib`（标准库）
- `pytest`（现有测试框架）

## Commands

```bash
python character_audit.py --health
python -m pytest tests/test_character_audit.py -q
python -m pytest tests/ -q
```

## Project Structure

```text
character_audit.py            # 重构 cmd_health，抽出可测试的纯函数
tests/test_character_audit.py # 新增健康报告单元测试
Vault/00_System_Specs/niche_map.json  # 补全缺失 id 映射（数据修复）
```

## Code Style

- 保持现有函数式风格，CLI 打印与数据计算分离。
- 新增纯函数 `build_health_report(personas, tracker, niche_map) -> dict`，CLI 只做格式化。
- 角色 key 解析统一为 `raw.get("persona_id") or raw.get("id") or p.id`。
- 不引入新依赖、不调用 LLM。

## Testing Strategy

- 新增 `tests/test_character_audit.py`，用构造的 Persona/session/niche fixture 验证：
  - 所有角色都能映射到生态位，无 `Unknown` 缺失映射
  - session 出场统计按角色 key 正确累计
  - COLD/沉睡/过曝判定符合阈值定义
  - 生态位覆盖率统计正确
- 最后运行全量 `pytest tests/ -q`，确认无回归。

## Boundaries

- Always：修改后运行全量测试；保留现有 CLI 输出结构。
- Ask first：改动 `session_tracker.json` 历史、改动全局 `persona.id` 语义。
- Never：伪造或美化出场/成长数据；删除现有健康报告能力。

## Success Criteria

1. `python character_audit.py --health` 中不再出现因 schema 缺失导致的 `Unknown (17人)`。
2. COLD 角色 = 最近 8 场未出场且总出场 >0（总场次 ≥8）；沉睡 = 总出场 0 且成长条目 0；过曝 = 总出场 >15 且成长条目 <5。
3. 生态位覆盖率按最近 N 场（N=min(10, total)）统计，且空置生态位不再包含 `Unknown`。
4. 新增测试覆盖上述判定；`pytest tests/ -q` 全部通过。

## Open Questions

- 无阻塞项。默认以角色卡 `domain` 作为 niche 兜底来源。
