from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..capabilities.registry import list_capabilities_meta
from ..config import settings
from ..core.guardrails import validate_report_dir
from ..database import get_db
from ..models_db import (
    AppSettingDB,
    ConversationDB,
    EvalTemplateDB,
    ModelConfigDB,
    RepoDB,
    ReportTemplateDB,
    TaskRecordDB,
)
from ..schemas import AtomicCapabilityOut, BootstrapOut, SkillItemOut
from ..serializers import (
    build_archived_groups,
    conv_to_out,
    eval_tpl_to_out,
    model_to_out,
    repo_to_out,
    report_tpl_to_out,
    task_to_out,
)
from ..services.workspace_service import scan_skills

router = APIRouter(prefix="/api", tags=["bootstrap"])


class SettingsPatchIn(BaseModel):
    defaultReportDir: str


@router.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@router.get("/bootstrap", response_model=BootstrapOut)
def get_bootstrap(db: Session = Depends(get_db)):
    setting_row = db.get(AppSettingDB, "default_report_dir")
    default_report_dir = setting_row.value if setting_row else str(settings.default_report_dir)

    repos = (
        db.query(RepoDB)
        .filter(RepoDB.archived == False)  # noqa: E712
        .order_by(RepoDB.pinned.desc(), RepoDB.sort_order.asc(), RepoDB.created_at.asc())
        .all()
    )
    convs = (
        db.query(ConversationDB)
        .filter(ConversationDB.archived == False)  # noqa: E712
        .order_by(ConversationDB.pinned.desc(), ConversationDB.updated_at.desc())
        .all()
    )
    eval_tpls = db.query(EvalTemplateDB).order_by(EvalTemplateDB.created_at.asc()).all()
    report_tpls = db.query(ReportTemplateDB).order_by(ReportTemplateDB.created_at.asc()).all()
    models = db.query(ModelConfigDB).order_by(ModelConfigDB.created_at.asc()).all()
    tasks = db.query(TaskRecordDB).order_by(TaskRecordDB.created_at.desc()).all()
    archived_groups = build_archived_groups(db)
    skills = [SkillItemOut(**sk) for sk in scan_skills()]
    capabilities = [AtomicCapabilityOut(**c.model_dump()) for c in list_capabilities_meta()]

    return BootstrapOut(
        defaultReportDir=default_report_dir,
        repos=[repo_to_out(r) for r in repos],
        conversations=[conv_to_out(c) for c in convs],
        evalTemplates=[eval_tpl_to_out(t) for t in eval_tpls],
        reportTemplates=[report_tpl_to_out(t) for t in report_tpls],
        models=[model_to_out(m) for m in models],
        tasks=[task_to_out(tk) for tk in tasks],
        archivedGroups=archived_groups,
        skills=skills,
        capabilities=capabilities,
    )


@router.patch("/settings")
def patch_settings(body: SettingsPatchIn, db: Session = Depends(get_db)):
    try:
        safe_dir = validate_report_dir(body.defaultReportDir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = db.get(AppSettingDB, "default_report_dir")
    if row:
        row.value = safe_dir
    else:
        db.add(AppSettingDB(key="default_report_dir", value=safe_dir))
    db.commit()
    return {"defaultReportDir": safe_dir}
