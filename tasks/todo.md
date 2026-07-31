# TT-Talk 任务列表 — SDD Phase 3

> 基于 spec-v3-multimode.md + grill-me 审计发现 | 2026-07-31

---

## P0: 角色池利用率修复

- [x] **Task 1: 强制轮转配额 — 冷却改软冷却 + 出场加权**
  - Acceptance: `select_personas` 对长期未出场角色（≥8场未选）自动 +30% 相关性加权
  - Acceptance: 冷却改为软冷却（冷却期内评分 ×0.7 但不禁选，单人位 ×0.85）
  - Acceptance: `_select_best_combination` 新增 `usage_penalty` 项（权重 15%），降低高频角色综合得分
  - Verify: 运行 10 次 `--mode brainstorm -r 0`（仅选人不跑辩论），统计角色覆盖 ≥20/35
  - Files: `persona_selector.py`, `cooldown_manager.py`

- [x] **Task 2: 单人生态位保护机制**
  - Acceptance: 单人位角色冷却系数降为 0.3（冷却更短，允许高频出场）
  - Acceptance: `get_excluded_ids()` 对单人位返回空（永不禁选，但保留软冷却降权）
  - Acceptance: 生态位元数据写入 `Vault/00_System_Specs/niche_map.json`
  - Verify: 手动标记单人位后 `get_excluded_ids()` 不包含这些角色
  - Files: `cooldown_manager.py`

- [x] **Task 3: 选人策略生态位多样性权重提升**
  - Acceptance: `_select_best_combination` 公式调整为 张力 30% + 相关性 30% + 生态位 30% + 出场均衡 10%
  - Acceptance: 同生态位已有角色入选后，该生态位其他角色得分 ×0.3
  - Verify: 对比调整前后 5 次选题的生态位覆盖（预期从 8/26 升至 ≥14/26）
  - Files: `persona_selector.py`

---

## P1: 演化系统完善

- [x] **Task 4: 池级批量 cluster_patterns**
  - Acceptance: `cluster_patterns_batch()` 遍历全池所有 `_evolution.jsonl`，≥10 条 observation 的账本触发聚类
  - Acceptance: 每 N 场（默认 10）自动触发一次，或通过 `python cluster_evolution.py` 手动触发
  - Acceptance: 聚类结果追加为 `confirmed_trait` 行写入 ledger
  - Verify: 用林若瑜现有 39 条 observation 运行 → 产生 2-4 个 confirmed_trait，无重复
  - Files: `evolution.py`

- [x] **Task 5: 沉睡角色盲演进化**
  - Acceptance: 零出场角色（≥8场未选）每 N 场自动更新 `blindspot_narrative`
  - Acceptance: LLM 根据 pool 趋势生成环境变化摘要，逐个角色盲演
  - Acceptance: 不修改 OCEAN，只追加 `blindspot_narrative` + `[pool-evolution YYYY-MM-DD]` 标注
  - Verify: 手动标记 0 出场角色为沉睡 → 运行盲演 → `blindspot_narrative` 末尾有追加
  - Files: `evolution.py`

- [ ] **Task 6: 角色健康度仪表盘 `character_audit.py --health`**
  - Acceptance: 输出出场频率分布按生态位分组
  - Acceptance: 标记 COLD 角色（≥8场未选）+ 沉睡角色（0 成长条目 + 0 场）+ 过曝角色（>15 场 + 成长停滞）
  - Acceptance: 生态位覆盖率统计（最近 N 场）
  - Verify: `python character_audit.py --health` 输出版面完整，数据与 `session_tracker.json` 一致
  - Files: `character_audit.py`

---

## P2: 其余会议模式端到端验证（spec Phase 3）

- [x] **Task 7: 务虚会议 (visionary) 自然收敛结束条件**
  - Acceptance: ~~`end_condition.type: hybrid`~~ 未实现，延期至 spec Phase 3 实施
  - Acceptance: ~~收敛检测~~ 延期至 spec Phase 3 实施；当前使用固定轮次结束
  - Verify: `--mode visionary -r 1` 产出正确 section 标题（涌现主题、开放问题、后续探索）
  - Files: `roundtable_autogen.py`, `Vault/05_Modes/visionary.yaml`

- [x] **Task 8: 危机推演 (crisis) 端到端验证**
  - Acceptance: `--mode crisis` 正常启动，System Prompt 含"危机推演模式规则"
  - Acceptance: 发言含"二阶效应""缓解方案"关键词（抽样 3 条）
  - Verify: 单场不崩溃，会议笔记 section 标题匹配 crisis LABELS
  - Files: `Vault/05_Modes/crisis.yaml`

- [x] **Task 9: 圆桌访谈 (interview) 主持-被访者分离**
  - Acceptance: `--mode interview --host 林若瑜` 正确指定主持人
  - Acceptance: 主持人 prompt 含"提问、追问、引导"；被访者 prompt 含"从自己视角回答"
  - Verify: 单场 interview，日志中主持人发言 ≥30%
  - Files: `roundtable_autogen.py`, `Vault/05_Modes/interview.yaml`

- [x] **Task 10: 读书讨论 (bookclub) 材料输入**
  - Acceptance: `--mode bookclub --material tests/fixtures/sample_reading.md` 正常加载
  - Acceptance: 材料注入所有角色 system_prompt
  - Verify: 单场 bookclub，3 角色发言均引用材料原文
  - Files: `roundtable_autogen.py`, `Vault/05_Modes/bookclub.yaml`

---

## P3: 评估与收尾（spec Phase 4）

- [x] **Task 11: `debate_evaluator.py` 模式感知 + 重命名**
  - Acceptance: `evaluate_debate()` 新增 `mode_config` 参数，维度从 YAML 读取
  - Acceptance: 文件重命名 `session_evaluator.py`，旧 `from debate_evaluator import` 保持别名
  - Verify: `pytest tests/ -q` 保持 91/93 基线
  - Files: `debate_evaluator.py` → `session_evaluator.py`, `roundtable_autogen.py`

- [x] **Task 12: 会议笔记跨模式适配收尾**
  - Acceptance: 6 种模式 Meeting_Notes.md section 标题全部匹配对应 LABELS
  - Acceptance: 确认无模式仍使用默认 debate LABELS
  - Verify: 每种模式运行 `generate_meeting_notes()` 单独调用 → 检查输出 headings
  - Files: `summarizer.py`
