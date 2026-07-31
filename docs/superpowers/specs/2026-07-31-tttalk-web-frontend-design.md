# TT-Talk 圆桌讨论 Web 前端 — 设计文件

> 版本: v1.0 | 日期: 2026-07-31 | 状态: 设计定稿

## 1. 概述

### 1.1 目标

为 TT-Talk（硅基纸片人圆桌讨论系统）构建 Web 操作界面，替代现有 CLI 交互模式。用户可在浏览器中发起讨论、自定义模式与人数、从 57 人角色池中选择参与者、实时观看辩论逐轮流式推送，并在讨论结束后获得结构化总结。

### 1.2 非目标

- 不重写辩论引擎（`roundtable_autogen.py`）
- 不修改角色加载器（`persona_loader.py`）或模式加载器（`mode_loader.py`）
- 不实现用户认证系统
- 不实现多用户协作

---

## 2. 架构

### 2.1 整体架构

```
浏览器 (React 18 SPA)
  │
  ├── REST ──── FastAPI 后端
  │              ├── GET /api/modes
  │              ├── GET /api/personas
  │              ├── POST /api/sessions/preview
  │              ├── POST /api/sessions/start
  │              ├── GET /api/sessions
  │              └── GET /api/sessions/{id}
  │
  └── WebSocket ── WS /ws/discussion/{session_id}
                   ├── turn_start
                   ├── inner_thought
                   ├── spoken_response
                   ├── turn_end
                   ├── progress
                   ├── discussion_complete
                   └── error

核心桥接: session_manager.py
  load_mode() → select_personas() →
  run_debate_streaming() (callback 包装, 不改原有函数)
  → moderator_summarize() → generate_meeting_notes()
  → Obsidian write_to_vault()
```

### 2.2 技术选型

| 层 | 选型 | 理由 |
|----|------|------|
| 前端框架 | React 18 + TypeScript | 生态成熟，本项目无前端包袱 |
| 构建工具 | Vite | 构建快，React 默认搭配 |
| UI 组件 | shadcn/ui + Tailwind CSS | 轻量、可定制、无 vendor lock-in |
| 状态管理 | React Context + useReducer | 单页三阶段，不需要 Redux 级复杂度 |
| WebSocket | 原生 WebSocket API | 无额外依赖，协议简单 |
| 后端框架 | FastAPI + uvicorn | 异步原生支持 WebSocket，Python 生态匹配 |
| 辩论桥接 | ThreadPoolExecutor | 同步 AutoGen 代码跑在线程池，不阻塞 asyncio |
| 角色/模式加载 | 复用现有模块 | 不改 `persona_loader` / `mode_loader`，只读调用 |

---

## 3. 页面设计

### 3.1 单页三阶段模型

无需路由，三个阶段自然过渡：

- **阶段一（议题 & 配置）**：输入议题、选择模式、人数、轮数
- **阶段二（角色确认）**：查看系统自动推荐的角色（含匹配分），支持从角色池替换
- **阶段三（实时讨论 + 总结）**：逐轮观看发言，讨论结束后查看 Markdown 渲染的总结

### 3.2 阶段一：议题 & 配置

```
议题：  [______________________AI 会让人类失去创造力吗？_______] [清空]

模式：  [辩论]  [头脑风暴]  [危机推演]  [务虚]  [访谈]  [读书]
                       ^ 当前选中高亮

人数：  ○ 3   ● 4   ○ 5   ○ 6          (来自 mode 的 min/max_participants)

轮数：  1 ──●── 3 ──── 5 ──── 8        范围: 1-8，默认值来自模式配置

预计发言数：4 人 × 3 轮 = 12 轮发言
预计耗时：约 2-3 分钟

议题背景（可选）：
  ┌───────────────────────────────────────────┐
  │ 粘贴文章/材料作为讨论素材...                │
  └───────────────────────────────────────────┘

                         [⚡ 开始自动匹配角色]
```

### 3.3 阶段二：角色确认

```
系统推荐（4人）：
  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
  │ 🎭 洛可  │ │ 🎭 零号  │ │ 🎭 未央  │ │ 🎭 夏天  │
  │ 对齐先知  │ │ 绝对怀疑 │ │ 词语猎人  │ │ 零准备者  │
  │ 匹配度 92 │ │ 匹配度 87 │ │ 匹配度 83 │ │ 匹配度 79 │
  │   [✕]    │ │   [✕]    │ │   [✕]    │ │   [✕]    │
  └──────────┘ └──────────┘ └──────────┘ └──────────┘

  [🔄 重新匹配]  [+] 从角色池替换

角色池抽屉（点击[+]展开）：
  🔍 搜索角色…              生态位过滤: [全部 ▼]
  ┌────┐ ┌────┐ ┌────┐
  │蜂后│ │渡鸦│ │陈述│ ...
  └────┘ └────┘ └────┘
  点击角色 → 替换当前选中的推荐人

                         [🎬 开始讨论]
```

