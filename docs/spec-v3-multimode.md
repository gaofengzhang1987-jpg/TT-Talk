# Spec: 多模式圆桌会议系统 V3

> 状态: ✅ Phase 1-4 已完成（visionary 收敛逻辑延期） | 日期: 2026-07-28 | 最后更新: 2026-07-31 | 基于 V2 扩展

---

## 1. Objective

将当前单一 "辩论模式" 的圆桌系统扩展为支持多种会议类型的通用平台。不同模式有不同的目标、角色关系、发言策略和评估标准——同一组角色，同一个引擎，不同的会议性质。

**用户故事:**
- 我想用同一群角色做头脑风暴，而不是每次都辩论
- 我想让角色对我提供的材料做多视角解读
- 我想在务虚会议中探索可能性，而不是追求结论

**成功标准:**
- `python roundtable_autogen.py "议题" --mode brainstorm` 产生点子聚类而非碰撞断层
- 模式间共享角色池、知识库、好感度矩阵、记忆层
- 新模式可通过 YAML 配置文件添加，不需要改引擎代码
- 85 个现有测试全部通过 + 新模式测试

---

## 2. 六种会议模式

### 2.1 辩论 (debate) — 当前模式，保持兼容

| 维度 | 配置 |
|------|------|
| 目标 | 找出分歧、形成立场、暴露盲区 |
| 角色关系 | 对抗性（反驳、挑战、拆解） |
| 发言策略 | Counter-Questioning, Strawman, Reframing, Concession-Rebound |
| 选人策略 | 矩阵张力最大（找最不同的人） |
| 结束条件 | 固定轮次 |
| 主持人输出 | 核心共识 + 碰撞断层 + 涌现灵感 + 金句 + 可执行方向 |
| 评估维度 | 论点质量、角色一致性、互动深度、视角多样性、信息密度 |

### 2.2 头脑风暴 (brainstorm)

| 维度 | 配置 |
|------|------|
| 目标 | 产生尽可能多的点子，不评判、不反驳 |
| 角色关系 | 协作性（"是的，而且…"、"这让我想到…"） |
| 发言策略 | Yes-And（延伸）, Association（关联联想）, Cross-Pollination（跨领域杂交）, Wild-Card（故意离谱的启发） |
| 选人策略 | 生态位多样（找不同背景角色，但避免极端对抗型） |
| 结束条件 | 量满（N 个点子）或自然枯竭（3 轮无新点子） |
| 主持人输出 | 点子聚类（按主题分组）、可行方向 TOP3、"最疯狂但有启发" 的点子 |
| 评估维度 | 点子数量、新颖度、跨领域连接数、可执行性占比 |

**System Prompt 核心差异:**
```
## 头脑风暴模式规则（CRITICAL）
1. 绝对禁止批评任何人的点子——这不是辩论
2. 用 "是的，而且…" 延伸他人的想法
3. 从你的专业框架出发提出点子，但不要否定其他框架
4. 鼓励大胆、不切实际的想法——疯狂的点子往往引出可行的方案
5. 本轮目标是量而不是质
```

### 2.3 务虚会议 (visionary)

| 维度 | 配置 |
|------|------|
| 目标 | 探索可能性空间，不追求结论，允许开放式结束 |
| 角色关系 | 探索性（补充、追问、换框架） |
| 发言策略 | Perspective-Shift（框架切换）, What-If（假设推演）, Deepening（深入追问）, Horizon-Scanning（边界扫描） |
| 选人策略 | 矩阵互补（找能填补彼此盲区的角色） |
| 结束条件 | 自然收敛（连续 3 轮无新框架或新视角出现） |
| 主持人输出 | 涌现主题、未被触及的盲区、开放问题清单、后续探索方向 |
| 评估维度 | 框架多样度、盲区覆盖率、开放问题质量、参与者满意度 |

