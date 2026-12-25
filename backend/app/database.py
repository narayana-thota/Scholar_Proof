import os
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_ROOT / ".env")


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.getenv("MYSQL_USER", "").strip()
    database = os.getenv("MYSQL_DATABASE", "").strip()
    if user and database:
        password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
        host = os.getenv("MYSQL_HOST", "127.0.0.1")
        port = os.getenv("MYSQL_PORT", "3306")
        return f"mysql+pymysql://{quote_plus(user)}:{password}@{host}:{port}/{database}"
    return f"sqlite:///{BACKEND_ROOT / 'academic_integrity.db'}"


DATABASE_URL = _database_url()
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(
    DATABASE_URL, pool_pre_ping=True, connect_args=connect_args,
    pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "10")),
    pool_recycle=int(os.getenv("DB_POOL_RECYCLE_SECONDS", "1800")),
) if not DATABASE_URL.startswith("sqlite") else create_engine(
    DATABASE_URL, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()
Base.classes = SimpleNamespace()


def init_database() -> None:
    from app import models

    Base.classes = SimpleNamespace(
        users=models.User, learners=models.Learner, assessments=models.Assessment,
        reviewers=models.Reviewer, integrity_rules=models.IntegrityRule,
        submissions=models.Submission, similarity_reports=models.SimilarityReport,
        cases=models.Case, evidence_items=models.EvidenceItem,
        case_evidence=models.CaseEvidence, reviewer_conflicts=models.ReviewerConflict,
        reviewer_assignments=models.ReviewerAssignment, report_matches=models.ReportMatch,
        decisions=models.Decision, appeals=models.Appeal,
        appeal_reviews=models.AppealReview, case_events=models.CaseEvent,
        audit_logs=models.AuditLog,
    )
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
    _ensure_indexes()


def _add_missing_columns():
    # Lightweight migration: add new columns to pre-existing tables so an
    # older SQLite/MySQL database (e.g. Docker volume) keeps working.
    from sqlalchemy import inspect as sa_inspect, text
    inspector = sa_inspect(engine)
    wanted = {
        "users": {"approval_status": "VARCHAR(20) DEFAULT 'approved'"},
        "submissions": {"title": "VARCHAR(200)", "content_text": "TEXT",
                        "owner_user_id": "INTEGER"},
        "similarity_reports": {"llm_verdict": "TEXT"},
        "report_matches": {"matched_submission_id": "VARCHAR(40)",
                           "matched_user_id": "INTEGER",
                           "matched_learner_name": "VARCHAR(120)"},
    }
    with engine.begin() as conn:
        for table, columns in wanted.items():
            if table not in inspector.get_table_names():
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def _ensure_indexes():
    from sqlalchemy import text
    indexes = [
        ("ix_submissions_owner", "submissions", "owner_user_id"),
        ("ix_submissions_learner", "submissions", "learner_id"),
        ("ix_reports_submission", "similarity_reports", "submission_id"),
        ("ix_cases_submission", "cases", "submission_id"),
        ("ix_cases_status", "cases", "case_status"),
        ("ix_appeals_learner", "appeals", "submitted_by_learner_id"),
        ("ix_decisions_case", "decisions", "case_id"),
    ]
    for name, table, column in indexes:
        try:
            with engine.begin() as conn:
                conn.execute(text(
                    f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({column})"))
        except Exception:
            pass


def reflect_database() -> None:
    init_database()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()