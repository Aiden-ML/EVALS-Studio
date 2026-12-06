import time

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _now_ms() -> int:
    return int(time.time() * 1000)


class AppSettingDB(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class RepoDB(Base):
    __tablename__ = "repos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # 'Local Git' | 'GitHub Remote'
    address: Mapped[str] = mapped_column(Text, nullable=False)
    custom_report_dir: Mapped[str | None] = mapped_column(Text, nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    branches_json: Mapped[str] = mapped_column(Text, default='["main"]')
    commits_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class ConversationDB(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    repo_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at_label: Mapped[str] = mapped_column(String(64), default="刚刚")
    messages_json: Mapped[str] = mapped_column(Text, default="[]")
    updated_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class AttachmentDB(Base):
    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    repo_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    size_label: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # pdf | md | image | code
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class EvalTemplateDB(Base):
    __tablename__ = "eval_templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    desc: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    hierarchy_mode: Mapped[str] = mapped_column(String(32), default="3级")
    inherit_chat_model: Mapped[bool] = mapped_column(Boolean, default=True)
    primary_model: Mapped[str] = mapped_column(String(128), default="")
    candidate_models_json: Mapped[str] = mapped_column(Text, default="[]")
    eval_mode: Mapped[str] = mapped_column(String(32), default="交叉评测")
    layers_json: Mapped[str] = mapped_column(Text, default="[[], [], []]")
    bound_report_template_id: Mapped[str] = mapped_column(String(64), default="rtpl-1")
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class ReportTemplateDB(Base):
    __tablename__ = "report_templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    markdown: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class ModelConfigDB(Base):
    __tablename__ = "model_configs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_label: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)  # stored locally, NEVER sent raw to frontend
    extra_config_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)


class TaskRecordDB(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    repo_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    repo_name: Mapped[str] = mapped_column(String(200), nullable=False)
    branch: Mapped[str] = mapped_column(String(128), default="main")
    commit_sha: Mapped[str] = mapped_column(String(64), default="")
    driver: Mapped[str] = mapped_column(String(32), default="人工")
    status: Mapped[str] = mapped_column(String(32), default="运行中")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[int] = mapped_column(Integer, default=_now_ms)
    time_label: Mapped[str] = mapped_column(String(64), default="刚刚")
    models_label: Mapped[str] = mapped_column(String(255), default="")
    save_path: Mapped[str] = mapped_column(Text, default="")
    card_states_json: Mapped[str] = mapped_column(Text, default="[]")
    stages_json: Mapped[str] = mapped_column(Text, default="[]")
    report_markdown: Mapped[str] = mapped_column(Text, default="")
    logs_json: Mapped[str] = mapped_column(Text, default="[]")
    layers_json: Mapped[str] = mapped_column(Text, default="[]")
    checkpoint_json: Mapped[str] = mapped_column(Text, default="{}")
    report_path: Mapped[str | None] = mapped_column(Text, nullable=True)
