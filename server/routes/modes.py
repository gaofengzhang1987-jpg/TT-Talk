from fastapi import APIRouter
from mode_loader import load_mode, list_modes

router = APIRouter()

DEFAULT_ROUNDS = {
    "debate": 3, "brainstorm": 2, "crisis": 2,
    "visionary": 3, "interview": 2, "bookclub": 2,
}

@router.get("/modes")
async def get_modes():
    configs = list_modes()  # returns List[ModeConfig]
    result = []
    for cfg in configs:
        result.append({
            "mode_id": cfg.mode_id,
            "mode_name": cfg.mode_name,
            "description": cfg.description,
            "min_participants": cfg.min_participants,
            "max_participants": cfg.max_participants,
            "default_rounds": DEFAULT_ROUNDS.get(cfg.mode_id, 2),
        })
    return result
