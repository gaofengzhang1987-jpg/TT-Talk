import uuid, time
from typing import Dict, Optional, List
from server.types import SessionStatus

class SessionRecord:
    def __init__(self, session_id: str, topic: str, mode_id: str,
                 rounds: int, persona_ids: list, material_text: str = ""):
        self.session_id = session_id
        self.topic = topic
        self.mode_id = mode_id
        self.rounds = rounds
        self.persona_ids = persona_ids
        self.material_text = material_text
        self.status: SessionStatus = "created"
        self.created_at = time.time()
        self.log: list = []
        self.summary: Optional[dict] = None
        self.turns_completed = 0

    def to_dict(self):
        return {
            "session_id": self.session_id,
            "topic": self.topic,
            "mode_id": self.mode_id,
            "rounds": self.rounds,
            "persona_ids": self.persona_ids,
            "status": self.status,
            "created_at": self.created_at,
            "turns_completed": self.turns_completed,
            "has_summary": self.summary is not None,
        }

_sessions: Dict[str, SessionRecord] = {}

def create_session(topic: str, mode_id: str, rounds: int,
                   persona_ids: list, material_text: str = "") -> str:
    sid = uuid.uuid4().hex[:12]
    _sessions[sid] = SessionRecord(sid, topic, mode_id, rounds, persona_ids, material_text)
    return sid

def get_session(session_id: str) -> Optional[SessionRecord]:
    return _sessions.get(session_id)

def list_sessions() -> List[dict]:
    return [s.to_dict() for s in sorted(
        _sessions.values(), key=lambda s: s.created_at, reverse=True
    )]

def update_session_status(session_id: str, status: SessionStatus):
    s = _sessions.get(session_id)
    if s:
        s.status = status

def set_session_summary(session_id: str, summary: dict):
    s = _sessions.get(session_id)
    if s:
        s.summary = summary

def append_session_log(session_id: str, entry: dict):
    s = _sessions.get(session_id)
    if s:
        s.log.append(entry)
        s.turns_completed += 1
