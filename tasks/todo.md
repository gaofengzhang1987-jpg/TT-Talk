# Tasks: SelectorGroupChat + 自定义 select_speaker

**SDD Phase 3: TASKS** · 2026-07-27

---

## Phase A: QuotaTracker

- [ ] **Task A1**: 创建 `select_speaker.py` + `QuotaTracker` 类
  - Acceptance: `QuotaTracker("A","B","C", quota=3)` 初始化正确，`can_speak`/`consume`/`all_exhausted`/`refresh_all` 行为符合 spec
  - Verify: `pytest tests/test_select_speaker.py::test_quota_basic -v`
  - Files: `select_speaker.py` (new), `tests/test_select_speaker.py` (new)

- [ ] **Task A2**: QuotaTracker 边界测试
  - Acceptance: 配额耗尽→refresh→再耗尽 循环正确；单 Agent 场景不崩溃
  - Verify: `pytest tests/test_select_speaker.py::test_quota_edge -v`
  - Files: `tests/test_select_speaker.py`

## Phase B: selector_func

- [ ] **Task B1**: 实现 `create_selector_func` 工厂函数 + `_detect_rebuttal_target`
  - Acceptance: 首轮返回最中立角色；对撞优先选与 last_speaker 距离最大者；反驳例外优先于对撞
  - Verify: `pytest tests/test_select_speaker.py::test_selector_first -v`  
    `pytest tests/test_select_speaker.py::test_selector_tension -v`  
    `pytest tests/test_select_speaker.py::test_selector_rebuttal -v`
  - Files: `select_speaker.py`

- [ ] **Task B2**: selector_func 平衡性测试 + matrix_vectors 默认值
  - Acceptance: 15 次连续选人中每人被选 3-7 次；missing matrix_vectors 不崩溃
  - Verify: `pytest tests/test_select_speaker.py::test_selector_balance -v`  
    `pytest tests/test_select_speaker.py::test_selector_default_vectors -v`
  - Files: `select_speaker.py`, `tests/test_select_speaker.py`

## Phase C: 集成

- [ ] **Task C1**: `roundtable_autogen.py` 替换为 SelectorGroupChat
  - Acceptance: `run_debate_autogen` 使用 `SelectorGroupChat(selector_func=...)`, `allow_repeated_speaker=False`
  - Verify: `python roundtable_autogen.py -r 3 "AI 是否会加剧社会不平等？"` 运行成功
  - Files: `roundtable_autogen.py`

- [ ] **Task C2**: 端到端验证 + 对比 RoundRobin
  - Acceptance: 3 角色 × 3 轮 = 9 次发言全部成功；发言顺序可观察差异化
  - Verify: 运行两次对比发言顺序模式
  - Files: （验证步骤，不修改文件）
