from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(300), nullable=False)
    role: Mapped[str] = mapped_column(String(30), default="student", nullable=False)  # student|reviewer|admin
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    learner_id: Mapped[int | None] = mapped_column(ForeignKey("learners.learner_id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(20), default="approved", nullable=False)  # approved|pending|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Learner(Base):
    __tablename__ = "learners"
    learner_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Assessment(Base):
    __tablename__ = "assessments"
    assessment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class Reviewer(Base):
    __tablename__ = "reviewers"
    reviewer_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reviewer_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False)
    max_active_cases: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class IntegrityRule(Base):
    __tablename__ = "integrity_rules"
    rule_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    minimum_score: Mapped[float] = mapped_column(Float, nullable=False)
    maximum_score: Mapped[float] = mapped_column(Float, nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    rule_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class Submission(Base):
    __tablename__ = "submissions"
    submission_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.learner_id"), nullable=False)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.assessment_id"), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    content_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="SUBMITTED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)


class SimilarityReport(Base):
    __tablename__ = "similarity_reports"
    report_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.submission_id"), nullable=False)
    evaluated_rule_id: Mapped[str | None] = mapped_column(ForeignKey("integrity_rules.rule_id"), nullable=True)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    matched_source_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    report_category: Mapped[str] = mapped_column(String(30), nullable=False)
    review_action: Mapped[str] = mapped_column(String(30), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    generator_version: Mapped[str] = mapped_column(String(30), default="similarity-check", nullable=False)
    llm_verdict: Mapped[str | None] = mapped_column(Text, nullable=True)


class Case(Base):
    __tablename__ = "cases"
    case_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.submission_id"), nullable=False)
    report_id: Mapped[str] = mapped_column(ForeignKey("similarity_reports.report_id"), unique=True, nullable=False)
    rule_id: Mapped[str] = mapped_column(ForeignKey("integrity_rules.rule_id"), nullable=False)
    case_status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    evidence_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    evidence_type: Mapped[str] = mapped_column(String(30), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    added_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class CaseEvidence(Base):
    __tablename__ = "case_evidence"
    case_evidence_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence_items.evidence_id"), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class ReviewerConflict(Base):
    __tablename__ = "reviewer_conflicts"
    conflict_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.reviewer_id"), nullable=False)
    learner_id: Mapped[int | None] = mapped_column(ForeignKey("learners.learner_id"), nullable=True)
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessments.assessment_id"), nullable=True)
    conflict_type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class ReviewerAssignment(Base):
    __tablename__ = "reviewer_assignments"
    assignment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.reviewer_id"), nullable=False)
    assignment_status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    assigned_by: Mapped[str] = mapped_column(String(100), nullable=False)
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReportMatch(Base):
    __tablename__ = "report_matches"
    match_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("similarity_reports.report_id"), nullable=False)
    match_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    match_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    match_type: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    matched_submission_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    matched_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matched_learner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)


class Decision(Base):
    __tablename__ = "decisions"
    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.reviewer_id"), nullable=False)
    decision_type: Mapped[str] = mapped_column(String(40), nullable=False)
    decision_stage: Mapped[str] = mapped_column(String(20), default="INITIAL", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    supersedes_decision_id: Mapped[int | None] = mapped_column(ForeignKey("decisions.decision_id"), nullable=True)


class Appeal(Base):
    __tablename__ = "appeals"
    appeal_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    original_decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.decision_id"), nullable=False)
    submitted_by_learner_id: Mapped[int] = mapped_column(ForeignKey("learners.learner_id"), nullable=False)
    appeal_reason: Mapped[str] = mapped_column(Text, nullable=False)
    appeal_status: Mapped[str] = mapped_column(String(30), default="SUBMITTED", nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(30), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AppealReview(Base):
    __tablename__ = "appeal_reviews"
    appeal_review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    appeal_id: Mapped[str] = mapped_column(ForeignKey("appeals.appeal_id"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.reviewer_id"), nullable=False)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class CaseEvent(Base):
    __tablename__ = "case_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_description: Mapped[str] = mapped_column(Text, nullable=False)
    actor_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    event_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.case_id"), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    event_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)