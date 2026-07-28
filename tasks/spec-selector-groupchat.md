# Spec: SelectorGroupChat + 自定义 select_speaker

**SDD Phase 1: SPECIFY** · 2026-07-27 · 状态: 待人工评审

---

## Objective

将 `roundtable_autogen.py` 的编排引擎从 `RoundRobinGroupChat`（固定轮转）升级为 `SelectorGroupChat`（智能选人），通过自定义 `selector_func` 实现发言调度逻辑，让辩论的动态博弈感升级。

**目标用户**: 系统本身（非最终用户可见功能）。用户可感知的效果是：辩论不再按固定顺序发言，而是"看起来像真人圆桌——谁能说、谁说、什么时候说由局势决定"。

**成功标准**:
- 同一议题（如"AI 是否会加剧社会不平等"），RoundRobin 版和 Selector 版运行 3 次，Selector 版的发言顺序具有可观察的差异化模式（非固定 A→B→C 循环）
- `selector_func` 是纯 Python 确定性函数，不产生额外 LLM 调用成本
- 3 角色场景下，每个角色在 N 轮辩论中至少发言 floor(N/3) 次（不出现"某人被完全冷落"）
- 发言配额机制防止单一角色垄断 ≥ 50% 的总发言次数

---

## Tech Stack

| 层 | 技术 | 版本 |
|----|------|------|
| 编排 | AutoGen SelectorGroupChat | 0.7.5 |
| 模型客户端 | DeepSeekChatCompletionClient (自研) | — |
| 调度逻辑 | Python 纯函数 (selector_func) | 3.12 |
| 测试 | pytest | — |

**依赖**: 当前 `roundtable_autogen.py` 的完整管线（角色加载 → 客户端 → 辩论 → 总结 → 笔记）

---

## Commands

```
测试: pytest tests/test_select_speaker.py -v
运行: python roundtable_autogen.py "AI 是否会加剧社会不平等？"
对比: python roundtable.py "AI 是否会加剧社会不平等？"  # RoundRobin 版本留作对照组
```

---

## Project Structure

```
TT-Talk/
├── select_speaker.py          # [NEW] selector_func + 发言配额追踪器
├── roundtable_autogen.py      # [MODIFY] RoundRobinGroupChat → SelectorGroupChat
├── tests/
│   └── test_select_speaker.py # [NEW] selector_func 单元测试
└── tasks/
    ├── spec-selector-groupchat.md  # 本文件
    ├── plan.md                     # Phase 2 产出
    └── todo.md                     # Phase 3 产出
```

---

## Code Style

```python
# select_speaker.py — 风格示例
from typing import Sequence, Optional
from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage

def create_selector_func(agent_names: list[str], quotas: dict[str, int]):
    """
    工厂函数：返回一个闭包 selector_func。
    agent_names: 参与讨论的角色名列表（如 ["沈清源", "林若瑜", "王拓"]）
    quotas: 初始发言配额（如 {"沈清源": 3, "林若瑜": 3, "王拓": 3}）
    """
    last_speaker: Optional[str] = None
    speak_counts: dict[str, int] = {name: 0 for name in agent_names}

    def selector_func(
        messages: Sequence[BaseAgentEvent | BaseChatMessage],
    ) -> Optional[str]:
        """
        选人逻辑：
        1. 过滤配额耗尽的角色
        2. 若只剩 1 人 → 返回他
        3. 若都还有配额 → 优先选与上一位发言人 matrix_vectors 最"对撞"的角色
        4. 不返回同一说话人（allow_repeated_speaker=False）
        """
        # ...（见下文算法设计）
        return next_speaker

    return selector_func
```

**命名约定**: `snake_case` 函数，类型注解必写。`selector_func` 是闭包——外部状态（配额、last_speaker）通过闭包捕获，避免全局变量。

---

## Testing Strategy

**框架**: pytest

**测试层级**:

| 层级 | 测试内容 | 文件 |
|------|---------|------|
| 单元 | `selector_func` 配额消耗逻辑（给定 messages，验证返回值） | `tests/test_select_speaker.py` |
| 单元 | 配额耗尽后 token refresh 逻辑 | 同上 |
| 集成 | 3 角色 SelectorGroupChat 端到端（2 轮） | 改造 `roundtable_autogen.py` 的 `run_debate_autogen` |
| 对比 | 同一议题 RoundRobin vs Selector 发言顺序差异 | 手动运行 |

**覆盖率目标**: 单元测试覆盖 `selector_func` 的所有分支路径（配额耗尽/均等/对撞选择）。

---

## 算法设计

### 发言配额系统

```python
class QuotaTracker:
    """发言配额追踪器。每个 agent 每轮有固定配额，消耗完则不可选。"""

    def __init__(self, agent_names: list[str], quota_per_agent: int = 3):
        self.quota_per_agent = quota_per_agent
        self.remaining = {name: quota_per_agent for name in agent_names}
        self.total_spoken = {name: 0 for name in agent_names}

    def can_speak(self, name: str) -> bool:
        return self.remaining.get(name, 0) > 0

    def consume(self, name: str):
        self.remaining[name] -= 1
        self.total_spoken[name] += 1

    def all_exhausted(self) -> bool:
        return all(v <= 0 for v in self.remaining.values())

    def refresh_all(self):
        """当所有人都耗尽配额时，刷新新一轮配额"""
        for name in self.remaining:
            self.remaining[name] = self.quota_per_agent
```

