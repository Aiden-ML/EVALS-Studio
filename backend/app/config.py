from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "EVALS-Studio Backend"
    host: str = "127.0.0.1"
    port: int = 8000
    # Optional API bearer token for non-localhost/team deployments (empty = local single-user mode)
    api_token: str = Field(
        default="",
        validation_alias=AliasChoices("EVALS_API_TOKEN", "API_TOKEN"),
    )
    enable_api_docs: bool = Field(
        default=True,
        validation_alias=AliasChoices("EVALS_ENABLE_API_DOCS", "ENABLE_API_DOCS"),
    )
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]
    max_upload_bytes: int = 20 * 1024 * 1024  # 20 MB upload guard

    data_dir: Path = BACKEND_ROOT / "data"
    workspaces_dir: Path = BACKEND_ROOT / "workspaces"
    default_report_dir: Path = BACKEND_ROOT / "workspaces" / "reports"
    skills_dir: Path = PROJECT_ROOT / ".skills"

    # Optional local test keys loaded from backend/.env (never committed)
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    github_token: str = ""

    @property
    def db_path(self) -> Path:
        return self.data_dir / "evals_studio.db"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)
        self.default_report_dir.mkdir(parents=True, exist_ok=True)
        self.skills_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
