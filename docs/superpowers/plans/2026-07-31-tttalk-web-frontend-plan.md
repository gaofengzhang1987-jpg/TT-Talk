# TT-Talk Web 前端 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 TT-Talk 构建完整的 Web 操作界面：FastAPI 后端桥接现有辩论引擎，React 前端实现议题配置、角色选择、实时讨论和总结展示。

**Architecture:** FastAPI 提供 REST API + WebSocket，通过 session_manager.py 管理会话生命周期，debate_streaming.py 以回调注入方式包装现有 run_debate_autogen 实现流式推送。React 单页三阶段 UI（配置 → 角色确认 → 实时讨论 + 总结）。

**Tech Stack:** Python 3.11+, FastAPI + uvicorn, asyncio, ThreadPoolExecutor; React 18 + TypeScript, Vite, shadcn/ui + Tailwind CSS, react-markdown

## Global Constraints

- 不修改 roundtable_autogen.py、persona_loader.py、mode_loader.py、summarizer.py、obsidian_client.py、data_models.py 核心模块
- 新增代码全部在 server/ 和 frontend/ 目录下
- 测试放在 tests/server/ 下
- WebSocket 协议严格遵循设计文件的 7 种服务端事件 + 3 种客户端指令
- 轮数范围 1-8，各模式默认值：辩论 3/头脑风暴 2/危机推演 2/务虚 3/访谈 2/读书 2
- 角色池使用 load_all_personas('Vault') 返回的 57 人（31 生态位）
- DeepSeek API via instructor Mode.JSON（不支持 json_schema response_format）
- FinOps：文本改动验证用 python3 -c 直接调用函数，禁止跑完整辩论

---

## 文件结构

```
TT-Talk/
├── server/                          # 新建
│   ├── __init__.py
│   ├── main.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── modes.py
│   │   ├── personas.py
│   │   └── sessions.py
│   ├── ws/
│   │   ├── __init__.py
│   │   └── discussion.py
│   ├── session_manager.py
│   ├── debate_streaming.py
│   └── types.py
├── frontend/                        # 新建
│   ├── package.json, vite.config.ts, tsconfig.json, tailwind.config.ts
│   ├── postcss.config.js, index.html
│   └── src/
│       ├── main.tsx, App.tsx
│       ├── context/SessionContext.tsx
│       ├── hooks/useWebSocket.ts, useApi.ts
│       ├── components/
│       │   ├── Stage1Config.tsx, Stage2Persona.tsx, Stage3Discussion.tsx
│       │   ├── SummaryModal.tsx, PersonaCard.tsx, PersonaPoolDrawer.tsx
│       │   ├── ModeSelector.tsx, RoundSlider.tsx, DiscussionBubble.tsx
│       └── lib/types.ts
├── tests/
│   └── server/                       # 新建
│       ├── test_routes_modes.py, test_routes_personas.py
│       ├── test_routes_sessions.py, test_session_manager.py
│       ├── test_debate_streaming.py, test_ws_discussion.py
```

---

### Task 1: 后端骨架 — FastAPI app + 类型定义

**Files:**
- Create: server/__init__.py, server/types.py, server/main.py

**Interfaces:**
- Produces: SessionStatus(Literal), SessionRecord, PreviewRequest/Response, StartRequest/Response
- Produces: FastAPI app 对象，含 CORS 和 health endpoint

- [ ] **Step 1: 创建 server/types.py**

```python
# server/types.py
from typing import TypedDict, Literal, List, Optional

SessionStatus = Literal["created", "previewed", "running", "paused", "completed", "error"]

class PreviewResponsePersona(TypedDict):
    id: str
    name: str
    avatar_title: str
    niche: str
    score: float

class PreviewResponse(TypedDict):
    personas: List[PreviewResponsePersona]

class StartResponse(TypedDict):
    session_id: str
```

- [ ] **Step 2: 创建 server/main.py**

