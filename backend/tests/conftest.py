"""Shared pytest fixtures for isolated EVALS-Studio backend API tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from git import Repo as GitRepo
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Path], None, None]:
    """Provide an isolated SQLite DB, workspace root, and skills dir per test."""
    db_file = tmp_path / "test_evals.db"
    ws_dir = tmp_path / "workspaces"
    skills_dir = tmp_path / ".skills"
    ws_dir.mkdir(parents=True, exist_ok=True)
    skills_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "workspaces_dir", ws_dir)
    monkeypatch.setattr(settings, "default_report_dir", ws_dir / "reports")
    monkeypatch.setattr(settings, "skills_dir", skills_dir)
    monkeypatch.setattr(settings, "deepseek_api_key", "")

    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    yield {"tmp": tmp_path, "workspaces": ws_dir, "skills": skills_dir}
    app.dependency_overrides.clear()
    test_engine.dispose()


@pytest.fixture()
def client(isolated_env: dict[str, Path]) -> TestClient:
    """Return a FastAPI TestClient wired to the isolated test DB."""
    return TestClient(app)


@pytest.fixture()
def sample_local_git_repo(tmp_path: Path) -> Path:
    """Create a real local Git repository with two branches and two commits."""
    repo_dir = tmp_path / "sample_repo"
    repo_dir.mkdir()
    repo = GitRepo.init(str(repo_dir))
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "tester")
        cw.set_value("user", "email", "tester@evals.local")

    f1 = repo_dir / "service.py"
    f1.write_text("def deduct(balance: int, amount: int) -> int:\n    return balance - amount\n", encoding="utf-8")
    repo.index.add(["service.py"])
    repo.index.commit("feat: initial order service")

    # Ensure main branch exists and create a feature branch with a second commit
    repo.git.branch("-M", "main")
    repo.git.checkout("-b", "feat/guard")
    f1.write_text(
        "def deduct(balance: int, amount: int) -> int:\n"
        "    if amount > balance:\n"
        "        raise ValueError('insufficient balance')\n"
        "    return balance - amount\n",
        encoding="utf-8",
    )
    repo.index.add(["service.py"])
    repo.index.commit("fix(pay): guard negative balance")
    repo.close()
    return repo_dir