**行为**：
- 角色卡片点击切换选中状态（高亮边框指示"将被替换的人"）
- 再从角色池点击 → 替换选中位置
- "重新匹配"发起新的 `POST /api/sessions/preview`
- "开始讨论"发起 `POST /api/sessions/start`，获得 `session_id` 后建立 WebSocket

### 3.4 阶段三：实时讨论

```
主题：AI 会让人类失去创造力吗？          头脑风暴 · 第 3/5 轮
┌──────────────────────────────────────────────────────────┐
│                                                           │
│  🎭 洛可 · 对齐先知                        [第 3 轮发言] │
│  ┌─────────────────────────────────────────────────────┐ │
│  │ "创造力的定义本质上是人类中心主义的。如果AI产出     │ │
│  │  的文本在双盲测试中被评为比人类作品'更有创意'，    │ │
│  │  那拒绝承认它是创造力——这是偏见，不是论证。"      │ │
│  └─────────────────────────────────────────────────────┘ │
│  🧠 内心活动（点击展开/折叠）                             │
│                                                           │
│  ─────────────────────────────────────────────────────  │
│                                                           │
│  🎭 零号 · 绝对怀疑论者                     [第 4 轮]    │
│  ┌─────────────────────────────────────────────────────┐ │
│  │ 正在生成… ⏳                                         │ │
│  └─────────────────────────────────────────────────────┘ │
│                                                           │
└──────────────────────────────────────────────────────────┘

████████████░░░░░░░░░░  已发言 9/20

[⏸ 暂停]  [⏹ 提前结束并生成总结]
```

**行为**：
- WebSocket 事件驱动渲染：`turn_start` → 创建发言卡片 → `spoken_response` 追加 → `turn_end` 关闭
- 内心活动默认折叠，点击展开
- 底部始终显示进度条
- 暂停：当前发言完成后阻塞，标签变为 `▶ 继续`
- 提前结束：发送 `stop` 事件，后端截断并生成总结

### 3.5 总结弹层

```
✅ 讨论完成 · 5 轮 · 20 次发言

┌──────────────────────────────────────────────────────┐
│  # 头脑风暴记录：AI会让人类失去创造力吗？             │
│                                                       │
│  **日期**：2026-07-31 14:30                           │
│  **参会角色**：洛可、零号、未央、夏天                  │
│                                                       │
│  ## 1. 点子聚类与交叉连接                             │
│  - 最有潜力方向：AI不会消灭创造力，但…               │
│  …（完整 Markdown 渲染）                              │
└──────────────────────────────────────────────────────┘

[📋 复制全文]  [📡 已写入 Obsidian]  [🔄 新讨论]
```

---

## 4. 后端设计

### 4.1 文件结构

```
TT-Talk/
├── server/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, CORS, 路由注册
│   ├── routes/
│   │   ├── modes.py         # GET /api/modes
│   │   ├── personas.py      # GET /api/personas
│   │   └── sessions.py      # POST sessions/preview|start, GET sessions
│   ├── ws/
│   │   └── discussion.py    # WS /ws/discussion/{session_id}
│   ├── session_manager.py   # 会话生命周期, 线程池管理
│   └── debate_streaming.py  # run_debate_streaming() — callback 包装
├── roundtable_autogen.py    # 不改
├── persona_loader.py        # 不改
├── mode_loader.py           # 不改
└── summarizer.py            # 不改
```

### 4.2 session_manager.py — 核心桥接

会话状态机: `created → previewed → running → paused → running → completed`

**关键方法**：
- `create_session(topic, mode_id, k, persona_ids, rounds, material_text?) → session_id`
- `run_session(session_id, websocket)` — 线程池执行 `run_debate_streaming()`，通过 callback 推送事件
- `pause_session(session_id)` / `resume_session(session_id)` — 控制 `asyncio.Event`
- `stop_session(session_id)` — 设置停止标志，当前发言完成后截断

### 4.3 debate_streaming.py — 流式包装

不修改 `run_debate_autogen`，新增包装函数在 AutoGen GroupChat 消息循环中通过回调注入事件推送。每拿到一条 AssistantAgent 消息即：

