from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models_db import ConversationDB, RepoDB
from ..schemas import ArchivedProjectGroupOut
from ..serializers import build_archived_groups

router = APIRouter(prefix="/api/archive", tags=["archive"])


@router.get("", response_model=list[ArchivedProjectGroupOut])
def list_archive(db: Session = Depends(get_db)):
    return build_archived_groups(db)


@router.post("/repos/{repo_id}/restore")
def restore_repo(repo_id: str, db: Session = Depends(get_db)):
    repo = db.get(RepoDB, repo_id)
    convs = db.query(ConversationDB).filter(ConversationDB.repo_id == repo_id, ConversationDB.archived == True).all()  # noqa: E712
    if not (repo and repo.archived) and not convs:
        raise HTTPException(status_code=404, detail="归档仓库不存在")
    if repo:
        repo.archived = False
    for c in convs:
        c.archived = False
        c.updated_at_label = "已恢复"
    db.commit()
    return {"ok": True}


@router.delete("/repos/{repo_id}")
def delete_archived_repo(repo_id: str, db: Session = Depends(get_db)):
    repo = db.get(RepoDB, repo_id)
    archived_count = (
        db.query(ConversationDB)
        .filter(ConversationDB.repo_id == repo_id, ConversationDB.archived == True)  # noqa: E712
        .delete()
    )
    if not (repo and repo.archived) and archived_count == 0:
        raise HTTPException(status_code=404, detail="归档仓库不存在")
    if repo and repo.archived:
        db.delete(repo)
    db.commit()
    return {"ok": True}


@router.post("/chats/{chat_id}/restore")
def restore_chat(chat_id: str, db: Session = Depends(get_db)):
    conv = db.get(ConversationDB, chat_id)
    if not conv or not conv.archived:
        raise HTTPException(status_code=404, detail="归档对话不存在")
    conv.archived = False
    conv.updated_at_label = "已恢复"
    repo = db.get(RepoDB, conv.repo_id)
    if repo and repo.archived:
        repo.archived = False
    db.commit()
    return {"ok": True}


@router.delete("/chats/{chat_id}")
def delete_archived_chat(chat_id: str, db: Session = Depends(get_db)):
    conv = db.get(ConversationDB, chat_id)
    if not conv or not conv.archived:
        raise HTTPException(status_code=404, detail="归档对话不存在")
    db.delete(conv)
    db.commit()
    return {"ok": True}
