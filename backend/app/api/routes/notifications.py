from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.system import Notification
from app.models.user import User
from app.services.notification_service import sync_notifications

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/unread-count")
def get_unread_count(
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    def _count():
        count = (
            db.scalar(
                select(func.count(Notification.id)).where(
                    Notification.is_read.is_(False),
                    Notification.is_dismissed.is_(False),
                )
            )
            or 0
        )
        return {"unread_count": count}

    return cached_call("notifications:unread_count", _count, ttl=20.0)


@router.get("")
def list_notifications(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    items = sync_notifications(db)
    return {
        "unread_count": sum(1 for n in items if not n.is_read),
        "notifications": [
            {
                "id": n.id,
                "category": n.category,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "entity_type": n.entity_type,
                "entity_id": n.entity_id,
                "due_date": n.due_date,
                "is_read": n.is_read,
            }
            for n in items
        ],
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    item = db.get(Notification, notification_id)
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    item.is_read = True
    db.commit()
    return {"message": "Marked as read"}


@router.post("/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    items = sync_notifications(db)
    for n in items:
        n.is_read = True
    db.commit()
    return {"message": "All notifications marked as read"}


@router.post("/{notification_id}/dismiss")
def dismiss_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    item = db.get(Notification, notification_id)
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    item.is_dismissed = True
    db.commit()
    return {"message": "Notification dismissed"}