```python
# server/main.py
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="TT-Talk API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 后续任务注册路由时打开注释：
# from server.routes import modes, personas, sessions
# app.include_router(modes.router, prefix="/api")
# app.include_router(personas.router, prefix="/api")
# app.include_router(sessions.router, prefix="/api")
# from server.ws import discussion
# app.include_router(discussion.router)

@app.get("/api/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 3: 验证**

```bash
uvicorn server.main:app --port 8000 &
sleep 2 && curl http://localhost:8000/api/health
# {"status":"ok"}
kill %1
```

- [ ] **Step 4: Commit**

```bash
git add server/ && git commit -m "feat(server): FastAPI 骨架 + 类型定义"
```

---

### Task 2: REST — GET /api/modes + /api/personas

**Files:**
- Create: server/routes/__init__.py, server/routes/modes.py, server/routes/personas.py
- Modify: server/main.py（注册路由）
- Create: tests/server/test_routes_modes.py, tests/server/test_routes_personas.py

**Interfaces:**
- GET /api/modes → [{mode_id, mode_name, description, min_participants, max_participants, default_rounds}]
- GET /api/personas?niche=X → [{id, name, avatar_title, niche, domain_expertise}]

- [ ] **Step 1: server/routes/modes.py**

```python
from fastapi import APIRouter
from mode_loader import load_mode, list_modes

router = APIRouter()

DEFAULT_ROUNDS = {
    "debate": 3, "brainstorm": 2, "crisis": 2,
    "visionary": 3, "interview": 2, "bookclub": 2,
}

@router.get("/modes")
async def get_modes():
    result = []
    for mid in list_modes():
        cfg = load_mode(mid)
        if cfg is None:
            continue
        result.append({
            "mode_id": cfg.mode_id,
            "mode_name": cfg.mode_name,
            "description": cfg.description,
            "min_participants": cfg.min_participants,
            "max_participants": cfg.max_participants,
            "default_rounds": DEFAULT_ROUNDS.get(mid, 2),
        })
    return result
```

- [ ] **Step 2: server/routes/personas.py**

```python
import os
from fastapi import APIRouter, Query
from typing import Optional
from persona_loader import load_all_personas

router = APIRouter()
VAULT_ROOT = os.path.join(os.path.dirname(__file__), '..', '..', 'Vault')

@router.get("/personas")
async def get_personas(niche: Optional[str] = Query(None)):
    personas = load_all_personas(VAULT_ROOT)
    result = []
    for p in personas:
        ks = p.raw.get("knowledge_sources", {})
        p_niche = ks.get("primary_domain", "") if isinstance(ks, dict) else ""
        if niche and p_niche != niche:
            continue
        result.append({
            "id": p.id, "name": p.name, "avatar_title": p.avatar_title,
            "niche": p_niche, "domain_expertise": p.domain_expertise,
        })
    return result
