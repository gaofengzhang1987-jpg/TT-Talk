from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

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
app.include_router(discussion.router, prefix="/ws")


@app.get("/api/health")
async def health():
    return {"status": "ok"}

# 生产环境: 前端构建产物的静态文件托管
_frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