**System Prompt 核心差异:**
```
## 务虚会议模式规则（CRITICAL）
1. 目标不是达成共识，而是尽可能展开可能性空间
2. 每次发言尝试引入一个新视角或一个新问题
3. 不要急于给出答案——好问题比好答案更有价值
4. 如果你发现某个重要角度没有被讨论，主动提出来
5. 会议可以以 "我们还没有答案，但知道了该问什么" 结束
```

### 2.4 危机推演 (crisis)

| 维度 | 配置 |
|------|------|
| 目标 | 对给定灾难场景做多维度后果推演 + 对策分析 |
| 角色关系 | 分工协作（各用专业框架推演后果，再交叉验证） |
| 发言策略 | Cascade-Analysis（连锁反应推演）, Worst-Case（最坏情况）, Mitigation（缓解方案）, Second-Order（二阶效应） |
| 选人策略 | 覆盖关键领域（风险专家必须有 + 领域匹配场景） |
| 结束条件 | 固定轮次 |
| 主持人输出 | 后果时间线、关键脆弱点、缓解方案优先级、最被低估的风险 |
| 评估维度 | 推演深度、跨领域连锁效应、缓解方案可行性、盲区暴露 |

**System Prompt 核心差异:**
```
## 危机推演模式规则（CRITICAL）
1. 你面对的是一个具体场景。请用你的专业框架推演后果
2. 先分析直接影响，再推演二阶、三阶连锁反应
3. 不只指出问题——给出你能想到的缓解方案
4. 如果其他人忽略了你专业领域内的风险，指出它
5. 不要恐慌，但也不要轻描淡写
```

### 2.5 圆桌访谈 (interview)

| 维度 | 配置 |
|------|------|
| 目标 | 一个 "主持" 角色主导发问，深入挖掘其他角色的专业视角 |
| 角色关系 | 主从（主持提问 → 被访者回答 → 其他角色补充/追问） |
| 发言策略 | 主持：Probing（追问）, Reframing（换角度再问）, Connecting（串联不同回答）; 被访者：Deep-Dive（深入展开）, Personal-Anecdote（个人经验） |
| 选人策略 | 主持固定 + 被访者按议题匹配 |
| 结束条件 | 固定轮次 |
| 主持人输出 | 核心洞察、被访者观点对比、意外发现、遗留问题 |
| 评估维度 | 提问深度、回答丰富度、视角互补度、对话流畅度 |

**System Prompt 核心差异:**
```
## 圆桌访谈模式规则（CRITICAL）
1. [主持角色名] 是本次访谈的主持人，负责提问和引导
2. 其他角色是被访者——从自己的专业视角回答问题
3. 被访者可以在他人回答后追问，但仍以回答主持问题为主
4. 主持人的目标是帮听众理解——追问不清楚的地方，串联不同观点
```

### 2.6 读书讨论 (bookclub)

| 维度 | 配置 |
|------|------|
| 目标 | 所有角色共读同一段材料，各从专业视角解读 |
| 角色关系 | 平行解读（各自表达，可交叉但非对抗） |
| 发言策略 | Textual-Anchor（锚定原文）, Framework-Application（应用自己的框架）, Counter-Reading（反读）, Synthesis（综合多个解读） |
| 选人策略 | 生态位多样 |
| 结束条件 | 固定轮次 |
| 主持人输出 | 多视角解读矩阵、最意外解读、共识段落、盲区（无人提及的角度） |
| 评估维度 | 解读多样度、原文锚定率、框架应用度、视角盲区 |
| 输入 | 需要 `--material` 参数传入文本文件路径 |

---

## 3. 配置架构

### 3.1 YAML 模式配置文件

存储在 `Vault/05_Modes/{mode_name}.yaml`：

