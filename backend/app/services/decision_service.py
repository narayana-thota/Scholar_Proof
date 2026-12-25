from datetime import datetime, timezone
import uuid

from fastapi import HTTPException
from sqlalchemy import desc

from app.database import Base

ALLOWED_DECISION_TYPES = {
    "NO_VIOLATION", "ACADEMIC_MISCONDUCT",
    "INSUFFICIENT_EVIDENCE", "REQUEST_MORE_EVIDENCE",
}


def get_decision_models():
    return {
        "Decision": Base.classes.decisions,
        "Case": Base.classes.cases,
        "Assignment": Base.classes.reviewer_assignments,
        "Reviewer": Base.classes.reviewers,
        "Event": Base.classes.case_events,
        "Audit": Base.classes.audit_logs,
    }


def list_decisions(db, page=1, page_size=20, case_id=None, reviewer_id=None,
                   decision_type=None, decision_stage=None, learner_id=None):
    m = get_decision_models()
    Decision, Reviewer = m["Decision"], m["Reviewer"]
    query = db.query(Decision, Reviewer).join(
        Reviewer, Decision.reviewer_id == Reviewer.reviewer_id)
    if learner_id is not None:
        Case = m["Case"]
        Submission = Base.classes.submissions
        query = (query.join(Case, Decision.case_id == Case.case_id)
                 .join(Submission, Case.submission_id == Submission.submission_id)
                 .filter(Submission.learner_id == learner_id))
    if case_id:
        query = query.filter(Decision.case_id == case_id)
    if reviewer_id is not None:
        query = query.filter(Decision.reviewer_id == reviewer_id)
    if decision_type:
        query = query.filter(Decision.decision_type == decision_type)
    if decision_stage:
        query = query.filter(Decision.decision_stage == decision_stage)
    total = query.count()
    rows = (query.order_by(desc(Decision.decided_at), desc(Decision.decision_id))
            .offset((page - 1) * page_size).limit(page_size).all())
    return total, [{
        "decision_id": d.decision_id, "case_id": d.case_id,
        "reviewer_id": d.reviewer_id, "reviewer_name": r.full_name,
        "decision_type": d.decision_type, "decision_stage": d.decision_stage,
        "rationale": d.rationale, "decided_at": d.decided_at,
        "supersedes_decision_id": d.supersedes_decision_id,
    } for d, r in rows]


def get_decision_detail(db, decision_id):
    m = get_decision_models()
    Decision, Reviewer = m["Decision"], m["Reviewer"]
    row = (db.query(Decision, Reviewer)
           .join(Reviewer, Decision.reviewer_id == Reviewer.reviewer_id)
           .filter(Decision.decision_id == decision_id).one_or_none())
    if row is None:
        return None
    d, r = row
    return {
        "decision_id": d.decision_id, "case_id": d.case_id,
        "reviewer_id": d.reviewer_id, "reviewer_name": r.full_name,
        "decision_type": d.decision_type, "decision_stage": d.decision_stage,
        "rationale": d.rationale, "decided_at": d.decided_at,
        "supersedes_decision_id": d.supersedes_decision_id,
    }


def ensure_reviewer(db, reviewer_id, reviewer_name=None,
                    reviewer_email=None, department=None):
    """Reviewer account login exists; create reviewer profile if missing."""
    Reviewer = get_decision_models()["Reviewer"]
    reviewer = None
    if reviewer_email:
        reviewer = db.query(Reviewer).filter(
            Reviewer.email == reviewer_email).one_or_none()
    if reviewer is None and reviewer_id:
        reviewer = db.query(Reviewer).filter(
            Reviewer.reviewer_id == reviewer_id).one_or_none()
    if reviewer is None:
        reviewer = Reviewer(
            reviewer_code=f"REV-{uuid.uuid4().hex[:8].upper()}",
            full_name=reviewer_name or "Reviewer",
            email=reviewer_email or f"reviewer{reviewer_id}@school.com",
            role="reviewer",
            department=department or "Computer Science",
            max_active_cases=5, is_active=True,
        )
        db.add(reviewer)
        db.flush()
    return reviewer


