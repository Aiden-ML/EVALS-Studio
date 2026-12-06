import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .core.orchestrator import recover_orphaned_running_tasks
from .database import Base, SessionLocal, engine, ensure_sqlite_migrations
from .routers import agent, archive, bootstrap, capabilities, conversations, models, repos, tasks, templates
from .seed import seed_initial_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_migrations(engine)
    db = SessionLocal()
    try:
        recover_orphaned_running_tasks(db)
        await seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)


@app.middleware("http")
async def optional_api_token_guard(request: Request, call_next):
    """Enforce constant-time Bearer / X-API-Key auth on /api/* when settings.api_token is configured."""
    expected = settings.api_token.strip()
    path = request.url.path
    if expected and path.startswith("/api/") and path != "/api/health" and request.method != "OPTIONS":
        auth_header = request.headers.get("authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        provided = bearer or request.headers.get("x-api-key", "").strip() or request.query_params.get("token", "").strip()
        if not provided or not hmac.compare_digest(provided, expected):
            return JSONResponse(status_code=401, content={"detail": "未授权访问：缺少或无效的 API Token"})
    return await call_next(request)

app.include_router(bootstrap.router)
app.include_router(capabilities.router)
app.include_router(tasks.router)
app.include_router(agent.router)
app.include_router(repos.router)
app.include_router(models.router)
app.include_router(templates.router)
app.include_router(conversations.router)
app.include_router(archive.router)
