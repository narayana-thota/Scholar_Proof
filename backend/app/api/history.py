from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_staff
from app.database import get_db
from app.models import Case, Submission, User
from app.services import history_service

router = APIRouter()


@router.get("/cases/{case_id}/timeline", tags=["Reviewer"])
def get_case_timeline(
    case_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Student sees own case history. Reviewer/Admin sees all.
    if user.role == "student":
        case = db.query(Case).filter(Case.case_id == case_id).first()
        sub = (db.query(Submission).filter(
            Submission.submission_id == case.submission_id).first()
            if case else None)
        if not sub or sub.owner_user_id != user.user_id:
            raise HTTPException(status_code=404, detail="Case not found")
    return history_service.get_case_timeline(db, case_id, page, page_size)


@router.get("/audit-logs", tags=["Admin"])
def get_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    case_id: str | None = None,
    entity_type: str | None = None,
    entity_reference: str | None = None,
    actor_reference: str | None = None,
    action: str | None = None,
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    return history_service.list_audit_logs(
        db, page, page_size, case_id, entity_type,
        entity_reference, actor_reference, action,
    )


@router.get("/audit-logs/{audit_id}", tags=["Admin"])
def get_audit_log(
    audit_id: int,
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    return history_service.get_audit_log(db, audit_id)