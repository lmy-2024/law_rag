"""FastAPI 入口：CORS、可选 API Token、路由注册。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.core.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings().ensure_dirs()
    init_db()
    yield


app = FastAPI(title=get_settings().app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def api_token_guard(request: Request, call_next):
    token = get_settings().api_token
    if token and request.url.path.startswith("/api") and request.url.path != "/api/health":
        if request.headers.get("X-API-Token") != token:
            return JSONResponse(status_code=401, content={"detail": "无效的 API Token"})
    return await call_next(request)


@app.get("/api/health")
def health():
    s = get_settings()
    return {"status": "ok", "app": s.app_name, "llm_provider": s.llm_provider,
            "embedding_provider": s.embedding_provider}


def register_routers() -> None:
    from app.api import analysis, assistant, cases, docs, knowledge

    app.include_router(knowledge.router, prefix="/api/knowledge", tags=["知识库"])
    app.include_router(cases.router, prefix="/api/cases", tags=["案件"])
    app.include_router(analysis.router, prefix="/api/analysis", tags=["案件分析"])
    app.include_router(docs.router, prefix="/api/docs", tags=["文书生成"])
    app.include_router(assistant.router, prefix="/api/assistant", tags=["调解助手"])


register_routers()