# Spec: 硅基纸片人圆桌讨论系统 V2

**最后更新:** 2026-07-28 | 基于 V2 反向规格化

## Objective

多 AI 角色圆桌辩论系统。13 固定角色 + 客座专家，AutoGen SelectorGroupChat 编排，DeepSeek 驱动，Obsidian Vault 持久化。

## Tech Stack

DeepSeek (deepseek-chat) · AutoGen 0.7.5 · instructor (Mode.JSON) · Pydantic v2 · scikit-learn TF-IDF · Obsidian YAML · pytest 9.1.1 · Python 3.12.4

## Commands

```bash
python roundtable_autogen.py "议题" -r 3              # 辩论
python sync_knowledge.py -s "02_Concepts_B/xxx.md" --auto -n  # 知识分发
python character_audit.py 沈清源                       # 角色审计
python -m pytest tests/ -v                             # 84 tests
```

## Architecture

每轮发言: PAD衰减 → TF-IDF检索 → 知识边界评估 → 子意识检测 → 行为协调仲裁 → System Prompt 组装

场次结束: Reflection(LLM) → 认知反思.md + 新知.md + 偏见状态.md + 兴趣入口.md + YAML growth_log

## Character Pool (14人)

13 固定角色 + 客座专家。每角色: 5维矩阵 + OCEAN + 认知局限 + 辩论策略 + 兴趣域 + Knowledge 目录。

## Testing: 84 tests, 6 modules

## Known Gaps

1. 辩论评估加载失败时降级（不影响主流程）
2. Token 预算无上限
3. 无辩论中断恢复（API超时丢失整场）
4. 无角色私聊/1v1模式
5. 每场独立，议题间无关联
