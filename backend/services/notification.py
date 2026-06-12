from typing import Optional, Dict, Any, List
from datetime import datetime
import json

import requests
from sqlalchemy.orm import Session

from backend.config import settings
from backend import models
from backend.utils.logger import get_logger

logger = get_logger()


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def create_notification(
        self,
        title: str,
        content: Optional[str] = None,
        notify_type: str = "ticket",
        severity: Optional[models.Severity] = None,
        user_id: Optional[int] = None,
        ticket_id: Optional[int] = None,
    ) -> models.Notification:
        notification = models.Notification(
            title=title,
            content=content,
            notify_type=notify_type,
            severity=severity,
            user_id=user_id,
            ticket_id=ticket_id,
            is_read=False,
            is_pushed=False,
        )
        self.db.add(notification)
        self.db.flush()

        if severity == models.Severity.HIGH or notify_type == "escalation":
            self._push_to_webhook(notification)

        return notification

    def _push_to_webhook(self, notification: models.Notification) -> None:
        if not settings.ENABLE_WEBHOOK or not settings.WEBHOOK_URL:
            notification.is_pushed = False
            notification.push_channel = "disabled"
            return

        severity_text = {
            models.Severity.HIGH: "🔴 高危",
            models.Severity.MEDIUM: "🟡 中危",
            models.Severity.LOW: "🟢 低危",
        }.get(notification.severity, "⚪ 未知")

        message = {
            "msgtype": "markdown",
            "markdown": {
                "title": notification.title,
                "text": f"""
**{notification.title}**

> **级别**: {severity_text}
> **时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> **类型**: {notification.notify_type}

---
{notification.content or ''}

---
> 请相关人员及时处理！
                """.strip()
            }
        }

        try:
            response = requests.post(
                settings.WEBHOOK_URL,
                json=message,
                timeout=10,
                headers={"Content-Type": "application/json"}
            )
            notification.is_pushed = response.status_code == 200
            notification.push_channel = "webhook"
            notification.push_response = response.text[:500] if response.text else None

            if response.status_code != 200:
                logger.warning(f"Webhook推送失败: HTTP {response.status_code} - {response.text[:200]}")
            else:
                logger.info(f"Webhook推送成功: {notification.title}")
        except Exception as e:
            notification.is_pushed = False
            notification.push_channel = "webhook"
            notification.push_response = str(e)[:500]
            logger.error(f"Webhook推送异常: {e}")

    def notify_high_risk_violation(
        self,
        ticket: models.Ticket,
        asset: Optional[models.Asset] = None,
        benchmark: Optional[models.SecurityBenchmark] = None,
    ) -> None:
        content_parts = []
        if asset:
            content_parts.append(f"**资产**: {asset.name} ({asset.ip_address or 'N/A'})")
        if benchmark:
            content_parts.append(f"**基准项**: {benchmark.name}")
            content_parts.append(f"**检查项**: {benchmark.check_item}")
        if ticket:
            content_parts.append(f"**工单号**: {ticket.ticket_no}")
            content_parts.append(f"**截止时间**: {ticket.deadline.strftime('%Y-%m-%d %H:%M:%S')}")
            if ticket.assignee:
                content_parts.append(f"**责任人**: {ticket.assignee.full_name or ticket.assignee.username}")

        self.create_notification(
            title=f"【高危告警】发现新的高风险安全偏离",
            content="\n\n".join(content_parts),
            notify_type="high_risk",
            severity=models.Severity.HIGH,
            ticket_id=ticket.id if ticket else None,
        )

    def notify_ticket_escalation(self, ticket: models.Ticket, escalated_to: models.User) -> None:
        content = f"""
**工单号**: {ticket.ticket_no}
**标题**: {ticket.title}
**级别**: {ticket.severity.value.upper()}
**原责任人**: {ticket.assignee.full_name or ticket.assignee.username if ticket.assignee else '未分配'}
**升级至**: {escalated_to.full_name or escalated_to.username} ({escalated_to.department or ''})
**原因**: 超时未处理
        """.strip()

        self.create_notification(
            title=f"【工单升级】{ticket.ticket_no} 已升级至部门主管",
            content=content,
            notify_type="escalation",
            severity=ticket.severity,
            user_id=escalated_to.id,
            ticket_id=ticket.id,
        )

    def notify_ticket_reminder(self, ticket: models.Ticket, reminder_count: int) -> None:
        content = f"""
**工单号**: {ticket.ticket_no}
**标题**: {ticket.title}
**级别**: {ticket.severity.value.upper()}
**截止时间**: {ticket.deadline.strftime('%Y-%m-%d %H:%M:%S')}
**催办次数**: 第 {reminder_count} 次
**当前状态**: {ticket.status.value}
        """.strip()

        user_id = ticket.escalated_to_id or ticket.assignee_id
        self.create_notification(
            title=f"【催办提醒】工单 {ticket.ticket_no} 待处理",
            content=content,
            notify_type="reminder",
            severity=ticket.severity,
            user_id=user_id,
            ticket_id=ticket.id,
        )

    def notify_ticket_rejected(self, ticket: models.Ticket, review_notes: str) -> None:
        content = f"""
**工单号**: {ticket.ticket_no}
**标题**: {ticket.title}
**级别**: {ticket.severity.value.upper()}
**复检结果**: 不达标，已退回
**审核意见**: {review_notes or '无'}
        """.strip()

        self.create_notification(
            title=f"【复检不通过】工单 {ticket.ticket_no} 已被退回",
            content=content,
            notify_type="rejection",
            severity=ticket.severity,
            user_id=ticket.assignee_id,
            ticket_id=ticket.id,
        )

    def notify_ticket_completed(self, ticket: models.Ticket) -> None:
        content = f"""
**工单号**: {ticket.ticket_no}
**标题**: {ticket.title}
**级别**: {ticket.severity.value.upper()}
**处理结果**: 整改完成，复检通过
**完成时间**: {ticket.resolved_at.strftime('%Y-%m-%d %H:%M:%S') if ticket.resolved_at else 'N/A'}
        """.strip()

        self.create_notification(
            title=f"【整改完成】工单 {ticket.ticket_no} 已闭环",
            content=content,
            notify_type="completion",
            severity=ticket.severity,
            user_id=ticket.assignee_id,
            ticket_id=ticket.id,
        )

    def mark_as_read(self, notification_id: int, user_id: Optional[int] = None) -> bool:
        query = self.db.query(models.Notification).filter(models.Notification.id == notification_id)
        if user_id:
            query = query.filter(
                (models.Notification.user_id == user_id) | (models.Notification.user_id.is_(None))
            )
        notification = query.first()
        if notification:
            notification.is_read = True
            self.db.flush()
            return True
        return False

    def mark_all_as_read(self, user_id: Optional[int] = None) -> int:
        query = self.db.query(models.Notification).filter(
            models.Notification.is_read == False
        )
        if user_id:
            query = query.filter(
                (models.Notification.user_id == user_id) | (models.Notification.user_id.is_(None))
            )
        count = query.count()
        query.update({"is_read": True})
        self.db.flush()
        return count

    def get_user_notifications(
        self,
        user_id: Optional[int] = None,
        is_read: Optional[bool] = None,
        limit: int = 50,
        skip: int = 0,
    ) -> List[models.Notification]:
        query = self.db.query(models.Notification)
        if user_id:
            query = query.filter(
                (models.Notification.user_id == user_id) | (models.Notification.user_id.is_(None))
            )
        if is_read is not None:
            query = query.filter(models.Notification.is_read == is_read)
        return query.order_by(models.Notification.created_at.desc()).offset(skip).limit(limit).all()
