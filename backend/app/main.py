from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(bootstrap.router)
app.include_router(capabilities.router)
app.include_router(tasks.router)
app.include_router(agent.router)
app.include_router(repos.router)
app.include_router(models.router)
app.include_router(templates.router)
app.include_router(conversations.router)
app.include_router(archive.router)
