# AGENTS.md — TT-Talk 项目 Agent 行为规范

> 最后更新: 2026-07-28

## 1. FinOps: 调试方法优先级

**问题：** Q4 调试时，验证 `generate_meeting_notes()` 的字符串格式化修改，却跑了 3 次完整辩论（每次 ~12 次 API 调用、~46,500 tokens），浪费了约 140,000 tokens。

**规则：**

| 改动类型 | 验证方法 | API 消耗 |
|---------|---------|---------|
| **纯文本/格式化/展示层**（会议笔记标签、打印输出、Markdown 模板） | 单元测试或 `python3 -c "..."` 直接调用函数 | 0 |
| **System Prompt 模板**（模式规则、策略库文本） | `python3 -c` 调用 `persona.system_prompt(mode_config=cfg)` 检查输出 | 0 |
| **选人逻辑**（selector、ecological_diversity） | `python3 -c` 调用 `select_personas(...)` 检查返回的角色列表 | 1 次 API |
| **辩论编排/行为协调/PAD**（核心辩论循环内逻辑） | `-r 1` 最简辩论（1 轮 × 3 人） | ~4 次 API |
| **完整端到端回归** | `-r 2` | ~12 次 API |

**禁止：** 为验证文本格式化改动而运行完整辩论。

**正确做法示例：**
```bash
# × 错误：为了验证会议笔记标题改了没有，跑完整辩论
python roundtable_autogen.py "议题" --mode brainstorm -r 2

# √ 正确：直接调用函数检查输出
python3 -c "
from roundtable_autogen import generate_meeting_notes, ModeratorOutput
from mode_loader import load_mode
mo = ModeratorOutput(max_consensus='test', core_clashes=[], emergent_insights=[], golden_quotes=[], actionable_items=[])
result = generate_meeting_notes('test topic', [], [], mo, '/tmp', mode_config=load_mode('brainstorm'))
print(result[:500])
"
```

## 2. 大规模脚本运行规范

> 继承自通用 AGENTS.md 规范

- 进度写文件，不依赖 PTY 输出
- 代码写独立 `.py` 文件，不内联到 heredoc
- macOS 禁止 `multiprocessing.Pool`，改用 `nohup` 独立进程
- 先跑 5% 样本预验证，再全量
- 支持幂等续跑（检查已有输出跳过）

## 3. 设计文件约束

- 修改阈值/权重必须同步更新 `docs/` 下的设计文件
- 新增配置标注日期
- 删除配置标注 `[已废弃 YYYY-MM-DD]`

## 4. 角色文件约束

- 不直接修改 `Vault/01_Persona_Pool/*.md` 的角色卡 YAML，除非用户明确要求
- 修复 YAML 格式错误时，优先用脚本批量处理而非手动编辑
- 新增角色必须经过 YAML 加载验证（`load_all_personas` 无警告）

## 5. 测试先行

- `python3 -m pytest tests/ -q` 必须在每次代码改动后运行
- 82/84 是基线（2 个失败是预存问题，非本次引入）
- 新功能必须伴随测试

## 6. CodeGraph 必须先行启动（2026-07-29 新增）

> 2026-07-28 踩坑：grill-me 设计审查线程消耗 325.6M tokens（109 轮），
> 全程零 CodeGraph 调用，同一个文件被 grep/read 重复加载 4-5 次。
> TT-Talk 已有 `.codegraph/` 索引但 daemon 未运行。

**原则：任何涉及代码阅读/设计审查/重构的 Codex 会话，Agent 首轮必须确认 CodeGraph 可用。**

- 会话开始时 Agent 运行 `codegraph status` 确认索引状态（`✓ Index is up to date`）
- CodeGraph daemon 懒加载——运行 `codegraph explore` 时自动拉起，无需显式启动
- `codegraph daemon` 命令仅用于停止已有 daemon（交互式 TUI），不是启动命令
- 纯创意类任务（生成角色卡、写会议脚本、不涉及代码文件）可跳过
- 永远优先使用 `codegraph_explore` 而非 grep + read 组合
- Shell 回退：`codegraph explore "<query>"`（MCP tool 不可用时）

```
✅ codegraph_explore "roundtable_autogen.py moderator_summarize" → 1 次调用
❌ rg moderator_summarize → read roundtable_autogen.py → read config.py → ...
```

## 7. 长设计审查线程拆分规则（2026-07-29 新增）

> grill-me / SDD 设计审查等深度代码审计，单线程 109 轮消耗 325.6M tokens，
> 其中后半段因上下文膨胀导致每轮输入 tokens 远超前半段。

**阈值**：
- **50 turns 或 100M tokens**（以先到者为准）→ Agent 必须在响应末尾提议：
  > "当前线程已达设计审查承载上限。建议开新线程聚焦以下未覆盖模块：[列出]"
- 拆分原则：按代码模块/设计文档章节分线程，每个 ≤ 3 个模块
- 拆分后新线程重新加载 CodeGraph 上下文，避免累积膨胀

## 8. 开发服务器启动规范（2026-07-31 新增）

> 2026-07-31 踩坑：TT-Talk Web 前端启动测试反复失败，两个问题叠加：
> 1) 用 `&` 后台启动的 uvicorn/vite 在 exec_command 退出时被 SIGHUP 杀死
> 2) ClashX 系统代理（127.0.0.1:7890）拦截浏览器对 localhost 的请求

**启动长期运行服务器的方法**：

- 使用 `subprocess.Popen(..., start_new_session=True)` 启动，写入 tmp 脚本执行
- 禁止用 `&` 或 `nohup` — exec_command 退出时 SIGHUP 整个进程组，进程会挂
- 禁止在 `exec_command` 中直接 `uvicorn ... &` — 同上，不可靠

**标准启动模板**：

```python
import subprocess, sys, time

backend = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"],
    cwd="/path/to/project",
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    start_new_session=True,
)

frontend = subprocess.Popen(
    ["npx", "vite", "--host", "0.0.0.0"],
    cwd="/path/to/project/frontend",
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    start_new_session=True,
)

time.sleep(3)  # 等待启动
```

**ClashX 代理冲突**：

- 中国网络环境中 ClashX Pro 系统代理会拦截浏览器对 `localhost` 的请求
- 用户浏览器使用 **`127.0.0.1`** 替代 `localhost`（绕过代理的 localhost 劫持）
- `open http://localhost:5173` 无效 — 改用 `open http://127.0.0.1:5173`
