# Plan: SelectorGroupChat + 自定义 select_speaker

**SDD Phase 2: PLAN** · 2026-07-27

---

## 1. 组件依赖图

```
select_speaker.py (NEW)
├── QuotaTracker          # 发言配额追踪器（零外部依赖）
└── create_selector_func  # 工厂函数（依赖 QuotaTracker + matrix_vectors）

roundtable_autogen.py (MODIFY)
└── run_debate_autogen()
    ├── SelectorGroupChat 替代 RoundRobinGroupChat
    ├── 注入 create_selector_func
    └── matrix_vectors 从 Persona 读取

tests/test_select_speaker.py (NEW)
├── test_quota_tracker       # 配额消耗/refresh
├── test_selector_first_turn # 首轮选中立角色
├── test_selector_tension    # 对撞优先选人
├── test_selector_rebuttal   # 反驳例外
└── test_selector_balance    # 配额均衡（每人 4-6 次）
```

## 2. 实现顺序

```
Phase A: QuotaTracker (独立，零依赖)
  → pytest: test_quota_tracker
  → 验证: 配额消耗、refresh、all_exhausted

Phase B: create_selector_func (依赖 QuotaTracker)
  → pytest: test_selector_first_turn, test_selector_tension, 
            test_selector_rebuttal, test_selector_balance
  → 验证: 所有 selector_func 分支路径

Phase C: roundtable_autogen.py 集成 (依赖 A+B)
  → 手动运行: python roundtable_autogen.py -r 2 "议题"
  → 验证: 发言顺序差异化，配额均衡，会议笔记正常
```

Phase A 和 B 可以合并为一次提交（总代码量小），Phase C 在测试通过后进行。

## 3. 风险与缓解

| 风险 | 概率 | 影响 | 缓解 |
|------|------|------|------|
| SelectorGroupChat 不接受 selector_func 返回的 last_speaker | 中 | 中 | 单 Agent 测试先验证 AutoGen 行为 |
| `messages` 参数结构与预期不同（BaseAgentEvent vs ChatMessage） | 中 | 低 | Phase B 测试中使用 mock messages |
| 反驳例外导致 A→B→A→B ping-pong | 低 | 低 | 已设计"每轮最多 1 次"限制 |
| matrix_vectors 未在 Persona 中定义 | 低 | 中 | `run_debate_autogen` 添加默认值兜底 |

## 4. 验证检查点

| 检查点 | 验证方式 |
|--------|---------|
| QuotaTracker 单元测试通过 | `pytest tests/test_select_speaker.py -k quota -v` |
| selector_func 全部路径覆盖 | `pytest tests/test_select_speaker.py -v`（≥ 6 tests） |
| Selector 版端到端运行 | `python roundtable_autogen.py -r 3 "AI 是否会加剧社会不平等？"` |
| 发言均衡性 | 每个角色发言 3-7 次（3 轮 × 3 人 = 9 次） |
| 对比 RoundRobin | 手动观察发言顺序不再固定 A→B→C |

## 5. 回滚策略

若 SelectorGroupChat 集成出现无法快速修复的问题：
- 保留 `roundtable.py`（手动 Instructor 编排）作为稳定回退
- `roundtable_autogen.py` 中的 RoundRobinGroupChat 代码通过 git 历史可恢复
