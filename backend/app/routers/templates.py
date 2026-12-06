import json
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models_db import EvalTemplateDB, ReportTemplateDB
from ..schemas import EvalTemplateSchema, ReportTemplateSchema
from ..serializers import eval_tpl_to_out, report_tpl_to_out

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("/eval", response_model=list[EvalTemplateSchema])
def list_eval_templates(db: Session = Depends(get_db)):
    rows = db.query(EvalTemplateDB).order_by(EvalTemplateDB.created_at.asc()).all()
    return [eval_tpl_to_out(r) for r in rows]


@router.put("/eval/{tpl_id}", response_model=EvalTemplateSchema)
def upsert_eval_template(tpl_id: str, body: EvalTemplateSchema, db: Session = Depends(get_db)):
    row = db.get(EvalTemplateDB, tpl_id)
    if row:
        row.name = body.name
        row.tags_json = json.dumps(body.tags, ensure_ascii=False)
        row.desc = body.desc
        row.enabled = body.enabled
        row.hierarchy_mode = body.hierarchyMode
        row.inherit_chat_model = body.inheritChatModel
        row.primary_model = body.primaryModel
        row.candidate_models_json = json.dumps(body.candidateModels, ensure_ascii=False)
        row.eval_mode = body.evalMode
        row.layers_json = json.dumps(body.layers, ensure_ascii=False)
        row.bound_report_template_id = body.boundReportTemplateId
    else:
        row = EvalTemplateDB(
            id=tpl_id,
            name=body.name,
            tags_json=json.dumps(body.tags, ensure_ascii=False),
            desc=body.desc,
            enabled=body.enabled,
            hierarchy_mode=body.hierarchyMode,
            inherit_chat_model=body.inheritChatModel,
            primary_model=body.primaryModel,
            candidate_models_json=json.dumps(body.candidateModels, ensure_ascii=False),
            eval_mode=body.evalMode,
            layers_json=json.dumps(body.layers, ensure_ascii=False),
            bound_report_template_id=body.boundReportTemplateId,
            created_at=int(time.time() * 1000),
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return eval_tpl_to_out(row)


@router.patch("/eval/{tpl_id}/toggle", response_model=EvalTemplateSchema)
def toggle_eval_template(tpl_id: str, db: Session = Depends(get_db)):
    row = db.get(EvalTemplateDB, tpl_id)
    if not row:
        raise HTTPException(status_code=404, detail="评测模板不存在")
    row.enabled = not row.enabled
    db.commit()
    db.refresh(row)
    return eval_tpl_to_out(row)


@router.delete("/eval/{tpl_id}")
def delete_eval_template(tpl_id: str, db: Session = Depends(get_db)):
    row = db.get(EvalTemplateDB, tpl_id)
    if not row:
        raise HTTPException(status_code=404, detail="评测模板不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/report", response_model=list[ReportTemplateSchema])
def list_report_templates(db: Session = Depends(get_db)):
    rows = db.query(ReportTemplateDB).order_by(ReportTemplateDB.created_at.asc()).all()
    return [report_tpl_to_out(r) for r in rows]


@router.put("/report/{tpl_id}", response_model=ReportTemplateSchema)
def upsert_report_template(tpl_id: str, body: ReportTemplateSchema, db: Session = Depends(get_db)):
    row = db.get(ReportTemplateDB, tpl_id)
    if row:
        row.name = body.name
        row.tags_json = json.dumps(body.tags, ensure_ascii=False)
        row.enabled = body.enabled
        row.markdown = body.markdown
    else:
        row = ReportTemplateDB(
            id=tpl_id,
            name=body.name,
            tags_json=json.dumps(body.tags, ensure_ascii=False),
            enabled=body.enabled,
            markdown=body.markdown,
            created_at=int(time.time() * 1000),
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return report_tpl_to_out(row)


@router.patch("/report/{tpl_id}/toggle", response_model=ReportTemplateSchema)
def toggle_report_template(tpl_id: str, db: Session = Depends(get_db)):
    row = db.get(ReportTemplateDB, tpl_id)
    if not row:
        raise HTTPException(status_code=404, detail="报告模板不存在")
    row.enabled = not row.enabled
    db.commit()
    db.refresh(row)
    return report_tpl_to_out(row)


@router.delete("/report/{tpl_id}")
def delete_report_template(tpl_id: str, db: Session = Depends(get_db)):
    row = db.get(ReportTemplateDB, tpl_id)
    if not row:
        raise HTTPException(status_code=404, detail="报告模板不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}
