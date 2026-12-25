
import hashlib
import io
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_student
from app.database import get_db
from app.models import Assessment, Learner, SimilarityReport, Submission, User
from app.services.ai_similarity import (
    analyze_against_all_users, compare_two_texts, persist_analysis,
)
from app.services.llm_service import explain_similarity

router = APIRouter(prefix="/ai", tags=["Student"])


class AnalyzeIn(BaseModel):
    title: str = Field(default="Untitled submission", max_length=200)
    content_text: str = Field(min_length=30, max_length=100_000)
    assessment_id: int | None = None


class SubmitIn(AnalyzeIn):
    assessment_id: int | None = None


class SubmissionUpdate(BaseModel):
    title: str | None = None
    content_text: str | None = Field(default=None, min_length=30, max_length=100_000)
    assessment_id: int | None = None


def submission_view(db, sub: Submission):
    report = (db.query(SimilarityReport)
              .filter(SimilarityReport.submission_id == sub.submission_id)
              .order_by(SimilarityReport.generated_at.desc()).first())
    assessment = db.query(Assessment).filter(
        Assessment.assessment_id == sub.assessment_id).first()
    return {
        "submission_id": sub.submission_id,
        "title": sub.title or sub.content_reference,
        "content_text": sub.content_text,
        "assessment_id": sub.assessment_id,
        "assessment_title": assessment.title if assessment else None,
        "status": sub.status,
        "submitted_at": sub.submitted_at,
        "owner_user_id": sub.owner_user_id,
        "learner_id": sub.learner_id,
        "similarity_score": report.similarity_score if report else None,
        "report_category": report.report_category if report else None,
        "review_action": report.review_action if report else None,
        "report_id": report.report_id if report else None,
    }


def resolve_assessment(db, assessment_id):
    """Use given assessment, else first available, else create General one.

    Fresh system has no seed data, so first student submit must not fail
    only because admin has not created an assessment yet.
    """
    if assessment_id:
        assessment = db.query(Assessment).filter(
            Assessment.assessment_id == assessment_id).first()
        if assessment:
            return assessment
    assessment = db.query(Assessment).order_by(Assessment.assessment_id).first()
    if assessment:
        return assessment
    assessment = Assessment(
        assessment_code="GENERAL",
        title="General Submission",
        assessment_type="assignment",
        description="General student submission",
        due_date=datetime.utcnow() + timedelta(days=365),
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return assessment


def create_and_analyze(db, user, title, content_text, assessment_id):
    assessment = resolve_assessment(db, assessment_id)
    if not user.learner_id:
        raise HTTPException(400, "Your account has no student profile. Contact admin.")
    attempt = db.query(Submission).filter(
        Submission.learner_id == user.learner_id,
        Submission.assessment_id == assessment.assessment_id).count() + 1
    sub = Submission(
        submission_id=f"SUB-{uuid.uuid4().hex[:10].upper()}",
        learner_id=user.learner_id, assessment_id=assessment.assessment_id,
        submitted_at=datetime.utcnow(), content_reference=title.strip(),
        title=title.strip(), content_text=content_text.strip(),
        content_hash=hashlib.sha256(content_text.encode()).hexdigest(),
        attempt_number=attempt, status="PROCESSING", owner_user_id=user.user_id,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    result = analyze_against_all_users(db, content_text, owner_user_id=user.user_id,
                                       exclude_submission_id=sub.submission_id)
    result["llm_analysis"] = explain_similarity(content_text, result)
    report_id, case_id = persist_analysis(db, sub, result, actor=user.email)
    return sub, result, report_id, case_id


@router.post("/analyze")
def analyze(data: AnalyzeIn, user: User = Depends(require_student),
            db: Session = Depends(get_db)):
    result = analyze_against_all_users(db, data.content_text, owner_user_id=user.user_id)
    result["llm_analysis"] = explain_similarity(data.content_text, result)
    return result


@router.post("/submit", status_code=201)
def submit(data: SubmitIn, user: User = Depends(require_student),
           db: Session = Depends(get_db)):
    sub, result, report_id, case_id = create_and_analyze(
        db, user, data.title, data.content_text, data.assessment_id)
    return {"submission": submission_view(db, sub), "ai_result": result,
            "report_id": report_id, "case_id": case_id,
            "message": ("Flagged for review: a case was created."
                        if case_id else "Submitted. No review case needed.")}


@router.post("/upload-submit", status_code=201)
async def upload_submit(title: str = Form(""), assessment_id: str = Form(""),
                        file: UploadFile = File(...),
                        user: User = Depends(require_student),
                        db: Session = Depends(get_db)):
    raw = await file.read()
    if not title.strip():
        title = (file.filename or "Uploaded submission").rsplit(".", 1)[0].replace("_", " ")
    name = (file.filename or "").lower()
    allowed = (".txt", ".md", ".py", ".js", ".java", ".c", ".cpp", ".pdf")
    if not name.endswith(allowed):
        raise HTTPException(
            400, "Unsupported file type. Upload .txt, .md, a code file "
                 "(.py/.js/.java/.c/.cpp) or .pdf.")
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(400, "File is too large (maximum 5 MB).")
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
        except Exception:
            raise HTTPException(400, "Could not read this PDF. Try pasting the text instead.")
    else:
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise HTTPException(400, "Only .txt, .md, code files or .pdf are supported")
    if len(text.strip()) < 30:
        raise HTTPException(400, "File has too little readable text (minimum 30 characters)")
    _aid = int(assessment_id) if str(assessment_id).strip().isdigit() else None
    sub, result, report_id, case_id = create_and_analyze(
        db, user, title, text, _aid)
    return {"submission": submission_view(db, sub), "ai_result": result,
            "report_id": report_id, "case_id": case_id}


@router.get("/my-submissions")
def my_submissions(page: int = 1, page_size: int = 100,
                   user: User = Depends(require_student),
                   db: Session = Depends(get_db)):
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    query = db.query(Submission).filter(Submission.owner_user_id == user.user_id)
    total = query.count()
    rows = (query.order_by(Submission.submitted_at.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": total, "page": page, "page_size": page_size,
            "items": [submission_view(db, r) for r in rows]}


def owned_submission(db, submission_id, user):
    sub = db.query(Submission).filter(
        Submission.submission_id == submission_id).first()
    if not sub:
        raise HTTPException(404, "Submission not found")
    if sub.owner_user_id != user.user_id:
        raise HTTPException(403, "You can only change your own submissions")
    return sub


@router.put("/my-submissions/{submission_id}")
def update_my_submission(submission_id: str, data: SubmissionUpdate,
                         user: User = Depends(require_student),
                         db: Session = Depends(get_db)):
    sub = owned_submission(db, submission_id, user)
    if data.title:
        sub.title = data.title.strip()
        sub.content_reference = data.title.strip()
    if data.assessment_id:
        sub.assessment_id = data.assessment_id
    if data.content_text:
        sub.content_text = data.content_text.strip()
        sub.content_hash = hashlib.sha256(data.content_text.encode()).hexdigest()
    db.commit()
    result = analyze_against_all_users(
        db, sub.content_text or "", owner_user_id=sub.owner_user_id,
        exclude_submission_id=sub.submission_id)
    result["llm_analysis"] = explain_similarity(sub.content_text or "", result)
    report_id, case_id = persist_analysis(db, sub, result, actor=user.email)
    return {"submission": submission_view(db, sub), "ai_result": result,
            "report_id": report_id, "case_id": case_id}


@router.delete("/my-submissions/{submission_id}")
def delete_my_submission(submission_id: str,
                         user: User = Depends(require_student),
                         db: Session = Depends(get_db)):
    sub = owned_submission(db, submission_id, user)
    from app.models import (Appeal, AppealReview, AuditLog, Case, CaseEvidence,
                            CaseEvent, Decision, EvidenceItem, ReportMatch,
                            ReviewerAssignment)
    reports = db.query(SimilarityReport).filter(
        SimilarityReport.submission_id == submission_id).all()
    for report in reports:
        db.query(ReportMatch).filter(ReportMatch.report_id == report.report_id).delete()
        cases = db.query(Case).filter(Case.report_id == report.report_id).all()
        for case in cases:
            for appeal in db.query(Appeal).filter(Appeal.case_id == case.case_id).all():
                db.query(AppealReview).filter(
                    AppealReview.appeal_id == appeal.appeal_id).delete()
                db.delete(appeal)
            db.query(Decision).filter(Decision.case_id == case.case_id).delete()
            db.query(ReviewerAssignment).filter(
                ReviewerAssignment.case_id == case.case_id).delete()
            db.query(AuditLog).filter(AuditLog.case_id == case.case_id).delete()
            links = db.query(CaseEvidence).filter(CaseEvidence.case_id == case.case_id).all()
            for link in links:
                db.query(EvidenceItem).filter(
                    EvidenceItem.evidence_id == link.evidence_id).delete()
            db.query(CaseEvidence).filter(CaseEvidence.case_id == case.case_id).delete()
            db.query(CaseEvent).filter(CaseEvent.case_id == case.case_id).delete()
            db.delete(case)
        db.delete(report)
    db.delete(sub)
    db.commit()
    return {"message": f"Submission {submission_id} deleted"}


@router.post("/submissions/{submission_id}/reanalyze")
def reanalyze(submission_id: str, user: User = Depends(require_student),
              db: Session = Depends(get_db)):
    sub = owned_submission(db, submission_id, user)
    result = analyze_against_all_users(
        db, sub.content_text or "", owner_user_id=sub.owner_user_id,
        exclude_submission_id=sub.submission_id)
    result["llm_analysis"] = explain_similarity(sub.content_text or "", result)
    report_id, case_id = persist_analysis(db, sub, result, actor=user.email)
    return {"submission": submission_view(db, sub), "ai_result": result,
            "report_id": report_id, "case_id": case_id}


class CompareIn(BaseModel):
    text_a: str = Field(min_length=30, max_length=100_000)
    text_b: str = Field(min_length=30, max_length=100_000)


@router.post("/compare")
def compare(data: CompareIn, _: User = Depends(require_student)):
    result = compare_two_texts(data.text_a, data.text_b)
    fake = {"overall_score": result["overall_score"], "category": result["category"],
            "matches": [{"matched_learner_name": "Text B",
                         "matched_sentences": result["matched_sentences"]}]}
    result["llm_analysis"] = explain_similarity(data.text_a, fake)
    return result


@router.get("/corpus-stats")
def corpus_stats(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    subs = (db.query(Submission)
            .filter(Submission.content_text.isnot(None), Submission.content_text != "")
            .order_by(Submission.submitted_at.desc()).all())
    latest = []
    for sub in subs[:8]:
        owner = (db.query(User).filter(User.user_id == sub.owner_user_id).first()
                 if sub.owner_user_id else None)
        learner = db.query(Learner).filter(Learner.learner_id == sub.learner_id).first()
        latest.append({
            "submission_id": sub.submission_id,
            "title": sub.title or sub.content_reference,
            "submitted_by": owner.full_name if owner else (learner.full_name if learner else "Unknown"),
            "submitted_at": sub.submitted_at,
        })
    return {
        "total_users": db.query(User).count(),
        "total_submissions": len(subs),
        "distinct_submitters": len({s.owner_user_id or f"learner-{s.learner_id}" for s in subs}),
        "latest_submissions": latest,
    }