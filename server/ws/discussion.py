# server/ws/discussion.py
import asyncio, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from server.session_manager import (
    get_session, update_session_status, set_session_summary,
    append_session_log,
)
from server.debate_streaming import run_debate_streaming
from persona_loader import load_all_personas
from mode_loader import load_mode
from summarizer import moderator_summarize, generate_meeting_notes

router = APIRouter()
VAULT_ROOT = os.path.join(os.path.dirname(__file__), '..', '..', 'Vault')

@router.websocket("/discussion/{session_id}")
async def ws_discussion(ws: WebSocket, session_id: str):
    await ws.accept()
    rec = get_session(session_id)
    if rec is None:
        await ws.send_json({"event": "error", "code": "NOT_FOUND", "message": "session not found"})
        await ws.close()
        return

    update_session_status(session_id, "running")
    stop_event = asyncio.Event()
    pause_event = asyncio.Event()

    async def callback(event_type: str, payload: dict):
        try:
            await ws.send_json({"event": event_type, **payload})
        except Exception:
            stop_event.set()

    await ws.send_json({"event": "config", "topic": rec.topic, "mode_id": rec.mode_id,
                        "rounds": rec.rounds, "persona_ids": rec.persona_ids})

    pool = load_all_personas(VAULT_ROOT)
    personas = [p for p in pool if p.id in rec.persona_ids]
    mode_config = load_mode(rec.mode_id)

    async def run_debate():
        try:
            log = await run_debate_streaming(
                rec.topic, personas, rec.rounds, mode_config,
                callback, stop_event, pause_event, rec.material_text,
            )
            for entry in log:
                append_session_log(session_id, entry)

            try:
                summary = moderator_summarize(rec.topic, log, mode_config=mode_config)
                summary_dict = summary.model_dump()
                set_session_summary(session_id, summary_dict)
                generate_meeting_notes(
                    rec.topic, personas, log, summary_dict,
                    os.path.join(VAULT_ROOT, "02_Active_Sessions"),
                    mode_config=mode_config,
                )
            except Exception as e:
                summary_dict = {"error": str(e)}

            update_session_status(session_id, "completed")
            await ws.send_json({
                "event": "discussion_complete",
                "session_id": session_id,
                "summary": summary_dict,
            })
        except Exception as e:
            update_session_status(session_id, "error")
            await ws.send_json({"event": "error", "code": "DEBATE_FAILED", "message": str(e)})

    debate_task = asyncio.create_task(run_debate())

    async def listen_client():
        try:
            while True:
                msg = await ws.receive_text()
                data = json.loads(msg)
                cmd = data.get("command", "")
                if cmd == "stop":
                    stop_event.set()
                elif cmd == "pause":
                    pause_event.set()
                elif cmd == "resume":
                    pause_event.clear()
        except WebSocketDisconnect:
            stop_event.set()
        except Exception:
            pass

    listen_task = asyncio.create_task(listen_client())
    await debate_task
    listen_task.cancel()
    try:
        await ws.close()
    except Exception:
        pass
