import time
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models_db import AttachmentDB, ConversationDB, RepoDB
from ..schemas import AttachmentItem, ConversationOut
from ..serializers import conv_to_out
from ..services.workspace_service import save_attachment

router = APIRouter(prefix="/api", tags=["conversations"])


class ConvCreateIn(BaseModel):
    repoId: str
    title: str = "新建评测对话"


class ConvPatchIn(BaseModel):
    title: str | None = None
    pinned: bool | None = None


@router.post("/conversations", response_model=ConversationOut)
def create_conversation(body: ConvCreateIn, db: Session = Depends(get_db)):
    if not db.get(RepoDB, body.repoId):
        raise HTTPException(status_code=404, detail="关联仓库不存在")
    now_ms = int(time.time() * 1000)
    row = ConversationDB(
        id=f"conv-{now_ms}-{uuid.uuid4().hex[:6]}",
        repo_id=body.repoId,
        title=body.title,
        pinned=False,
        archived=False,
        updated_at_label="刚刚",
        messages_json="[]",
        updated_at=now_ms,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return conv_to_out(row)


@router.patch("/conversations/{conv_id}", response_model=ConversationOut)
def update_conversation(conv_id: str, body: ConvPatchIn, db: Session = Depends(get_db)):
    row = db.get(ConversationDB, conv_id)
    if not row:
        raise HTTPException(status_code=404, detail="对话不存在")
    if body.title is not None:
        row.title = body.title.strip() or row.title
    if body.pinned is not None:
        row.pinned = body.pinned
    row.updated_at = int(time.time() * 1000)
    db.commit()
    db.refresh(row)
    return conv_to_out(row)


@router.post("/conversations/{conv_id}/archive")
def archive_conversation(conv_id: str, db: Session = Depends(get_db)):
    row = db.get(ConversationDB, conv_id)
    if not row:
        raise HTTPException(status_code=404, detail="对话不存在")
    row.archived = True
    row.archived_date = time.strftime("%m-%d")
    db.commit()
    return {"ok": True}


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: str, db: Session = Depends(get_db)):
    row = db.get(ConversationDB, conv_id)
    if not row:
        raise HTTPException(status_code=404, detail="对话不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/attachments", response_model=AttachmentItem)
async def upload_attachment(
    repoId: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    try:
        saved = await save_attachment(repoId, file)
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = AttachmentDB(
        id=saved["id"],
        repo_id=repoId,
        name=saved["name"],
        size_label=saved["size"],
        kind=saved["kind"],
        file_path=saved["file_path"],
        extracted_text=saved["extracted_text"],
    )
    db.add(row)
    db.commit()
    return AttachmentItem(
        id=saved["id"],
        name=saved["name"],
        size=saved["size"],
        kind=saved["kind"],  # type: ignore[arg-type]
    )
