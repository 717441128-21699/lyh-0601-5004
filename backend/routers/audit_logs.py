from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta

from backend.database import get_db
from backend import models
from backend.auth import get_current_user, require_roles

router = APIRouter(prefix="/api/audit-logs", tags=["审计日志"])


@router.get("")
def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    log_type: Optional[models.LogType] = None,
    log_level: Optional[models.LogLevel] = None,
    username: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.AUDITOR)),
    db: Session = Depends(get_db),
):
    query = db.query(models.AuditLog)
    if log_type:
        query = query.filter(models.AuditLog.log_type == log_type)
    if log_level:
        query = query.filter(models.AuditLog.log_level == log_level)
    if username:
        query = query.filter(models.AuditLog.username.contains(username))
    if start_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        query = query.filter(models.AuditLog.created_at >= start_dt)
    if end_date:
        end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
        query = query.filter(models.AuditLog.created_at < end_dt)

    total = query.count()
    logs = query.order_by(models.AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": log.id,
                "log_type": log.log_type.value,
                "log_level": log.log_level.value,
                "user_id": log.user_id,
                "username": log.username,
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "details": log.details,
                "ip_address": log.ip_address,
                "created_at": log.created_at,
            }
            for log in logs
        ],
    }
