import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_admin
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import Learner, User

router = APIRouter(prefix="/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=6, max_length=128)
    department: str = "Computer Science"
    role: str = "student"  # student or reviewer only; admin is never public


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    full_name: str | None = None
    department: str | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class AdminUserIn(BaseModel):
    full_name: str
    email: str
    password: str = Field(min_length=6)
    role: str = "student"
    department: str = "Computer Science"


class AdminUserUpdate(BaseModel):
    full_name: str | None = None
    role: str | None = None
    department: str | None = None
    is_active: bool | None = None


def public_user(user: User):
    return {
        "user_id": user.user_id, "full_name": user.full_name, "email": user.email,
        "role": user.role, "department": user.department,
        "learner_id": user.learner_id, "is_active": user.is_active,
        "approval_status": user.approval_status,
        "created_at": user.created_at,
    }


def create_user(db, full_name, email, password, role, department,
                approval_status="approved"):
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address")
    if role not in {"student", "reviewer", "admin"}:
        raise HTTPException(400, "role must be student, reviewer or admin")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists. Please login.")
    learner = db.query(Learner).filter(Learner.email == email).first()
    if not learner:
        learner = Learner(
            learner_code=f"LRN-{uuid.uuid4().hex[:8].upper()}",
            full_name=full_name.strip(), email=email, department=department,
        )
        db.add(learner)
        db.flush()
    user = User(
        full_name=full_name.strip(), email=email,
        hashed_password=hash_password(password), role=role,
        department=department, learner_id=learner.learner_id,
        approval_status=approval_status,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def token_response(user):
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": public_user(user),
    }


@router.post("/register", status_code=201, tags=["Auth"])
def register(data: RegisterIn, db: Session = Depends(get_db)):
    # Public register: student or reviewer only. Admin can never be self-created.
    role = data.role.strip().lower()
    if role not in {"student", "reviewer"}:
        raise HTTPException(400, "role must be student or reviewer")
    # Reviewer account stays pending until admin approves.
    approval_status = "pending" if role == "reviewer" else "approved"
    user = create_user(db, data.full_name, data.email, data.password,
                       role, data.department, approval_status)
    if role == "reviewer":
        message = "Reviewer account created. Please wait for admin approval before login."
    else:
        message = "Account created successfully. Please login."
    # Registration does NOT log the user in. Frontend redirects to Login.
    return {"message": message, "user": public_user(user)}


@router.post("/login", tags=["Auth"])
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.strip().lower()).first()
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account is inactive. Contact admin.")
    if user.approval_status == "pending":
        raise HTTPException(403, "Your reviewer account is waiting for admin approval.")
    if user.approval_status == "rejected":
        raise HTTPException(403, "Your reviewer account was rejected by admin.")
    return token_response(user)


@router.get("/me", tags=["Auth"])
def me(user: User = Depends(get_current_user)):
    return public_user(user)


@router.put("/me", tags=["Auth"])
def update_me(data: ProfileIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    if data.full_name:
        user.full_name = data.full_name.strip()
    if data.department:
        user.department = data.department.strip()
    db.commit()
    db.refresh(user)
    return public_user(user)


@router.put("/me/password", tags=["Auth"])
def change_password(data: PasswordIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(400, "Current password is wrong")
    user.hashed_password = hash_password(data.new_password)
    db.commit()
    return {"message": "Password updated. Login again with the new password."}


# ---- Admin user management ----
@router.get("/users", tags=["Admin"])
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"total": db.query(User).count(),
            "users": [public_user(u) for u in db.query(User).order_by(User.user_id).all()]}


@router.get("/users/pending-reviewers", tags=["Admin"])
def list_pending_reviewers(_: User = Depends(require_admin),
                           db: Session = Depends(get_db)):
    reviewers = (db.query(User)
                 .filter(User.role == "reviewer",
                         User.approval_status == "pending")
                 .order_by(User.user_id).all())
    return {"total": len(reviewers),
            "users": [public_user(u) for u in reviewers]}


@router.post("/users/{user_id}/approve", tags=["Admin"])
def approve_reviewer(user_id: int, _: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    user.approval_status = "approved"
    user.is_active = True
    db.commit()
    db.refresh(user)
    return {"message": f"Reviewer {user.email} approved", "user": public_user(user)}


@router.post("/users/{user_id}/reject", tags=["Admin"])
def reject_reviewer(user_id: int, _: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    user.approval_status = "rejected"
    db.commit()
    db.refresh(user)
    return {"message": f"Reviewer {user.email} rejected", "user": public_user(user)}


@router.post("/users", status_code=201, tags=["Admin"])
def admin_create_user(data: AdminUserIn, _: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    return public_user(create_user(db, data.full_name, data.email, data.password,
                                   data.role, data.department))


@router.put("/users/{user_id}", tags=["Admin"])
def admin_update_user(user_id: int, data: AdminUserUpdate,
                      _: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "role" and value not in {"student", "reviewer", "admin"}:
            raise HTTPException(400, "Invalid role")
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return public_user(user)


@router.delete("/users/{user_id}", tags=["Admin"])
def admin_delete_user(user_id: int, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    if admin.user_id == user_id:
        raise HTTPException(400, "You cannot delete your own admin account")
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    user.is_active = False
    db.commit()
    return {"message": f"User {user.email} deactivated"}