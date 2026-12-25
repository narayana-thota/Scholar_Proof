from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.deps import get_current_user, require_staff, require_student
from app.models import Appeal, User
from app.schemas.appeal import AppealCreateRequest, AppealResolveRequest
from app.services import appeal_service

router = APIRouter(prefix="/appeals")


def appeal_view(a):
    return {
        "appeal_id": a.appeal_id, "case_id": a.case_id,
        "original_decision_id": a.original_decision_id,
        "submitted_by_learner_id": a.submitted_by_learner_id,
        "appeal_reason": a.appeal_reason, "appeal_status": a.appeal_status,
        "submitted_at": a.submitted_at, "due_at": a.due_at,
        "outcome": a.outcome, "resolved_at": a.resolved_at,
    }


@router.get("", tags=["Student"])
def get_appeals(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    case_id: str | None = None,
    status: str | None = None,
    learner_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Student sees own appeals. Reviewer/Admin sees all appeals.
    if user.role == "student":
        learner_id = user.learner_id
    result = appeal_service.list_appeals(
        db, page, page_size, case_id, status, learner_id
    )
    return {
        "items": [appeal_view(a) for a in result["items"]],
        "total": result["total"],
        "page": result["page"],
        "page_size": result["page_size"],
    }


@router.get("/{appeal_id}", tags=["Student"])
def get_appeal(
    appeal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "student":
        appeal = db.query(Appeal).filter(
            Appeal.appeal_id == appeal_id).first()
        if not appeal or appeal.submitted_by_learner_id != user.learner_id:
            raise HTTPException(status_code=404, detail="Appeal not found")
    result = appeal_service.get_appeal(db, appeal_id)
    return {
        "appeal": appeal_view(result["appeal"]),
        "reviews": [
            {
                "review_id": r.review_id,
                "appeal_id": r.appeal_id,
                "reviewer_id": r.reviewer_id,
                "outcome": r.outcome,
                "rationale": r.rationale,
                "reviewed_at": r.reviewed_at,
            }
            for r in result["reviews"]
        ],
    }


@router.post("/cases/{case_id}", status_code=201, tags=["Student"])
def submit_appeal(
    case_id: str,
    payload: AppealCreateRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    # Appeal only by student, only own case. Service checks decided case.
    appeal = appeal_service.create_appeal(
        db, case_id, user.learner_id, payload.appeal_reason,
    )
    return appeal_view(appeal)


@router.post("/{appeal_id}/resolve", tags=["Reviewer"])
def resolve_appeal(
    appeal_id: str,
    payload: AppealResolveRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    # Logged-in reviewer details create reviewer profile if missing.
    return appeal_service.resolve_appeal(
        db, appeal_id, payload.reviewer_id, payload.outcome,
        payload.rationale,
        reviewer_name=user.full_name,
        reviewer_email=user.email,
        department=user.department,
    )