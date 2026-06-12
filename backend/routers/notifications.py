from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user
from backend.services import NotificationService
from backend.utils.logger import write_audit_log

router = APIRouter(prefix="/api/notifications", tags=["通知中心"])


@router.get("")
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    is_read: bool = Query(None),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = NotificationService(db)
    items = service.get_user_notifications(
        user_id=current_user.id,
        is_read=is_read,
        limit=page_size,
        skip=(page - 1) * page_size,
    )

    total_query = db.query(models.Notification).filter(
        (models.Notification.user_id == current_user.id) |
        (models.Notification.user_id.is_(None))
    )
    if is_read is not None:
        total_query = total_query.filter(models.Notification.is_read == is_read)
    total = total_query.count()

    unread_count = db.query(models.Notification).filter(
        (models.Notification.user_id == current_user.id) |
        (models.Notification.user_id.is_(None)),
        models.Notification.is_read == False,
    ).count()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "notify_type": n.notify_type,
                "severity": n.severity.value if n.severity else None,
                "ticket_id": n.ticket_id,
                "is_read": n.is_read,
                "is_pushed": n.is_pushed,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }


@router.post("/{notification_id}/read")
def mark_as_read(
    notification_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = NotificationService(db)
    success = service.mark_as_read(notification_id, current_user.id)
    if not success:
        return {"success": False, "message": "通知不存在或无权限"}
    db.commit()
    return {"success": True}


@router.post("/read-all")
def mark_all_as_read(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = NotificationService(db)
    count = service.mark_all_as_read(current_user.id)
    db.commit()
    return {"success": True, "marked_count": count}