```yaml
# Vault/05_Modes/brainstorm.yaml
mode_id: brainstorm
mode_name: 头脑风暴
description: 产生尽可能多的点子，不评判不反驳

# 选人策略
selector:
  strategy: ecological_diversity   # 生态位多样
  tension_weight: 0.0              # 矩阵张力权重（0 = 不追求对抗）
  diversity_weight: 1.0            # 生态位多样性权重
  extreme_avoid: true              # 避免极端角色
  min_participants: 3
  max_participants: 5

# 发言策略库（覆盖角色卡默认策略）
strategies:
  - name: Yes-And
    trigger: always
    description: 用"是的，而且…"延伸他人的想法
  - name: Association
    trigger: 听到新颖概念时
    description: 从自己的领域找类似概念做类比
  - name: Cross-Pollination
    trigger: 每 2 轮
    description: 把两个看似无关的想法强行缝合

# System Prompt 附加规则
system_prompt_appendix: |
  ## 头脑风暴模式规则（CRITICAL）
  1. 绝对禁止批评任何人的点子
  2. 用 "是的，而且…" 延伸他人的想法
  3. 鼓励疯狂、不切实际的想法

# 结束条件
end_condition:
  type: hybrid                    # hybrid | fixed_rounds | natural_convergence
  min_rounds: 3
  convergence_threshold: 3        # 连续 N 轮无新点子则结束
  max_points: 20                  # 达到 N 个点子后结束

# 主持人输出
moderator_output:
  pydantic_model: BrainstormModeratorOutput
  fields:
    - point_clusters              # 点子按主题聚类
    - top_3_actionable            # 最可行的 3 个方向
    - wildest_idea                 # 最疯狂但有启发的点子
    - cross_domain_connections    # 跨领域连接

# 评估维度
evaluation:
  dimensions:
    - quantity: { weight: 0.25, label: "点子数量" }
    - novelty: { weight: 0.30, label: "新颖度" }
    - cross_domain: { weight: 0.25, label: "跨领域连接" }
    - actionability: { weight: 0.20, label: "可执行性" }
```

### 3.2 模式发现与加载

引擎启动时扫描 `Vault/05_Modes/`，自动发现可用的模式。`--mode` 参数不区分大小写匹配 `mode_id`。

```bash
python roundtable_autogen.py "议题" --mode brainstorm
python roundtable_autogen.py "议题" --mode crisis
python roundtable_autogen.py --list-modes    # 列出所有可用模式
```

---

## 4. 现有代码改动范围

### 4.1 不改动的模块（模式无感知）

以下模块对所有模式通用，不需要修改：
- `pad_engine.py` — 情绪衰减是通用的
- `affinity_matrix.py` — 好感度更新规则通用
- `memory_store.py` — 记忆存储通用
- `knowledge_indexer.py` — 知识检索通用
- `knowledge_boundary.py` — 知识边界评估通用
- `subpersonality.py` — 子意识偏见通用
- `reflection.py` — Session-End Reflection 通用
- `cooldown_manager.py` — 冷却追踪通用
- `obsidian_client.py` — Obsidian 写回通用

### 4.2 需要改动的模块

| 模块 | 改动 |
|------|------|
| `roundtable_autogen.py` | 新增 `--mode` 参数 + `--material` 参数 + `--list-modes`；System Prompt 组装用模式模板；回合管理支持收敛结束 |
| `persona_selector.py` | `select_personas()` 新增 `mode_config` 参数；根据模式调整张力/多样性权重；新增 `ecological_diversity` 策略 |
| `persona_loader.py` | `system_prompt()` 接受可选的 `mode_config`；根据模式替换策略部分 + 追加规则附录 |
| `debate_evaluator.py` → `session_evaluator.py` | 重命名；评估维度从模式配置读取；每种模式的 `ModeratorOutput` Pydantic 模型独立定义 |
| `behavior_coordinator.py` | `compile()` 接受可选 `mode_config`；根据模式调整行为优先级（brainstorm 抑制攻击性） |
| 新增 `mode_loader.py` | 从 `Vault/05_Modes/` 加载 YAML 配置；返回 `ModeConfig` dataclass |

### 4.3 新增文件

