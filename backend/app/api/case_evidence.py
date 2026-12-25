from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_staff
from app.database import get_db
from app.models import User
from app.schemas.evidence_write import EvidenceCreateRequest
from app.services import evidence_write_service

router = APIRouter(tags=["Reviewer"])


@router.post("/cases/{case_id}/evidence", status_code=201)
def add_case_evidence(
    case_id: str,
    payload: EvidenceCreateRequest,
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    return evidence_write_service.create_evidence(
        db=db,
        case_id=case_id,
        evidence_type=payload.evidence_type,
        evidence_reference=payload.evidence_reference,
        description=payload.description,
        content_hash=payload.content_hash,
        added_by=payload.added_by,
    )