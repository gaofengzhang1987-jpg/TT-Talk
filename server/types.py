# server/types.py
from typing import TypedDict, Literal, List, Optional

SessionStatus = Literal["created", "previewed", "running", "paused", "completed", "error"]

class PreviewResponsePersona(TypedDict):
    id: str
    name: str
    avatar_title: str
    niche: str
    score: float

class PreviewRequest(TypedDict):
    topic: str
    mode_id: str
    k: int
    material_text: str

class PreviewResponse(TypedDict):
    personas: List[PreviewResponsePersona]

class StartRequest(TypedDict):
    topic: str
    mode_id: str
    rounds: int
    persona_ids: List[str]
    material_text: str

class StartResponse(TypedDict):
    session_id: str