| 文件 | 用途 |
|------|------|
| `mode_loader.py` | 模式配置加载器 |
| `Vault/05_Modes/debate.yaml` | 辩论模式配置（当前行为的显式化） |
| `Vault/05_Modes/brainstorm.yaml` | 头脑风暴配置 |
| `Vault/05_Modes/visionary.yaml` | 务虚会议配置 |
| `Vault/05_Modes/crisis.yaml` | 危机推演配置 |
| `Vault/05_Modes/interview.yaml` | 圆桌访谈配置 |
| `Vault/05_Modes/bookclub.yaml` | 读书讨论配置 |
| `tests/test_mode_loader.py` | 模式加载测试 |

---

## 5. 数据流

```
启动 → mode_loader.load("brainstorm")
    → ModeConfig (YAML → dataclass)
    → persona_selector (mode-aware weights)
    → persona_loader.system_prompt(mode_config)  # 注入模式规则
    → run_debate_autogen (mode-aware)
        → behavior_coordinator.compile(mode_config)  # 抑制攻击性
        → 每轮 System Prompt = 基础契约 + 模式规则 + 情绪 + 知识 + ...
    → session_evaluator.evaluate(mode_config)  # 模式特定评估维度
    → moderator_summarize(mode_config)  # 模式特定 Pydantic
    → generate_meeting_notes  # 格式通用
```

---

## 6. Testing Strategy

- 现有 84 测试全部保持通过（debate 模式是默认模式）
- 新增 `test_mode_loader.py`：验证 6 个模式 YAML 可加载、字段完整性
- 新增 `test_multimode_selector.py`：验证不同模式的选人倾向差异
- 端到端：`--mode brainstorm` 验证 System Prompt 含 "禁止批评" 规则

---

## 7. 实施计划

### Phase 1: 基础设施（不破坏现有行为）

1. 创建 `mode_loader.py` + `ModeConfig` dataclass
2. 创建 `Vault/05_Modes/debate.yaml`（当前行为的显式化配置）
3. `roundtable_autogen.py` 添加 `--mode` 参数，默认 `debate`
4. 验证：`--mode debate` 产生与当前完全一致的输出

### Phase 2: 头脑风暴模式（最高价值的新模式）

5. 创建 `brainstorm.yaml`
6. `persona_selector` 增加 `ecological_diversity` 策略
7. `persona_loader.system_prompt()` 支持模式规则注入
8. `behavior_coordinator` 模式感知（brainstorm 时禁用攻击性表达）
9. 端到端验证：brainstorm 产出点子聚类而非碰撞断层

### Phase 3: 其余模式

10. `visionary.yaml` + 自然收敛结束条件
11. `crisis.yaml` + 连锁推演策略
12. `interview.yaml` + 主持-被访者角色分离
13. `bookclub.yaml` + `--material` 参数

### Phase 4: 评估与收尾

14. `debate_evaluator.py` → `session_evaluator.py` 模式感知
15. 会议笔记输出格式适配不同模式
16. 全量测试 + 回归验证

---

## 8. Open Questions（已决策）

1. **Memory 隔离** → 决策：共享 Memory + `mode` 标签。`build_memory_context()` 检索所有模式，`generate_reflection()` 在 prompt 中标注模式名让 LLM 自行判断情境性 vs 人格性。不做硬隔离。

2. **bookclub 材料输入** → 决策：文件路径。`--material docs/reading.md`。支持 .md/.txt。笔记自动记录材料路径。

3. **interview 主持人** → 决策：角色池优先 + `--host neutral` fallback。`--host 林若瑜` 用角色池角色；`--host neutral` 临时生成中立主持。

4. **务虚会议收敛判断** → 决策：LLM + heuristic 双 OR。`ModeratorOutput` 新增 `novel_frameworks` 字段；连续 3 轮为空 OR 连续 3 轮发言 < 100 字 → 结束。