### selector_func 决策流程

```
selector_func(messages):
  1. 解析 messages，获取 last_speaker（最后一条 ChatMessage 的 source）
  2. 过滤：从 agent_names 中排除 last_speaker（如果 allow_repeated_speaker=False）
  3. 过滤：排除配额耗尽的候选人
  4. 如果只剩 0 人 → refresh quotas → 回到步骤 2
  5. 如果只剩 1 人 → 返回他
  6. 如果 ≥ 2 人 → 按"对撞优先"策略选择：
     - 对每个候选人，计算与 last_speaker 的 matrix_vectors 欧氏距离
     - 返回距离最大的候选人（最"对立"的角色）
  7. consume(next_speaker) → 返回 next_speaker
```

### matrix_vectors 对撞计算

从角色卡的 `matrix_vectors`（tech_vs_humanities, capital_vs_grassroots, risk_tolerance, time_horizon）计算欧氏距离：

$$d(i, j) = \sqrt{\sum_{k} (V_{i,k} - V_{j,k})^2}$$

当前 3 个角色的 matrix_vectors：

| 角色 | tech | capital | risk | time |
|------|------|---------|------|------|
| 沈清源 | +0.8 | +0.9 | +0.7 | +0.8 |
| 林若瑜 | -0.7 | -0.5 | +0.3 | +0.6 |
| 王拓 | +0.95 | +0.3 | +0.9 | +0.95 |

预期对撞模式：沈清源 ↔ 林若瑜（最大距离）、王拓 ↔ 林若瑜（次大）、沈清源 ↔ 王拓（最小）

### 边界情况

| 场景 | 处理 |
|------|------|
| 首轮无 last_speaker | 随机选一个 |
| 配额全耗尽 | refresh_all() 后重新选 |
| 只剩 1 候选人 | 直接返回（即使与 last_speaker 相同——兜底） |
| messages 为空 | 随机选一个 |
| 所有候选人距离相同 | 随机选 |

---

## 实现范围（In Scope / Out of Scope）

### In Scope
- `QuotaTracker` 类
- `create_selector_func` 工厂函数 + 对撞选人逻辑
- `roundtable_autogen.py` 替换为 `SelectorGroupChat`
- 单元测试（配额 + 选人逻辑）
- 集成测试（3 角色端到端）

### Out of Scope
- 好感度矩阵（影响选人策略，但依赖 PAD 引擎，延后）
- 极端角色特殊配额（目前无极端角色）
- `candidate_func`（角色池筛选，需要 > 3 个角色）
- PAD 情绪衰减（单独的 Feature，延后）
- 抢话机制（依赖 PAD arousal，延后）

---

## Boundaries

### Always Do
- `selector_func` 返回值必须 ∈ agent_names ∪ {None}
- 配额消耗在 `consume()` 中原子化
- 测试先于实现（TDD）

### Ask First
- 修改 `selector_func` 的决策算法（添加新加权因子如好感度）
- 修改配额默认值（当前 3/人）
- 添加对撞计算的新维度

### Never Do
- 在 `selector_func` 内调用 LLM（破坏"零额外成本"约束）
- 硬编码角色名或 matrix_vectors（必须从外部注入）
- 删除 RoundRobinGroupChat 版本（保留为对照组 `roundtable.py`）

---

## Success Criteria

1. `pytest tests/test_select_speaker.py` 全部通过（≥ 5 个测试用例）
2. 同一议题运行 Selector 版，发言顺序与 RoundRobin 版（固定 A→B→C）可观察不同
3. 3 角色 × 5 轮 = 15 次发言中，每个角色发言次数 ∈ [4, 6]（不少于 4 次）
4. `selector_func` 每次调用 < 1ms（纯 Python 运算，不涉及 I/O）
5. `roundtable_autogen.py` 运行成功，会议笔记正常输出

---



---



---

## Open Questions — 已决策

1. **首轮选人**: 选最中立角色（林若瑜）。理由：社会学视角自然引出话题，后续角色可回应/反驳，对话张力从温和→激烈自然递进。王拓先说容易变成宣言式独白。
2. **配额值**: 3/人 合理。5轮×3人=15次发言，首次配额9次→第10次refresh，第15次刚好结束。每人发言3-5次，平衡且不僵硬。
3. **allow_repeated_speaker=False**: 采纳，不加反驳例外。解析"是否点名反驳"需要LLM调用，违反零额外成本约束。激烈辩论情绪通过"对撞优先"间接体现——被反驳者不能立即回嘴，但其对撞角色可以接话。



---

## 补充设计：反驳例外规则

**触发条件**: 上一发言人的 `spoken_response` 中包含其他角色名（纯字符串匹配，零 LLM 成本）。

**行为**: 被点名角色的发言配额中增加 1 个"反驳 token"。反驳 token 仅当轮有效（不跨 refresh 周期累积）。

**实现**:
```python
def _detect_rebuttal_target(last_content: str, agent_names: list[str], last_speaker: str) -> Optional[str]:
    for name in agent_names:
        if name != last_speaker and name in last_content:
            return name
    return None
```

**优先级**: 反驳 token > 对撞优先 > 配额均等。即：有人被点名 → 优先让他回应 → 否则按对撞距离选。

**约束**: 反驳例外每轮最多触发 1 次（防止 A→B→A→B ping-pong）。