1. 解析 `spoken_response`、`inner_thought`、`emotion`
2. 调用 callback 依次推送 `turn_start`、`inner_thought`、`spoken_response`、`turn_end`
3. 检查 stop/pause 事件标志

---

## 5. WebSocket 协议

### 5.1 服务端 → 客户端事件

| 事件 | 数据字段 | 触发时机 |
|------|---------|---------|
| `turn_start` | `turn`, `speaker`, `avatar_title`, `round_current`, `round_total` | 每轮发言开始 |
| `inner_thought` | `turn`, `speaker`, `thought` | LLM 返回内心活动后 |
| `spoken_response` | `turn`, `speaker`, `text` | LLM 返回发言文本后 |
| `turn_end` | `turn`, `speaker`, `action_tag`, `emotion: {valence, arousal, dominance}` | 发言结束 |
| `progress` | `turns_completed`, `turns_total`, `tokens_used` | 每轮结束 |
| `discussion_complete` | `summary: {...}`, `session_id` | 讨论结束，总结已生成 |
| `error` | `code`, `message` | 异常 |

### 5.2 客户端 → 服务端事件

| 事件 | 数据 | 行为 |
|------|------|------|
| `stop` | — | 截断当前轮，直接生成总结 |
| `pause` | — | 当前发言完成后暂停 |
| `resume` | — | 恢复 |

---

## 6. REST API

| 方法 | 路径 | 请求体 | 响应 |
|------|------|--------|------|
| `GET` | `/api/modes` | — | `[{mode_id, mode_name, description, min/max_participants, default_rounds}]` |
| `GET` | `/api/personas?niche=X` | — | `[{id, name, avatar_title, niche, domain_expertise}]` |
| `POST` | `/api/sessions/preview` | `{topic, mode_id, k, material_text?}` | `{personas: [{id, name, avatar_title, score}]}` |
| `POST` | `/api/sessions/start` | `{topic, mode_id, rounds, persona_ids, material_text?}` | `{session_id}` |
| `GET` | `/api/sessions` | — | `[{session_id, topic, mode_name, created_at, status, turns}]` |
| `GET` | `/api/sessions/{id}` | — | `{session_id, topic, …, log, summary}` |

### 6.1 模式默认轮数

所有模式轮数滑块统一范围 **1-8**。默认值：

| 模式 | 默认轮数 | 说明 |
|------|---------|------|
| 辩论 | 3 | 需要多轮展开攻防 |
| 头脑风暴 | 2 | 发散快，2 轮够用 |
| 危机推演 | 2 | 聚焦风险链，不宜过长 |
| 务虚 | 3 | 开放式探索，需要深度 |
| 访谈 | 2 | 问答节奏，短平快 |
| 读书 | 2 | 文本讨论，不宜发散 |

---

## 7. 角色池

- **总角色数**：57（含 2026-07-31 新增 6 个）
- **生态位**：31 个，全部覆盖
- **新增生态位**：Animal_Insect（蜂后、渡鸦）、Creative_Narrative（墨白、浮生）、Time_Micro（瞬、钟摆）
- 角色选择：LLM 语义匹配 (`select_personas`) + 用户手动替换 + 生态位过滤

---

## 8. 错误处理

| 错误场景 | 前端表现 | 后端行为 |
|---------|---------|---------|
| LLM API 超时/不可达 | Toast + "正在重试…" | 自动重试 1 次 |
| WebSocket 断开 | 遮罩 "连接已断开" + [重新连接] | 保留 session，重连后续传 |
| 角色匹配无结果 | "未找到匹配角色，请手动选择" | 降级为随机推荐 |
| moderator_summarize 失败 | 展示原始 log，提示失败 | 不阻塞 |
| Obsidian 写回失败 | 静默降级 | 仅日志记录 |

---

## 9. 启动与部署

开发模式：
```bash
# 后端
cd TT-Talk
uvicorn server.main:app --reload --port 8000

# 前端
cd TT-Talk/frontend
npm run dev
```

生产模式（单端口）：
```bash
cd TT-Talk/frontend && npm run build
cd TT-Talk && uvicorn server.main:app --host 0.0.0.0 --port 8000
```

---

## 10. 约束与风险

- **性能**：57 人角色池单次 `select_personas` 约 1 次 LLM API 调用；手动替换不触发额外 API
- **FinOps**：前端操作不消耗 token；预估单次 4 人 × 3 轮讨论约 6-8 次 API 调用
- **兼容性**：`run_debate_streaming()` 通过回调注入，不修改 `run_debate_autogen`，CLI 模式不受影响
- **浏览器**：Chrome/Firefox/Safari 最近 2 个主版本；移动端不在 v1 范围
