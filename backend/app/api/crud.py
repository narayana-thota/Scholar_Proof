"""Manage school records.

Admin/reviewer only. Students use own submission routes.
"""
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import inspect as sa_inspect, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_staff
from app.database import get_db
from app.models import (
    Appeal, AppealReview, Assessment, Case, CaseEvidence, Decision,
    EvidenceItem, IntegrityRule, Learner, ReportMatch, Reviewer,
    ReviewerAssignment, SimilarityReport, Submission, User,
)

router = APIRouter()

RESOURCES = {
    "learners": Learner,
    "assessments": Assessment,
    "reviewers": Reviewer,
    "integrity-rules": IntegrityRule,
    "submissions": Submission,
    "similarity-reports": SimilarityReport,
    "cases": Case,
    "evidence": EvidenceItem,
    "case-evidence": CaseEvidence,
    "reviewer-assignments": ReviewerAssignment,
    "decisions": Decision,
    "appeals": Appeal,
    "appeal-reviews": AppealReview,
    "report-matches": ReportMatch,
}
HIDDEN = {"hashed_password"}


def model_for(resource: str):
    model = RESOURCES.get(resource)
    if not model:
        raise HTTPException(404, f"Unknown resource '{resource}'. "
                                 f"Valid: {', '.join(sorted(RESOURCES))}")
    return model


def pk_column(model):
    return sa_inspect(model).primary_key[0]


def serialize(obj):
    out = {}
    for col in sa_inspect(obj.__class__).columns:
        if col.name in HIDDEN:
            continue
        value = getattr(obj, col.name)
        if isinstance(value, (datetime, date)):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        out[col.name] = value
    return out


def clean_payload(model, payload: dict, creating=False):
    columns = {c.name: c for c in sa_inspect(model).columns}
    data = {}
    for key, value in (payload or {}).items():
        if key not in columns or key in HIDDEN:
            continue
        col = columns[key]
        if creating and col.primary_key and col.autoincrement and isinstance(value, int):
            continue
        if value and "DATETIME" in str(col.type).upper() and isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", ""))
            except ValueError:
                raise HTTPException(400, f"{key} must be a valid date/time")
        data[key] = value
    return data


def get_or_404(db, model, item_id):
    pk = pk_column(model)
    obj = db.query(model).filter(pk == item_id).first()
    if not obj:
        raise HTTPException(404, f"Record '{item_id}' not found")
    return obj


@router.get("/manage/resources", tags=["Admin"])
def list_resources(_: User = Depends(require_staff)):
    return {"resources": sorted(RESOURCES)}


@router.get("/manage/{resource}", tags=["Admin"])
def list_records(resource: str, page: int = Query(1, ge=1),
                 page_size: int = Query(20, ge=1, le=200), q: str | None = None,
                 _: User = Depends(require_staff), db: Session = Depends(get_db)):
    model = model_for(resource)
    query = db.query(model)
    if q:
        text_cols = [c for c in sa_inspect(model).columns
                     if "CHAR" in str(c.type).upper() or "TEXT" in str(c.type).upper()]
        if text_cols:
            query = query.filter(or_(*[c.ilike(f"%{q}%") for c in text_cols]))
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {"resource": resource, "total": total, "page": page,
            "page_size": page_size, "items": [serialize(r) for r in rows]}


@router.post("/manage/{resource}", status_code=201, tags=["Admin"])
def create_record(resource: str, payload: dict,
                  _: User = Depends(require_staff), db: Session = Depends(get_db)):
    model = model_for(resource)
    data = clean_payload(model, payload, creating=True)
    missing = [c.name for c in sa_inspect(model).columns
               if not c.nullable and c.default is None
               and not (c.primary_key and c.autoincrement)
               and (data.get(c.name) is None or data.get(c.name) == "")]
    if missing:
        raise HTTPException(
            400, "Fill the required fields first: " + ", ".join(missing))
    obj = model(**data)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            400, "Could not create record: a value is duplicate or "
                 "references a record that does not exist.")
    db.refresh(obj)
    return serialize(obj)


@router.get("/manage/{resource}/{item_id}", tags=["Admin"])
def read_record(resource: str, item_id: str,
                _: User = Depends(require_staff), db: Session = Depends(get_db)):
    return serialize(get_or_404(db, model_for(resource), item_id))


def _update(resource, item_id, payload, db):
    model = model_for(resource)
    obj = get_or_404(db, model, item_id)
    pk_name = pk_column(model).name
    for key, value in clean_payload(model, payload).items():
        if key != pk_name:
            setattr(obj, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            400, "Could not update record: a value is duplicate or "
                 "references a record that does not exist.")
    db.refresh(obj)
    return serialize(obj)


@router.put("/manage/{resource}/{item_id}", tags=["Admin"])
def update_record(resource: str, item_id: str, payload: dict,
                  _: User = Depends(require_staff), db: Session = Depends(get_db)):
    return _update(resource, item_id, payload, db)


@router.patch("/manage/{resource}/{item_id}", tags=["Admin"])
def patch_record(resource: str, item_id: str, payload: dict,
                 _: User = Depends(require_staff), db: Session = Depends(get_db)):
    return _update(resource, item_id, payload, db)


@router.delete("/manage/{resource}/{item_id}", tags=["Admin"])
def delete_record(resource: str, item_id: str,
                  _: User = Depends(require_staff), db: Session = Depends(get_db)):
    obj = get_or_404(db, model_for(resource), item_id)
    db.delete(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            400, "Cannot delete: other records still use this record. Delete those first.")
    return {"message": f"{resource} record {item_id} deleted"}


@router.get("/catalog/assessments", tags=["Student"])
def catalog_assessments(_: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    rows = db.query(Assessment).order_by(Assessment.due_date).all()
    return {"total": len(rows), "items": [serialize(r) for r in rows]}