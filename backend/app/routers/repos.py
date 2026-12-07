import json
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..core.guardrails import validate_report_dir
from ..database import get_db
from ..models_db import AttachmentDB, ConversationDB, RepoDB
from ..schemas import CommitDiffOut, RepoCreateIn, RepoOut, RepoPatchIn, RepoReorderIn
from ..serializers import conv_to_out, repo_to_out
from ..services.git_service import get_commit_diff, inspect_repo
from ..services.workspace_service import ensure_repo_workspace

router = APIRouter(prefix="/api/repos", tags=["repos"])


@router.get("", response_model=list[RepoOut])
def list_repos(db: Session = Depends(get_db)):
    rows = (
        db.query(RepoDB)
        .filter(RepoDB.archived == False)  # noqa: E712
        .order_by(RepoDB.pinned.desc(), RepoDB.sort_order.asc(), RepoDB.created_at.asc())
        .all()
    )
    return [repo_to_out(r) for r in rows]


@router.post("")
async def create_repo(body: RepoCreateIn, db: Session = Depends(get_db)):
    if not body.name.strip() or not body.address.strip():
        raise HTTPException(status_code=400, detail="仓库名称和地址不能为空")
    custom_dir = None
    if body.customReportDir and body.customReportDir.strip():
        try:
            custom_dir = validate_report_dir(body.customReportDir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    now_ms = int(time.time() * 1000)
    suffix = uuid.uuid4().hex[:6]
    repo_id = f"repo-{now_ms}-{suffix}"
    ws = ensure_repo_workspace(repo_id)

    branches, commits, warning = await inspect_repo(body.type, body.address)

    max_order = db.query(RepoDB).count()
    repo_row = RepoDB(
        id=repo_id,
        name=body.name.strip(),
        type=body.type,
        address=body.address.strip(),
        custom_report_dir=custom_dir or str(ws["reports"]),
        pinned=False,
        sort_order=max_order,
        archived=False,
        branches_json=json.dumps(branches, ensure_ascii=False),
        commits_json=json.dumps(commits, ensure_ascii=False),
        created_at=now_ms,
    )
    conv_row = ConversationDB(
        id=f"conv-{now_ms}-{suffix}",
        repo_id=repo_id,
        title=f"{body.name.strip()} 初始评测对话",
        pinned=False,
        archived=False,
        updated_at_label="刚刚",
        messages_json="[]",
        updated_at=now_ms,
    )
    db.add(repo_row)
    db.add(conv_row)
    db.commit()
    db.refresh(repo_row)
    db.refresh(conv_row)
    return {
        "repo": repo_to_out(repo_row),
        "conversation": conv_to_out(conv_row),
        "warning": warning,
    }


@router.patch("/reorder")
def reorder_repos(body: RepoReorderIn, db: Session = Depends(get_db)):
    for idx, repo_id in enumerate(body.orderedIds):
        row = db.get(RepoDB, repo_id)
        if row and not row.pinned:
            row.sort_order = idx
    db.commit()
    return {"ok": True}


@router.patch("/{repo_id}")
async def update_repo(repo_id: str, body: RepoPatchIn, db: Session = Depends(get_db)):
    row = db.get(RepoDB, repo_id)
    if not row:
        raise HTTPException(status_code=404, detail="仓库不存在")

    warning = None
    if body.name is not None:
        row.name = body.name.strip()
    if body.customReportDir is not None:
        if body.customReportDir.strip():
            try:
                row.custom_report_dir = validate_report_dir(body.customReportDir)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            row.custom_report_dir = None
    if body.pinned is not None:
        row.pinned = body.pinned
    if body.address is not None and body.address.strip() != row.address:
        row.address = body.address.strip()
        branches, commits, warning = await inspect_repo(row.type, row.address)
        row.branches_json = json.dumps(branches, ensure_ascii=False)
        row.commits_json = json.dumps(commits, ensure_ascii=False)

    db.commit()
    db.refresh(row)
    return {"repo": repo_to_out(row), "warning": warning}


@router.post("/{repo_id}/sync")
async def sync_repo_git(repo_id: str, db: Session = Depends(get_db)):
    """Re-read real branches and commits from Local Git or GitHub Remote."""
    row = db.get(RepoDB, repo_id)
    if not row:
        raise HTTPException(status_code=404, detail="仓库不存在")

    branches, commits, warning = await inspect_repo(row.type, row.address)
    row.branches_json = json.dumps(branches, ensure_ascii=False)
    row.commits_json = json.dumps(commits, ensure_ascii=False)
    db.commit()
    db.refresh(row)
    return {"repo": repo_to_out(row), "warning": warning}


@router.get("/{repo_id}/commits/{sha}/diff", response_model=CommitDiffOut)
async def fetch_commit_diff(repo_id: str, sha: str, db: Session = Depends(get_db)):
    row = db.get(RepoDB, repo_id)
    if not row:
        raise HTTPException(status_code=404, detail="仓库不存在")
    try:
        diff_data = await get_commit_diff(row.id, row.type, row.address, sha)
        return CommitDiffOut(**diff_data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"获取提交 Diff 失败: {exc}") from exc


@router.post("/{repo_id}/archive")
def archive_repo(repo_id: str, db: Session = Depends(get_db)):
    row = db.get(RepoDB, repo_id)
    if not row:
        raise HTTPException(status_code=404, detail="仓库不存在")
    row.archived = True
    convs = db.query(ConversationDB).filter(ConversationDB.repo_id == repo_id).all()
    date_label = time.strftime("%m-%d")
    for c in convs:
        c.archived = True
        c.archived_date = date_label
    db.commit()
    return {"ok": True}


@router.delete("/{repo_id}")
def delete_repo(repo_id: str, db: Session = Depends(get_db)):
    row = db.get(RepoDB, repo_id)
    if not row:
        raise HTTPException(status_code=404, detail="仓库不存在")
    atts = db.query(AttachmentDB).filter(AttachmentDB.repo_id == repo_id).all()
    for att in atts:
        if att.file_path:
            Path(att.file_path).unlink(missing_ok=True)
    db.query(AttachmentDB).filter(AttachmentDB.repo_id == repo_id).delete()
    db.query(ConversationDB).filter(ConversationDB.repo_id == repo_id).delete()
    db.delete(row)
    db.commit()
    return {"ok": True}
