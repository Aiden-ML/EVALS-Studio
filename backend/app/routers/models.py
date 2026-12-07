import json
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models_db import ModelConfigDB
from ..schemas import (
    ModelBatchCreateIn,
    ModelConfigOut,
    ModelFetchIn,
    ModelFetchOut,
    ModelTestOut,
)
from ..serializers import model_to_out
from ..services.llm_service import (
    fetch_remote_models,
    normalize_base_url,
    test_model_connection,
)

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("", response_model=list[ModelConfigOut])
def list_models(db: Session = Depends(get_db)):
    rows = db.query(ModelConfigDB).order_by(ModelConfigDB.created_at.asc()).all()
    return [model_to_out(r) for r in rows]


@router.post("/fetch", response_model=ModelFetchOut)
async def fetch_models(body: ModelFetchIn, db: Session = Depends(get_db)):
    effective_key = body.apiKey.strip()
    effective_base = body.baseUrl
    if not effective_key:
        existing = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.provider == body.provider, ModelConfigDB.api_key != None)  # noqa: E711
            .first()
        )
        if existing and existing.api_key:
            effective_key = existing.api_key
            if not effective_base:
                effective_base = existing.base_url

    try:
        models, resolved_base, source, message = await fetch_remote_models(
            provider=body.provider,
            api_key=effective_key,
            base_url=effective_base,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ModelFetchOut(
        models=models,
        resolvedBaseUrl=resolved_base,
        source=source,  # type: ignore[arg-type]
        message=message,
    )


@router.post("/batch", response_model=list[ModelConfigOut])
def add_models_batch(body: ModelBatchCreateIn, db: Session = Depends(get_db)):
    now_ms = int(time.time() * 1000)
    results: list[ModelConfigDB] = []

    for idx, item in enumerate(body.items):
        try:
            resolved_base = normalize_base_url(item.provider, item.baseUrl)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        existing = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.provider == item.provider, ModelConfigDB.name == item.name)
            .first()
        )
        # Reuse existing provider key if user edited model without retyping API key
        api_key = (item.apiKey or "").strip()
        if not api_key:
            peer = (
                db.query(ModelConfigDB)
                .filter(ModelConfigDB.provider == item.provider, ModelConfigDB.api_key != None)  # noqa: E711
                .first()
            )
            if peer and peer.api_key:
                api_key = peer.api_key

        if existing:
            existing.provider_label = item.providerLabel
            existing.enabled = item.enabled
            existing.base_url = resolved_base
            if api_key:
                existing.api_key = api_key
            if item.extraConfig:
                existing.extra_config_json = json.dumps(item.extraConfig, ensure_ascii=False)
            results.append(existing)
        else:
            row = ModelConfigDB(
                id=f"m-{now_ms}-{idx}",
                name=item.name.strip(),
                provider=item.provider,
                provider_label=item.providerLabel,
                enabled=item.enabled,
                base_url=resolved_base,
                api_key=api_key,
                extra_config_json=json.dumps(item.extraConfig, ensure_ascii=False),
                created_at=now_ms + idx,
            )
            db.add(row)
            results.append(row)

    db.commit()
    for r in results:
        db.refresh(r)
    return [model_to_out(r) for r in results]


@router.patch("/{model_id}/toggle", response_model=ModelConfigOut)
def toggle_model(model_id: str, db: Session = Depends(get_db)):
    row = db.get(ModelConfigDB, model_id)
    if not row:
        raise HTTPException(status_code=404, detail="模型不存在")
    row.enabled = not row.enabled
    db.commit()
    db.refresh(row)
    return model_to_out(row)


@router.post("/{model_id}/test", response_model=ModelTestOut)
async def test_model(model_id: str, db: Session = Depends(get_db)):
    row = db.get(ModelConfigDB, model_id)
    if not row:
        raise HTTPException(status_code=404, detail="模型不存在")
    try:
        res = await test_model_connection(
            model_name=row.name,
            provider=row.provider,
            api_key=row.api_key,
            base_url=row.base_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ModelTestOut(**res)


@router.delete("/{model_id}")
def delete_model(model_id: str, db: Session = Depends(get_db)):
    row = db.get(ModelConfigDB, model_id)
    if not row:
        raise HTTPException(status_code=404, detail="模型不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}
