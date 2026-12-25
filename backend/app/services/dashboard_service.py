from sqlalchemy import func

from app.database import Base


def get_models():
    return {
        "Learner": Base.classes.learners,
        "Assessment": Base.classes.assessments,
        "Submission": Base.classes.submissions,
        "Report": Base.classes.similarity_reports,
        "Case": Base.classes.cases,
        "Evidence": Base.classes.evidence_items,
        "Reviewer": Base.classes.reviewers,
        "Assignment": Base.classes.reviewer_assignments,
        "Decision": Base.classes.decisions,
        "Appeal": Base.classes.appeals,
        "AppealReview": Base.classes.appeal_reviews,
    }


def count_rows(db, model):
    return db.query(func.count()).select_from(model).scalar() or 0


def grouped_counts(db, model, column):
    rows = (
        db.query(column, func.count())
        .group_by(column)
        .all()
    )
    return {
        str(key) if key is not None else "UNSPECIFIED": count
        for key, count in rows
    }


def get_dashboard_summary(db, user=None):
    # Students see ONLY their own numbers. Staff see system totals.
    # The 4 seed submissions belong to demo users, so a brand-new
    # student correctly starts at 0, not 4.
    if user is not None and user.role == "student":
        return _student_summary(db, user)
    m = get_models()

    active_assignment = m["Assignment"].assignment_status == "ACTIVE"

    reviewer_workload = (
        db.query(
            m["Reviewer"].reviewer_id,
            m["Reviewer"].reviewer_code,
            m["Reviewer"].full_name,
            m["Reviewer"].max_active_cases,
            func.count(m["Assignment"].assignment_id).label("active_cases"),
        )
        .outerjoin(
            m["Assignment"],
            (m["Reviewer"].reviewer_id == m["Assignment"].reviewer_id)
            & active_assignment,
        )
        .filter(m["Reviewer"].is_active == True)
        .group_by(
            m["Reviewer"].reviewer_id,
            m["Reviewer"].reviewer_code,
            m["Reviewer"].full_name,
            m["Reviewer"].max_active_cases,
        )
        .order_by(func.count(m["Assignment"].assignment_id).desc())
        .limit(10)
        .all()
    )

    total_cases = count_rows(db, m["Case"])
    closed_cases = (
        db.query(func.count())
        .select_from(m["Case"])
        .filter(m["Case"].case_status == "CLOSED")
        .scalar() or 0
    )

    return {
        "scope": "staff",
        "totals": {
            "learners": count_rows(db, m["Learner"]),
            "assessments": count_rows(db, m["Assessment"]),
            "submissions": count_rows(db, m["Submission"]),
            "similarity_reports": count_rows(db, m["Report"]),
            "cases": total_cases,
            "evidence_items": count_rows(db, m["Evidence"]),
            "reviewers": count_rows(db, m["Reviewer"]),
            "decisions": count_rows(db, m["Decision"]),
            "appeals": count_rows(db, m["Appeal"]),
            "appeal_reviews": count_rows(db, m["AppealReview"]),
        },
        "case_metrics": {
            "by_status": grouped_counts(
                db, m["Case"], m["Case"].case_status
            ),
            "by_priority": grouped_counts(
                db, m["Case"], m["Case"].priority
            ),
            "closed": closed_cases,
            "not_closed": total_cases - closed_cases,
        },
        "decision_metrics": {
            "by_type": grouped_counts(
                db, m["Decision"], m["Decision"].decision_type
            ),
            "by_stage": grouped_counts(
                db, m["Decision"], m["Decision"].decision_stage
            ),
        },
        "appeal_metrics": {
            "by_status": grouped_counts(
                db, m["Appeal"], m["Appeal"].appeal_status
            ),
            "by_outcome": grouped_counts(
                db, m["Appeal"], m["Appeal"].outcome
            ),
        },
        "reviewer_workload": [
            {
                "reviewer_id": row.reviewer_id,
                "reviewer_code": row.reviewer_code,
                "name": row.full_name,
                "active_cases": row.active_cases,
                "max_active_cases": row.max_active_cases,
                "capacity_remaining": max(
                    0, row.max_active_cases - row.active_cases
                ),
            }
            for row in reviewer_workload
        ],
    }


def _student_summary(db, user):
    m = get_models()
    Sub, Rep, Case = m["Submission"], m["Report"], m["Case"]
    Dec, App = m["Decision"], m["Appeal"]
    mine = (Sub.owner_user_id == user.user_id) | (Sub.learner_id == user.learner_id)
    my_subs = db.query(func.count()).select_from(Sub).filter(mine).scalar() or 0
    corpus = count_rows(db, Sub)
    my_reports = (db.query(func.count()).select_from(Rep)
                  .join(Sub, Rep.submission_id == Sub.submission_id)
                  .filter(mine).scalar() or 0)
    case_q = (db.query(Case).join(Sub, Case.submission_id == Sub.submission_id)
              .filter(mine))
    my_cases = case_q.count()
    closed = case_q.filter(Case.case_status == "CLOSED").count()
    by_priority = {}
    for c in case_q.all():
        by_priority[c.priority] = by_priority.get(c.priority, 0) + 1
    my_decisions = (db.query(func.count()).select_from(Dec)
                    .join(Case, Dec.case_id == Case.case_id)
                    .join(Sub, Case.submission_id == Sub.submission_id)
                    .filter(mine).scalar() or 0)
    my_appeals = (db.query(func.count()).select_from(App)
                  .filter(App.submitted_by_learner_id == user.learner_id)
                  .scalar() or 0)
    return {
        "scope": "student",
        "user": {"full_name": user.full_name, "role": user.role},
        "totals": {
            "learners": 1,
            "assessments": count_rows(db, m["Assessment"]),
            "submissions": my_subs,
            "corpus_submissions": corpus,
            "similarity_reports": my_reports,
            "cases": my_cases,
            "evidence_items": 0,
            "reviewers": count_rows(db, m["Reviewer"]),
            "decisions": my_decisions,
            "appeals": my_appeals,
            "appeal_reviews": 0,
        },
        "case_metrics": {"by_status": {}, "by_priority": by_priority,
                         "closed": closed, "not_closed": my_cases - closed},
        "decision_metrics": {"by_type": {}, "by_stage": {}},
        "appeal_metrics": {"by_status": {}, "by_outcome": {}},
        "reviewer_workload": [],
    }
