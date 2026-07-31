# TT-Talk 任务列表 — Round 2

> 基于 spec-v3-multimode.md 延期项 + 本轮债务偿还 | 2026-07-31

---

## R2-1: visionary 自然收敛逻辑

- [ ] **Task 1: 实现 heuristic 收敛检测（短发言检测）**
  - Acceptance: `run_debate_autogen` 在 visionary 模式下启用收敛检测：连续 3 轮 spoken_response < 100 字 → 提前结束
  - Acceptance: 收敛触发时打印 `🌙 自然收敛: 连续 N 轮短发言` 并正常结束
  - Acceptance: 非 visionary 模式不受影响
  - Verify: `python -m pytest tests/ -q` 保持 91/93；检查 visionary.log 含收敛标记
  - Files: `roundtable_autogen.py`

- [ ] **Task 2: 实现 LLM 辅助收敛检测（novel_frameworks 字段）**
  - Acceptance: `ModeratorOutput` 新增可选字段 `novel_frameworks: List[str]`
  - Acceptance: visionary 模式主持人总结 prompt 要求输出 `novel_frameworks` 字段
  - Acceptance: 可作为未来 LLM 收敛判断的数据源（本轮仅实现字段，不实现自动判断）
  - Verify: `generate_meeting_notes` 输出含"新框架"section（如果 moderator 返回了）
  - Files: `data_models.py`, `summarizer.py`

---

## R2-2: 修复预存测试失败

- [x] **Task 3: 修复弦子-唐婉清矩阵向量距离为 0**
  - Acceptance: `tests/test_matrix_deriver.py` 全部通过（2 个预存失败清零）
  - Acceptance: 弦子 (Creative_Audio) 和唐婉清 (Time_Deep) 的 matrix_vectors 互不相同
  - Acceptance: 不改变其他 persona 的向量数据
  - Verify: `pytest tests/test_matrix_deriver.py -v` 4 个测试全部 PASS
  - Files: `Vault/01_Persona_Pool/Creative_Audio/弦子.md`, `Vault/01_Persona_Pool/Time_Deep/唐婉清.md`

---

## R2-3: 健康度仪表盘

- [x] **Task 4: `character_audit.py --health`**
  - Acceptance: 输出按生态位分组的出场频率分布
  - Acceptance: 标记 COLD（≥8场未选）、沉睡（0 出场+0 成长）、过曝（>15 场+成长停滞）
  - Acceptance: 生态位覆盖率统计（最近 N 场）+ 建议优先招募的空置生态位
  - Verify: `python character_audit.py --health` 输出版面完整，数据与 `session_tracker.json` 一致
  - Files: `character_audit.py`

---

## R2-4: 模式感知端到端测试

- [ ] **Task 5: 新增 mode-aware system_prompt 测试**
  - Acceptance: 4 种新模式（visionary/crisis/interview/bookclub）的 system_prompt 均含各自的模式规则关键词
  - Acceptance: bookclub 模式 material_text 正确注入 initial_message
  - Verify: `pytest tests/test_modes.py -v` 全部 PASS
  - Files: `tests/test_modes.py`（新增）

---

## R2-5: Git 提交收尾

- [ ] **Task 6: 提交本轮所有改动 + push**
  - Acceptance: `git status` 无遗漏的未跟踪文件
  - Acceptance: commit message 总结 Round 1+2 全部改动
  - Acceptance: push 到 `gaofengzhang1987-jpg/TT-Talk` main 分支
  - Verify: `git log --oneline -1` 显示新 commit
  - Files: 无（git 操作）
