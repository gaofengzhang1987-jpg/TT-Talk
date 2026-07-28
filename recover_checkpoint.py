#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
recover_checkpoint — 从断点文件恢复部分结果
=============================================
用法: python recover_checkpoint.py <session_id>

断点文件包含: 已完成的所有发言轮次 + 元数据。
恢复操作:
  1. 生成部分会议笔记（基于已有发言）
  2. 可选: 重新运行完整辩论（需重新指定议题）
"""

import argparse, json, os, sys
from datetime import datetime

VAULT_ROOT = os.path.join(os.path.dirname(__file__), "Vault")

def main():
    parser = argparse.ArgumentParser(description="从断点恢复辩论")
    parser.add_argument("session_id")
    parser.add_argument("--delete", action="store_true", help="恢复后删除断点文件")
    args = parser.parse_args()

    ckpt_dir = os.path.join(VAULT_ROOT, "03_Checkpoints")
    ckpt_path = os.path.join(ckpt_dir, f"{args.session_id}.json")

    if not os.path.exists(ckpt_path):
        print(f"❌ 断点文件不存在: {ckpt_path}")
        sys.exit(1)

    with open(ckpt_path, "r", encoding="utf-8") as f:
        cdata = json.load(f)

    log = cdata.get("log", [])
    topic = cdata.get("topic", "未知议题")
    persona_names = cdata.get("personas", [])
    turns = cdata.get("turns_completed", 0)

    print(f"\n📋 断点文件: {args.session_id}")
    print(f"   议题: {topic}")
    print(f"   角色: {', '.join(persona_names)}")
    print(f"   已完成: {turns} 轮")
    print(f"   状态: {cdata.get('status', 'unknown')}\n")

    if not log:
        print("⚠ 断点文件无发言数据")
        return

    # 生成恢复笔记
    session_dir = os.path.join(VAULT_ROOT, "02_Active_Sessions",
                               f"{args.session_id}_恢复_{topic[:20]}")
    os.makedirs(session_dir, exist_ok=True)

    convo_lines = []
    for entry in log:
        convo_lines.append(
            f"[#{entry.get('turn', '?')}] {entry.get('speaker', '?')}"
            f"{entry.get('action_tag', '')}: {entry.get('spoken_response', '')[:200]}"
        )

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    notes = f"""# ［断点恢复］主题：{topic}

**恢复时间**：{timestamp}  |  **原始角色**：{', '.join(persona_names)}

> ⚠ 此记录由断点恢复生成。辩论在 {turns} 轮后中断，以下为已完成发言。

---

## 已完成的发言记录

{chr(10).join(convo_lines)}

---

*由断点恢复脚本生成 · 原始辩论未正常结束*
"""
    md_path = os.path.join(session_dir, "Meeting_Notes.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(notes)

    # 保存 JSON 日志
    log_path = os.path.join(session_dir, "debate_log.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)

    print(f"✅ 恢复笔记: {md_path}")
    print(f"✅ 发言日志: {log_path}")

    if args.delete:
        os.remove(ckpt_path)
        print(f"🗑 断点文件已删除")

    print(f"\n💡 如需完成辩论，请重新运行: python roundtable_autogen.py \"{topic}\"\n")

if __name__ == "__main__":
    main()
