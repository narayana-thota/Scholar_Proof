from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models import User
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Student"])


@router.get("/summary")
def get_dashboard_summary(user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    # Student sees own numbers. Reviewer/Admin sees school numbers.
    return dashboard_service.get_dashboard_summary(db, user)