```

- [ ] **Step 3: 更新 server/main.py 注册路由，验证**

```bash
python3 -m pytest tests/server/test_routes_modes.py tests/server/test_routes_personas.py -v
# Expected: 3 passed
```

- [ ] **Step 4: Commit**

---

### Task 3: session_manager.py — 会话生命周期

**Files:**
- Create: server/session_manager.py
- Create: tests/server/test_session_manager.py

**Interfaces:**
- create_session(topic, mode_id, rounds, persona_ids, material_text) → str
- get_session(sid) → Optional[SessionRecord], list_sessions(), update_session_status(), set_session_summary(), append_session_log()

- [ ] **Step 1: 实现 session_manager.py** — 内存 Dict 存储，SessionRecord 类含所有字段

- [ ] **Step 2: 实现测试** — 创建/读取/列表/状态更新/log 追加/总结设置

- [ ] **Step 3: 验证**

```bash
python3 -m pytest tests/server/test_session_manager.py -v
# Expected: 5 passed
```

- [ ] **Step 4: Commit**

---

### Task 4: REST — POST /api/sessions/preview + start + GET sessions

**Files:**
- Create: server/routes/sessions.py
- Modify: server/main.py
- Create: tests/server/test_routes_sessions.py

- [ ] **Step 1: 实现 sessions.py** — preview（调用 select_personas）、start（创建 session）、list、detail

- [ ] **Step 2: 实现测试** — preview 返回角色、start 创建 session、invalid rounds 报错、list 返回数组

- [ ] **Step 3: 验证**

```bash
python3 -m pytest tests/server/test_routes_sessions.py -v
# Expected: 4 passed (preview 需要 LLM API ~2-3 秒)
```

- [ ] **Step 4: Commit**

---

### Task 5: debate_streaming.py — 流式包装

**Files:**
- Create: server/debate_streaming.py
- Create: tests/server/test_debate_streaming.py

**策略：** 调用 run_debate_autogen() 获取完整 log，遍历 log 条目模拟流式推送 7 种 WebSocket 事件，支持 stop/pause 控制。不修改现有辩论引擎。

- [ ] **Step 1: 实现 run_debate_streaming()** — thread pool 执行 + 遍历 log + callback 推送

- [ ] **Step 2: 实现测试** — 1 轮辩论验证所有事件类型

- [ ] **Step 3: 验证**

```bash
python3 -m pytest tests/server/test_debate_streaming.py -v -s
# Expected: 1 passed (~30-60 秒，需 LLM API)
```

- [ ] **Step 4: Commit**

---

### Task 6: WebSocket — /ws/discussion/{session_id}

**Files:**
- Create: server/ws/__init__.py, server/ws/discussion.py
- Modify: server/main.py

- [ ] **Step 1: 实现 WebSocket handler** — accept → 配置推送 → run_debate_streaming → moderator_summarize → generate_meeting_notes → discussion_complete
- [ ] **Step 2: 实现客户端指令监听** — stop/pause/resume
- [ ] **Step 3: Commit**

---

### Task 7: 前端骨架 — Vite + React + shadcn/ui

**Files:** frontend/ 全部脚手架文件

- [ ] **Step 1: npm create vite@latest frontend -- --template react-ts**
- [ ] **Step 2: 安装 shadcn/ui + Tailwind + lucide-react + react-markdown**
- [ ] **Step 3: 创建 SessionContext.tsx（useReducer）、lib/types.ts**
- [ ] **Step 4: npm run dev 验证空白页面无报错**
- [ ] **Step 5: Commit**

---

### Task 8: 前端 — 阶段一：议题 & 配置

**Files:**
- Create: components/Stage1Config.tsx, ModeSelector.tsx, RoundSlider.tsx, hooks/useApi.ts

- [ ] **Step 1: useApi.ts** — fetch 封装 modes/personas/sessions
- [ ] **Step 2: ModeSelector.tsx** — 6 模式按钮，API 加载，选中高亮
- [ ] **Step 3: RoundSlider.tsx** — shadcn/ui Slider 1-8，默认值来自模式
- [ ] **Step 4: Stage1Config.tsx** — 整合议题/模式/人数/轮数/背景材料
- [ ] **Step 5: 验证** — 切换模式时轮数滑块默认值变化
- [ ] **Step 6: Commit**

---

### Task 9: 前端 — 阶段二：角色确认 + 角色池

**Files:**
- Create: components/Stage2Persona.tsx, PersonaCard.tsx, PersonaPoolDrawer.tsx

- [ ] **Step 1: PersonaCard.tsx** — 角色卡片（名称/称号/分数/移除按钮）
- [ ] **Step 2: PersonaPoolDrawer.tsx** — Sheet 侧边抽屉（生态位过滤 + 搜索 + 角色网格）
- [ ] **Step 3: Stage2Persona.tsx** — 推荐展示/重新匹配/替换逻辑/开始讨论
- [ ] **Step 4: Commit**

---

### Task 10: 前端 — 阶段三：实时讨论 + 总结

**Files:**
- Create: hooks/useWebSocket.ts, components/Stage3Discussion.tsx, DiscussionBubble.tsx, SummaryModal.tsx

- [ ] **Step 1: useWebSocket.ts** — 连接/事件分发/重连逻辑
- [ ] **Step 2: DiscussionBubble.tsx** — 发言气泡（头像/称号/文本/内心活动折叠）
- [ ] **Step 3: Stage3Discussion.tsx** — 发言列表 + 进度条 + 暂停/停止按钮
- [ ] **Step 4: SummaryModal.tsx** — react-markdown 渲染 + 复制 + 新讨论
- [ ] **Step 5: Commit**

---

### Task 11: 全链路集成 + 回归测试

- [ ] **Step 1: Vite proxy** — /api 和 /ws 代理到 localhost:8000
- [ ] **Step 2: 端到端手工测试** — 完整流程走通
- [ ] **Step 3: 全量测试回归**

```bash
python3 -m pytest tests/ -q --ignore=tests/server/test_debate_streaming.py
# Expected: ~115 passed
```

- [ ] **Step 4: Commit**

---

### Task 12: 错误处理 & 边界情况

- [ ] **Step 1: WebSocket 断开重连** — 遮罩 + 重连按钮
- [ ] **Step 2: LLM 超时** — Toast 重试提示 + 后端重试 1 次
- [ ] **Step 3: 角色匹配无结果降级** — 随机推荐
- [ ] **Step 4: 总结生成失败降级** — 展示原始 log
- [ ] **Step 5: Commit**
