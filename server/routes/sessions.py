import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from fastapi import APIRouter, HTTPException, Body
from typing import List, Optional
from server.session_manager import (
    create_session, get_session, list_sessions, update_session_status,
)
from persona_loader import load_all_personas
from persona_selector import select_personas
from mode_loader import load_mode

router = APIRouter()
VAULT_ROOT = os.path.join(os.path.dirname(__file__), '..', '..', 'Vault')

@router.post("/sessions/preview")
async def preview_session(
    topic: str = Body(...),
    mode_id: str = Body(...),
    k: int = Body(...),
    material_text: str = Body(""),
):
    mode_config = load_mode(mode_id)
    if mode_config is None:
        raise HTTPException(400, f"未知模式: {mode_id}")
    pool = load_all_personas(VAULT_ROOT)
    selected = select_personas(
        topic, pool, k=k,
        verbose=False, mode_config=mode_config,
    )
    personas_out = []
    for p in selected:
        ks = p.raw.get("knowledge_sources", {})
        niche = ks.get("primary_domain", "") if isinstance(ks, dict) else ""
        personas_out.append({
            "id": p.id, "name": p.name, "avatar_title": p.avatar_title,
            "niche": niche, "score": getattr(p, 'relevance_score', 0.0),
        })
    return {"personas": personas_out}

@router.post("/sessions/start")
async def start_session(
    topic: str = Body(...),
    mode_id: str = Body(...),
    rounds: int = Body(...),
    persona_ids: List[str] = Body(...),
    material_text: str = Body(""),
):
    mode_config = load_mode(mode_id)
    if mode_config is None:
        raise HTTPException(400, f"未知模式: {mode_id}")
    if rounds < 1 or rounds > 8:
        raise HTTPException(400, "轮数必须在 1-8 之间")
    sid = create_session(topic, mode_id, rounds, persona_ids, material_text)
    update_session_status(sid, "previewed")
    return {"session_id": sid}

@router.get("/sessions")
async def get_sessions():
    return list_sessions()

@router.get("/sessions/{session_id}")
async def get_session_detail(session_id: str):
    rec = get_session(session_id)
    if rec is None:
        raise HTTPException(404, "会话不存在")
    return {**rec.to_dict(), "log": rec.log, "summary": rec.summary}
