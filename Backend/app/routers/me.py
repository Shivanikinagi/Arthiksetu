"""The signed-in worker's own profile."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import get_current_user
from app.db import get_db
from app.models import User
from app.schemas import UserOut, UserUpdate

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserOut)
def read_me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("", response_model=UserOut)
def update_me(
    changes: UserUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    updates = changes.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(user, field, value)
    record_event(db, user.id, "user.updated", "user", user.id, {"fields": sorted(updates)})
    db.add(user)
    db.commit()
    return user
