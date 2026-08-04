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
            "id": p.id, "name": p.name, "avatar_title": p.avatar_title, "age": p.raw.get("basic_profile", {}).get("age", "?") if isinstance(p.raw.get("basic_profile"), dict) else "?",
            "niche": p_niche, "domain_expertise": p.domain_expertise,
        })
    return result
