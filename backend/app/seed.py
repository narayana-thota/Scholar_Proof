"""Idempotent demo seed: accounts, assessments, reviewers and sample
submissions from different users so AI similarity works on first login.

Demo logins (change before any real deployment):
  admin@integrity.local    / Admin@123
  reviewer@integrity.local / Reviewer@123
  student@integrity.local  / Student@123
"""
import hashlib
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.api.v1.auth import create_user
from app.models import (
    Assessment, Case, Decision, Learner, Reviewer, ReviewerAssignment,
    Submission, User,
)
from app.services.ai_similarity import analyze_against_all_users, ensure_rule, persist_analysis

TEXT_A = (
    "Machine learning is a branch of artificial intelligence that allows computers "
    "to learn patterns from data without being explicitly programmed for every task. "
    "Supervised learning uses labelled examples to train a model that can predict "
    "outcomes for new unseen data. Classification predicts a category while regression "
    "predicts a continuous numeric value. Overfitting happens when a model memorises "
    "the training data instead of learning general patterns, so validation data and "
    "regularisation are used to improve generalisation to real world problems."
)
TEXT_B = (
    "Machine learning is a branch of artificial intelligence that lets computers "
    "learn patterns from data without being explicitly programmed for every task. "
    "Supervised learning uses labelled examples to train a model that can predict "
    "outcomes for new unseen data. Classification predicts a category while regression "
    "predicts a continuous numeric value. Overfitting happens when a model memorises "
    "the training data instead of learning general patterns, so validation data and "
    "regularisation improve generalisation to real world problems."
)
TEXT_C = (
    "FastAPI is a modern Python web framework for building APIs quickly. It uses "
    "type hints and Pydantic models to validate request data automatically and "
    "generates interactive Swagger documentation. Dependency injection keeps database "
    "sessions and authentication logic clean and reusable across endpoints. Because "
    "FastAPI is built on Starlette and supports async functions, it can handle many "
    "concurrent requests efficiently, which makes it popular for backend services."
)
TEXT_D = (
    "Photosynthesis is the process by which green plants convert sunlight, water "
    "and carbon dioxide into glucose and oxygen. Chlorophyll inside chloroplasts "
    "absorbs light energy that drives the light dependent reactions. The Calvin "
    "cycle then fixes carbon into sugar molecules that the plant uses for growth. "
    "This process sustains nearly all life on Earth by producing the oxygen in "
    "the atmosphere and forming the base of most food chains in every ecosystem."
)


def seed_if_empty(db: Session):
    if db.query(User).first():
        return
    ensure_rule(db)
    db.commit()

    admin = create_user(db, "System Admin", "admin@integrity.local",
                        "Admin@123", "admin", "Computer Science")
    reviewer_user = create_user(db, "Riya Reviewer", "reviewer@integrity.local",
                                "Reviewer@123", "reviewer", "Computer Science")
    student = create_user(db, "Demo Student", "student@integrity.local",
                          "Student@123", "student", "Computer Science")
    others = [
        create_user(db, "Ananya Sharma", "ananya@student.local", "Student@123",
                    "student", "Computer Science"),
        create_user(db, "Rahul Verma", "rahul@student.local", "Student@123",
                    "student", "Computer Science"),
        create_user(db, "Sneha Patel", "sneha@student.local", "Student@123",
                    "student", "Information Technology"),
        create_user(db, "Arjun Nair", "arjun@student.local", "Student@123",
                    "student", "Biotechnology"),
    ]

    assessments = [
        Assessment(assessment_code="ASM-ML-01", title="Machine Learning Basics Essay",
                   assessment_type="ASSIGNMENT",
                   description="Explain supervised learning, overfitting and validation.",
                   due_date=datetime.utcnow() + timedelta(days=14)),
        Assessment(assessment_code="ASM-API-01", title="FastAPI Backend Project Report",
                   assessment_type="PROJECT",
                   description="Describe your FastAPI design, auth and database choices.",
                   due_date=datetime.utcnow() + timedelta(days=21)),
        Assessment(assessment_code="ASM-BIO-01", title="Photosynthesis Short Note",
                   assessment_type="ASSIGNMENT",
                   description="Explain photosynthesis and the Calvin cycle.",
                   due_date=datetime.utcnow() + timedelta(days=10)),
    ]
    db.add_all(assessments)
    reviewers = [
        Reviewer(reviewer_code="REV-001", full_name="Riya Reviewer",
                 email="reviewer@integrity.local", role="REVIEWER",
                 department="Computer Science", max_active_cases=10),
        Reviewer(reviewer_code="REV-002", full_name="Prof. Kavitha Rao",
                 email="kavitha@integrity.local", role="INSTRUCTOR",
                 department="Computer Science", max_active_cases=8),
        Reviewer(reviewer_code="REV-003", full_name="System Admin",
                 email="admin@integrity.local", role="ADMIN",
                 department="Computer Science", max_active_cases=10),
    ]
    db.add_all(reviewers)
    db.commit()
    for a in assessments:
        db.refresh(a)

    samples = [
        (others[0], assessments[0], "Machine Learning Basics - Ananya", TEXT_A),
        (others[1], assessments[0], "ML Concepts - Rahul", TEXT_B),
        (others[2], assessments[1], "FastAPI Report - Sneha", TEXT_C),
        (others[3], assessments[2], "Photosynthesis Note - Arjun", TEXT_D),
    ]
    created = []
    for i, (user, assessment, title, text) in enumerate(samples, start=1):
        sub = Submission(
            submission_id=f"SUB-SEED-{i:03d}", learner_id=user.learner_id,
            assessment_id=assessment.assessment_id,
            submitted_at=datetime.utcnow() - timedelta(days=2),
            content_reference=title, title=title, content_text=text,
            content_hash=hashlib.sha256(text.encode()).hexdigest(),
            attempt_number=1, status="SUBMITTED", owner_user_id=user.user_id,
        )
        db.add(sub)
        created.append(sub)
    db.commit()

    # Run the real AI engine over seed data so reports/cases exist immediately.
    for sub in created:
        result = analyze_against_all_users(
            db, sub.content_text, owner_user_id=sub.owner_user_id,
            exclude_submission_id=sub.submission_id)
        persist_analysis(db, sub, result, actor="seed")

    case = db.query(Case).first()
    if case:
        db.add(ReviewerAssignment(
            case_id=case.case_id, reviewer_id=reviewers[0].reviewer_id,
            assignment_status="ACTIVE", assigned_by="admin@integrity.local"))
        case.case_status = "UNDER_REVIEW"
        db.commit()
