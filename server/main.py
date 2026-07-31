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

from server.routes import modes, personas, sessions
app.include_router(modes.router, prefix="/api")
app.include_router(personas.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
from server.ws import discussion
app.include_router(discussion.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