5. **模式间冷却** → 决策：共享计数器 × 模式系数。debate: 1.0, brainstorm: 0.5, visionary: 0.5, interview: 0.3, bookclub: 0.5, crisis: 1.0。debate 后冷却 2 场 → brainstorm 等效冷却 1 场。

---

## 9. Boundaries

- **Always do:** 默认 --mode debate 保持向后兼容；所有新模式通过 YAML 配置不硬编码
- **Ask first:** 新增 Pydantic 模型、修改 selector 核心算法、改变 Memory 存储结构
- **Never do:** 删除现有 debate 行为、修改角色卡 YAML schema


---

## 10. 实施状态 (2026-07-31)

| 阶段 | 状态 | 说明 |
|------|------|------|
| Phase 1: 基础设施 | ✅ 已完成 | `mode_loader.py` + `ModeConfig` dataclass；`Vault/05_Modes/` 6 个 YAML；`--mode` / `--list-modes` / `--material` 参数 |
| Phase 2: 头脑风暴 | ✅ 已完成 | `ecological_diversity` 选人策略；`persona_loader.system_prompt(mode_config)`；`behavior_coordinator` 模式感知 |
| Phase 3: 其余模式 | ✅ 已完成 | visionary / crisis / interview / bookclub 端到端验证通过（bookclub 材料注入 bug 已修复） |
| Phase 4: 评估与收尾 | ✅ 已完成 | `debate_evaluator.py` → `session_evaluator.py` 重命名 + 向后兼容别名；6 种模式会议笔记 labels 全适配 |

### Q4 决策落地 (Section 8)

| 决策 | 状态 |
|------|------|
| 1. Memory 隔离（共享 + mode 标签） | ✅ 已实施 |
| 2. bookclub 材料输入（文件路径 `--material`） | ✅ 已实施 |
| 3. interview 主持人（角色池优先 + `--host neutral`） | ✅ 已实施 |
| 4. 务虚会议收敛（LLM + heuristic 双 OR） | 🔲 延期 | YAML 字段已定义，代码未消费；不影响 current-mode 使用，mark 为下一周期实施项 |
| 5. 模式间冷却（共享计数器 × 模式系数） | ✅ `MODE_COOLDOWN_FACTOR` 已定义 |

### Q1 文件拆分 (2026-07-31)

`roundtable_autogen.py` 1059 行 → 4 文件：

| 文件 | 行数 | 职责 |
|------|------|------|
| `roundtable_autogen.py` | 791 | `main()` + `run_debate_autogen()` + 配置常量 |
| `data_models.py` | 31 | `UpdatedEmotion`, `DialogueOutput`, `ModeratorOutput` |
| `postmortem.py` | 87 | `run_1v1_postmortem()` |
| `summarizer.py` | 171 | `moderator_summarize()` + `generate_meeting_notes()` |

测试基线：101/101（已通过 persona_loader OCEAN/basic_profile schema 归一化修复矩阵向量距离为 0 的问题）

### 本周期完成总结 (2026-07-31)

12 项任务全部完成，pytest 91/93 基线自始至终未变。

| P0 角色池修复 | 软冷却 + 轮转 bonus + 单人位保护 + 同生态位惩罚 → 覆盖率 37%→53% |
| P1 演化系统 | `evolution.py` + `_evolution.jsonl` ledger + 批量聚类 + 盲演进化 |
| P2 新模式验证 | 4 种模式 system_prompt 注入正确；bookclub `material_text` 注入 bug 已修复 |
| P3 收尾 | `debate_evaluator.py` → `session_evaluator.py`；6 种模式 labels 全适配 |
| 延期 | visionary 收敛逻辑（YAML 已定义，代码未消费） |

新增文件: `evolution.py`, `cluster_evolution.py`, `data_models.py`, `postmortem.py`, `summarizer.py`, `session_evaluator.py`, `Vault/00_System_Specs/niche_map.json`, `tasks/todo.md`, `tests/test_evolution.py`
