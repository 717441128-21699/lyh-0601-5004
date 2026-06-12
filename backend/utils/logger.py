import logging
import os
from logging.handlers import RotatingFileHandler
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.config import settings
from backend import models

_logger = logging.getLogger("security_compliance")
_logger.setLevel(logging.DEBUG)

_console_handler = logging.StreamHandler()
_console_handler.setLevel(logging.INFO)

_log_file = os.path.join(settings.LOG_DIR, f"app_{datetime.now().strftime('%Y%m%d')}.log")
_file_handler = RotatingFileHandler(_log_file, maxBytes=10 * 1024 * 1024, backupCount=30, encoding="utf-8")
_file_handler.setLevel(logging.DEBUG)

_formatter = logging.Formatter(
    "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
_console_handler.setFormatter(_formatter)
_file_handler.setFormatter(_formatter)

_logger.addHandler(_console_handler)
_logger.addHandler(_file_handler)


def get_logger():
    return _logger


def write_audit_log(
    db: Session,
    log_type: models.LogType,
    action: str,
    user: Optional[models.User] = None,
    log_level: models.LogLevel = models.LogLevel.INFO,
    target_type: Optional[str] = None,
    target_id: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> models.AuditLog:
    log = models.AuditLog(
        log_type=log_type,
        log_level=log_level,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
        ip_address=ip_address,
    )
    if user:
        log.user_id = user.id
        log.username = user.username
    db.add(log)
    db.flush()

    level_map = {
        models.LogLevel.INFO: logging.INFO,
        models.LogLevel.WARNING: logging.WARNING,
        models.LogLevel.ERROR: logging.ERROR,
        models.LogLevel.CRITICAL: logging.CRITICAL,
    }
    _logger.log(
        level_map.get(log_level, logging.INFO),
        f"[{log_type.value}] {action} - user={user.username if user else 'SYSTEM'} target={target_type}:{target_id}"
    )

    return log