def create_decision(db, case_id, reviewer_id, decision_type, rationale,
                    reviewer_name=None, reviewer_email=None, department=None):
    if decision_type not in ALLOWED_DECISION_TYPES:
        raise HTTPException(400, "Invalid decision type")
    m = get_decision_models()
    Decision, Case = m["Decision"], m["Case"]
    Assignment, Event, Audit = m["Assignment"], m["Event"], m["Audit"]
    try:
        case = db.query(Case).filter(Case.case_id == case_id).one_or_none()
        if case is None:
            raise HTTPException(404, "Case not found")
        if case.case_status not in {"OPEN", "ASSIGNED", "UNDER_REVIEW"}:
            raise HTTPException(
                409, f"Case cannot receive a decision in status {case.case_status}")
        reviewer = ensure_reviewer(
            db, reviewer_id, reviewer_name, reviewer_email, department)
        if not reviewer.is_active:
            raise HTTPException(409, "Reviewer is inactive")
        assignment = (db.query(Assignment).filter(
            Assignment.case_id == case_id,
            Assignment.reviewer_id == reviewer.reviewer_id,
            Assignment.assignment_status == "ACTIVE").one_or_none())
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if assignment is None:
            assignment = Assignment(
                case_id=case_id, reviewer_id=reviewer.reviewer_id,
                assignment_status="ACTIVE", assigned_at=now,
                assigned_by=reviewer_email or "reviewer")
            db.add(assignment)
            db.flush()
        previous = (db.query(Decision).filter(
            Decision.case_id == case_id,
            Decision.decision_stage == "INITIAL")
            .order_by(Decision.decided_at.desc(),
                      Decision.decision_id.desc()).first())
        if previous and previous.decision_type != "REQUEST_MORE_EVIDENCE":
            raise HTTPException(409, "An initial decision already exists for this case")
        decision = Decision(
            case_id=case_id, reviewer_id=reviewer.reviewer_id,
            decision_type=decision_type, decision_stage="INITIAL",
            rationale=rationale.strip(), decided_at=now,
            supersedes_decision_id=previous.decision_id if previous else None)
        db.add(decision)
        db.flush()
        old_status = case.case_status
        if decision_type == "REQUEST_MORE_EVIDENCE":
            case.case_status = "UNDER_REVIEW"
        else:
            case.case_status = "DECIDED"
            assignment.assignment_status = "COMPLETED"
            assignment.ended_at = now
            assignment.end_reason = "Initial decision submitted"
        event_data = {
            "decision_id": decision.decision_id,
            "reviewer_id": reviewer.reviewer_id,
            "decision_type": decision_type, "decision_stage": "INITIAL",
            "previous_status": old_status, "new_status": case.case_status,
            "supersedes_decision_id": decision.supersedes_decision_id,
        }
        db.add(Event(
            case_id=case_id, event_type="DECISION_RECORDED",
            event_description=f"{decision_type} recorded for case {case_id}",
            actor_reference=str(reviewer.reviewer_id),
            event_data=event_data, occurred_at=now))
        if old_status != case.case_status:
            db.add(Event(
                case_id=case_id, event_type="CASE_STATUS_CHANGED",
                event_description=f"Case status changed from {old_status} to {case.case_status}",
                actor_reference=str(reviewer.reviewer_id),
                event_data=event_data, occurred_at=now))
        db.add(Audit(
            case_id=case_id, actor_type="REVIEWER",
            actor_reference=str(reviewer.reviewer_id),
            entity_type="DECISION", entity_reference=str(decision.decision_id),
            action="CREATE", event_data=event_data, created_at=now))
        result = {
            "decision_id": decision.decision_id, "case_id": case_id,
            "reviewer_id": reviewer.reviewer_id,
            "reviewer_name": reviewer.full_name,
            "decision_type": decision.decision_type,
            "decision_stage": decision.decision_stage,
            "rationale": decision.rationale, "decided_at": decision.decided_at,
            "supersedes_decision_id": decision.supersedes_decision_id,
            "case_status": case.case_status,
        }
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise