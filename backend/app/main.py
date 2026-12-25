from contextlib import asynccontextmanager

import os
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import appeals, case_evidence, dashboard, history
from app.api.ai import router as ai_router
from app.api.auth import router as auth_router
from app.api.cases import router as cases_router
from app.api.crud import router as crud_router
from app.api.decisions import router as decisions_router
from app.api.evidence import router as evidence_router
from app.api.reviewers import router as reviewers_router
from app.api.similarity_reports import router as similarity_reports_router
from app.api.submissions import router as submissions_router
from app.api.system import router as system_router
from app.core.deps import get_current_user
from app.core.security import hash_password
from app.database import SessionLocal, get_db, init_database
from app.models import Learner, User


def create_first_admin(db: Session):
    """Create the first admin from .env only when no admin exists."""
    if db.query(User).filter(User.role == "admin").first():
        return
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not email or not password:
        return
    learner = db.query(Learner).filter(Learner.email == email).first()
    if not learner:
        learner = Learner(
            learner_code=f"LRN-{uuid.uuid4().hex[:8].upper()}",
            full_name="Admin", email=email, department="Administration",
        )
        db.add(learner)
        db.flush()
    db.add(User(
        full_name="Admin", email=email,
        hashed_password=hash_password(password), role="admin",
        department="Administration", learner_id=learner.learner_id,
        approval_status="approved",
    ))
    db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    db = SessionLocal()
    try:
        create_first_admin(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="ScholarProof",
    description="Evidence-based academic integrity for original student work.",
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Auth", "description": "Register and login"},
        {"name": "Student", "description": "Student submission, result and appeal"},
        {"name": "Reviewer", "description": "Reviewer case checking and judgement"},
        {"name": "Admin", "description": "Admin approval and school management"},
    ],
)

_cors = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:5174,http://127.0.0.1:5174")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    return JSONResponse(status_code=500,
                        content={"detail": "Internal server error. Please retry."})


# Auth first, then Student, Reviewer and Admin routes.
app.include_router(auth_router, prefix="/api")
protected = [Depends(get_current_user)]
for router in [
    ai_router, appeals.router, dashboard.router, crud_router,
    cases_router, decisions_router, submissions_router,
    similarity_reports_router, evidence_router, case_evidence.router,
    history.router, reviewers_router, system_router,
]:
    app.include_router(router, prefix="/api", dependencies=protected)


@app.get("/", tags=["Admin"])
def root():
    return {"message": "ScholarProof is running", "docs": "/docs"}



@app.get("/health", tags=["Admin"])
def health():
    return {"status": "healthy"}


@app.get("/health/db", tags=["Admin"])
def database_health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="Database connection failed")