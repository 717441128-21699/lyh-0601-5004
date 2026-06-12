from typing import Optional, List, Tuple
from datetime import datetime, timedelta
import random

from sqlalchemy.orm import Session

from backend.config import settings
from backend import models
from backend.services.notification import NotificationService
from backend.services.scanner import SecurityScanEngine
from backend.utils.logger import get_logger, write_audit_log

logger = get_logger()


class TicketService:
    def __init__(self, db: Session, operator: Optional[models.User] = None):
        self.db = db
        self.operator = operator
        self.notification = NotificationService(db)
        self.scanner = SecurityScanEngine(db, operator)

    def _get_deadline_by_severity(self, severity: models.Severity, base_time: Optional[datetime] = None) -> datetime:
        base = base_time or datetime.now()
        hours_map = {
            models.Severity.HIGH: settings.HIGH_SEVERITY_HOURS,
            models.Severity.MEDIUM: settings.MEDIUM_SEVERITY_HOURS,
            models.Severity.LOW: settings.LOW_SEVERITY_HOURS,
        }
        return base + timedelta(hours=hours_map.get(severity, settings.MEDIUM_SEVERITY_HOURS))

    def _generate_ticket_no(self) -> str:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        random_suffix = f"{random.randint(1000, 9999):04d}"
        return f"TKT{timestamp}{random_suffix}"

    def _add_history(
        self,
        ticket: models.Ticket,
        action: str,
        old_status: Optional[models.TicketStatus] = None,
        new_status: Optional[models.TicketStatus] = None,
        comment: Optional[str] = None,
    ) -> None:
        history = models.TicketHistory(
            ticket_id=ticket.id,
            action=action,
            old_status=old_status,
            new_status=new_status,
            operator_id=self.operator.id if self.operator else None,
            operator_name=(self.operator.full_name or self.operator.username) if self.operator else "SYSTEM",
            comment=comment,
        )
        self.db.add(history)

    def _find_default_assignee(self, asset: Optional[models.Asset]) -> Optional[models.User]:
        if asset and asset.department:
            manager = (
                self.db.query(models.User)
                .filter(
                    models.User.department == asset.department,
                    models.User.role == models.UserRole.MANAGER,
                    models.User.is_active == True,
                )
                .first()
            )
            if manager:
                return manager

        engineer = (
            self.db.query(models.User)
            .filter(
                models.User.role == models.UserRole.ENGINEER,
                models.User.is_active == True,
            )
            .first()
        )
        return engineer

    def _find_department_manager(self, department: Optional[str]) -> Optional[models.User]:
        if not department:
            return None
        return (
            self.db.query(models.User)
            .filter(
                models.User.department == department,
                models.User.role == models.UserRole.MANAGER,
                models.User.is_active == True,
            )
            .first()
        )

    def create_ticket_from_scan_result(self, scan_result: models.ScanResult) -> Optional[models.Ticket]:
        if scan_result.is_compliant:
            return None

        existing = (
            self.db.query(models.Ticket)
            .filter(
                models.Ticket.scan_result_id == scan_result.id,
                models.Ticket.status.in_([
                    models.TicketStatus.PENDING,
                    models.TicketStatus.IN_PROGRESS,
                    models.TicketStatus.PENDING_REVIEW,
                    models.TicketStatus.ESCALATED,
                ])
            )
            .first()
        )
        if existing:
            return existing

        asset = scan_result.asset
        benchmark = (
            self.db.query(models.SecurityBenchmark)
            .filter(models.SecurityBenchmark.id == scan_result.benchmark_id)
            .first()
        )

        title = f"[{scan_result.severity.value.upper()}] {benchmark.name if benchmark else '安全合规偏离'}"
        description_parts = []
        if asset:
            description_parts.append(f"资产: {asset.name} ({asset.ip_address or 'N/A'})")
        if benchmark:
            description_parts.append(f"检查项: {benchmark.check_item}")
        description_parts.append(f"期望值: {scan_result.expected_value}")
        description_parts.append(f"实际值: {scan_result.actual_value}")
        if scan_result.deviation_detail:
            description_parts.append(f"偏离说明: {scan_result.deviation_detail}")
        if benchmark and benchmark.remediation:
            description_parts.append(f"整改建议: {benchmark.remediation}")

        assignee = self._find_default_assignee(asset)

        ticket = models.Ticket(
            ticket_no=self._generate_ticket_no(),
            title=title,
            description="\n".join(description_parts),
            severity=scan_result.severity,
            status=models.TicketStatus.PENDING,
            priority=1 if scan_result.severity == models.Severity.LOW else 2,
            asset_id=asset.id if asset else None,
            scan_result_id=scan_result.id,
            assignee_id=assignee.id if assignee else None,
            deadline=self._get_deadline_by_severity(scan_result.severity),
        )
        self.db.add(ticket)
        self.db.flush()

        self._add_history(ticket, action="created", new_status=models.TicketStatus.PENDING)

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"创建工单 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.WARNING if scan_result.severity == models.Severity.HIGH else models.LogLevel.INFO,
            target_type="ticket",
            target_id=ticket.id,
            details={
                "severity": scan_result.severity.value,
                "assignee": assignee.username if assignee else None,
                "deadline": ticket.deadline.isoformat(),
            },
        )

        if scan_result.severity == models.Severity.HIGH:
            self.notification.notify_high_risk_violation(ticket, asset, benchmark)

        logger.info(f"工单已创建: {ticket.ticket_no}, 级别={scan_result.severity.value}")
        return ticket

    def create_tickets_from_scan_task(self, scan_task: models.ScanTask) -> int:
        violation_results = (
            self.db.query(models.ScanResult)
            .filter(
                models.ScanResult.scan_task_id == scan_task.id,
                models.ScanResult.is_compliant == False,
            )
            .all()
        )

        created_count = 0
        for result in violation_results:
            ticket = self.create_ticket_from_scan_result(result)
            if ticket:
                created_count += 1

        logger.info(f"从扫描任务生成工单: {created_count} 条")
        return created_count

    def assign_ticket(self, ticket: models.Ticket, assignee_id: int) -> models.Ticket:
        assignee = self.db.query(models.User).filter(models.User.id == assignee_id).first()
        if not assignee:
            raise ValueError("指定的责任人不存在")

        old_status = ticket.status
        old_assignee = ticket.assignee

        ticket.assignee_id = assignee_id
        ticket.status = models.TicketStatus.IN_PROGRESS
        ticket.updated_at = datetime.now()

        self._add_history(
            ticket,
            action="assigned",
            old_status=old_status,
            new_status=models.TicketStatus.IN_PROGRESS,
            comment=f"已分配给 {assignee.full_name or assignee.username}, 原责任人: {old_assignee.full_name if old_assignee else '未分配'}",
        )

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"分配工单 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            target_type="ticket",
            target_id=ticket.id,
            details={"new_assignee": assignee.username, "old_assignee": old_assignee.username if old_assignee else None},
        )

        return ticket

    def submit_for_review(self, ticket: models.Ticket, remediation_note: Optional[str] = None) -> models.Ticket:
        if ticket.status not in [models.TicketStatus.IN_PROGRESS, models.TicketStatus.REJECTED]:
            raise ValueError(f"当前状态 {ticket.status.value} 无法提交审核")

        old_status = ticket.status
        ticket.status = models.TicketStatus.PENDING_REVIEW
        if remediation_note:
            ticket.remediation_note = remediation_note
        ticket.updated_at = datetime.now()

        self._add_history(
            ticket,
            action="submitted_for_review",
            old_status=old_status,
            new_status=models.TicketStatus.PENDING_REVIEW,
            comment=remediation_note,
        )

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"提交审核 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            target_type="ticket",
            target_id=ticket.id,
        )

        return ticket

    def review_ticket(
        self,
        ticket: models.Ticket,
        approved: bool,
        review_notes: Optional[str] = None,
    ) -> models.Ticket:
        if ticket.status != models.TicketStatus.PENDING_REVIEW:
            raise ValueError(f"当前状态 {ticket.status.value} 无法审核")

        old_status = ticket.status

        if approved:
            if ticket.scan_result_id:
                is_compliant, _ = self.scanner.recheck_violation(ticket.scan_result_id)
                if not is_compliant:
                    return self.reject_ticket(ticket, review_notes or "复检未通过，仍不符合安全基准要求")

            ticket.status = models.TicketStatus.COMPLETED
            ticket.resolved_at = datetime.now()
            if review_notes:
                ticket.review_notes = review_notes
            ticket.updated_at = datetime.now()

            self._add_history(
                ticket,
                action="approved",
                old_status=old_status,
                new_status=models.TicketStatus.COMPLETED,
                comment=review_notes,
            )

            write_audit_log(
                self.db,
                log_type=models.LogType.TICKET,
                action=f"审核通过 {ticket.ticket_no}",
                user=self.operator,
                log_level=models.LogLevel.INFO,
                target_type="ticket",
                target_id=ticket.id,
            )

            self.notification.notify_ticket_completed(ticket)
        else:
            return self.reject_ticket(ticket, review_notes)

        return ticket

    def reject_ticket(self, ticket: models.Ticket, review_notes: Optional[str] = None) -> models.Ticket:
        old_status = ticket.status
        ticket.status = models.TicketStatus.REJECTED
        ticket.rejection_count = (ticket.rejection_count or 0) + 1
        ticket.priority = min(ticket.priority + 1, 5)
        if review_notes:
            ticket.review_notes = review_notes
        ticket.updated_at = datetime.now()

        self._add_history(
            ticket,
            action="rejected",
            old_status=old_status,
            new_status=models.TicketStatus.REJECTED,
            comment=f"{review_notes or ''} (优先级提升至 P{ticket.priority})",
        )

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"审核退回 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.WARNING,
            target_type="ticket",
            target_id=ticket.id,
            details={"rejection_count": ticket.rejection_count, "priority": ticket.priority},
        )

        self.notification.notify_ticket_rejected(ticket, review_notes or "复检未通过")
        return ticket

    def escalate_if_overdue(self) -> int:
        now = datetime.now()
        escalated_count = 0

        overdue_tickets = (
            self.db.query(models.Ticket)
            .filter(
                models.Ticket.deadline < now,
                models.Ticket.status.in_([
                    models.TicketStatus.PENDING,
                    models.TicketStatus.IN_PROGRESS,
                ]),
                models.Ticket.escalated_to_id.is_(None),
            )
            .all()
        )

        for ticket in overdue_tickets:
            escalated = self.escalate_ticket(ticket, "处理超时，自动升级至部门主管")
            if escalated:
                escalated_count += 1

        if escalated_count > 0:
            logger.info(f"超时工单升级: {escalated_count} 条")

        return escalated_count

    def escalate_ticket(self, ticket: models.Ticket, reason: str = "超时未处理") -> bool:
        department = None
        if ticket.asset and ticket.asset.department:
            department = ticket.asset.department
        elif ticket.assignee and ticket.assignee.department:
            department = ticket.assignee.department

        manager = self._find_department_manager(department)
        if not manager:
            manager = (
                self.db.query(models.User)
                .filter(
                    models.User.role.in_([models.UserRole.MANAGER, models.UserRole.ADMIN]),
                    models.User.is_active == True,
                )
                .first()
            )
        if not manager:
            return False

        old_status = ticket.status
        ticket.status = models.TicketStatus.ESCALATED
        ticket.escalated_to_id = manager.id
        ticket.escalated_at = datetime.now()
        ticket.priority = min(ticket.priority + 1, 5)
        ticket.updated_at = datetime.now()

        self._add_history(
            ticket,
            action="escalated",
            old_status=old_status,
            new_status=models.TicketStatus.ESCALATED,
            comment=f"{reason}, 升级至 {manager.full_name or manager.username}",
        )

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"升级工单 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.WARNING,
            target_type="ticket",
            target_id=ticket.id,
            details={
                "reason": reason,
                "escalated_to": manager.username,
                "priority": ticket.priority,
            },
        )

        self.notification.notify_ticket_escalation(ticket, manager)
        logger.info(f"工单已升级: {ticket.ticket_no} -> {manager.username}")
        return True

    def send_overdue_reminders(self) -> int:
        now = datetime.now()
        interval = timedelta(hours=settings.REMINDER_INTERVAL_HOURS)
        reminded_count = 0

        active_tickets = (
            self.db.query(models.Ticket)
            .filter(
                models.Ticket.status.in_([
                    models.TicketStatus.PENDING,
                    models.TicketStatus.IN_PROGRESS,
                    models.TicketStatus.ESCALATED,
                    models.TicketStatus.REJECTED,
                ])
            )
            .all()
        )

        for ticket in active_tickets:
            should_remind = False

            if ticket.deadline < now:
                should_remind = True
            elif ticket.last_reminder_at is None:
                if ticket.deadline - now < timedelta(hours=6):
                    should_remind = True

            if should_remind:
                if ticket.last_reminder_at and (now - ticket.last_reminder_at) < interval:
                    continue

                ticket.reminder_count = (ticket.reminder_count or 0) + 1
                ticket.last_reminder_at = now
                ticket.updated_at = now

                self._add_history(
                    ticket,
                    action="reminder_sent",
                    comment=f"第 {ticket.reminder_count} 次催办提醒",
                )

                self.notification.notify_ticket_reminder(ticket, ticket.reminder_count)
                reminded_count += 1

                write_audit_log(
                    self.db,
                    log_type=models.LogType.TICKET,
                    action=f"催办工单 {ticket.ticket_no}",
                    user=self.operator,
                    log_level=models.LogLevel.WARNING,
                    target_type="ticket",
                    target_id=ticket.id,
                    details={"reminder_count": ticket.reminder_count},
                )

        if reminded_count > 0:
            logger.info(f"发送催办提醒: {reminded_count} 条")

        self.db.flush()
        return reminded_count

    def get_ticket_statistics(self) -> dict:
        now = datetime.now()

        stats = {
            "total": self.db.query(models.Ticket).count(),
            "pending": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.PENDING).count(),
            "in_progress": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.IN_PROGRESS).count(),
            "pending_review": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.PENDING_REVIEW).count(),
            "rejected": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.REJECTED).count(),
            "escalated": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.ESCALATED).count(),
            "completed": self.db.query(models.Ticket).filter(models.Ticket.status == models.TicketStatus.COMPLETED).count(),
            "overdue": self.db.query(models.Ticket).filter(
                models.Ticket.deadline < now,
                models.Ticket.status != models.TicketStatus.COMPLETED,
            ).count(),
        }

        completed_tickets = (
            self.db.query(models.Ticket)
            .filter(
                models.Ticket.status == models.TicketStatus.COMPLETED,
                models.Ticket.resolved_at.isnot(None),
            )
            .all()
        )

        if completed_tickets:
            fix_times = []
            for t in completed_tickets:
                if t.resolved_at and t.created_at:
                    hours = (t.resolved_at - t.created_at).total_seconds() / 3600
                    fix_times.append(hours)
            if fix_times:
                stats["avg_fix_hours"] = round(sum(fix_times) / len(fix_times), 2)
                fix_times_sorted = sorted(fix_times)
                mid = len(fix_times_sorted) // 2
                stats["median_fix_hours"] = round(
                    fix_times_sorted[mid] if len(fix_times_sorted) % 2
                    else (fix_times_sorted[mid - 1] + fix_times_sorted[mid]) / 2,
                    2
                )
            else:
                stats["avg_fix_hours"] = 0
                stats["median_fix_hours"] = 0
        else:
            stats["avg_fix_hours"] = 0
            stats["median_fix_hours"] = 0

        stats["high_severity"] = self.db.query(models.Ticket).filter(models.Ticket.severity == models.Severity.HIGH).count()
        stats["medium_severity"] = self.db.query(models.Ticket).filter(models.Ticket.severity == models.Severity.MEDIUM).count()
        stats["low_severity"] = self.db.query(models.Ticket).filter(models.Ticket.severity == models.Severity.LOW).count()

        return stats

    def update_deadline(self, ticket: models.Ticket, new_deadline: datetime, reason: Optional[str] = None) -> models.Ticket:
        old_deadline = ticket.deadline
        ticket.deadline = new_deadline
        ticket.updated_at = datetime.now()

        self._add_history(
            ticket,
            action="deadline_changed",
            comment=f"截止时间从 {old_deadline.strftime('%Y-%m-%d %H:%M')} 调整为 {new_deadline.strftime('%Y-%m-%d %H:%M')}. 原因: {reason or '未说明'}",
        )

        write_audit_log(
            self.db,
            log_type=models.LogType.TICKET,
            action=f"调整截止时间 {ticket.ticket_no}",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            target_type="ticket",
            target_id=ticket.id,
            details={
                "old_deadline": old_deadline.isoformat(),
                "new_deadline": new_deadline.isoformat(),
            },
        )

        return ticket
