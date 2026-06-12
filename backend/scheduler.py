from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR

from backend.config import settings
from backend.database import SessionLocal
from backend import models
from backend.services import (
    SecurityScanEngine,
    TicketService,
    ReportService,
)
from backend.utils.logger import get_logger, write_audit_log

logger = get_logger()

_scheduler: Optional[BackgroundScheduler] = None


def _run_daily_scan() -> None:
    logger.info("开始执行每日自动安全扫描任务...")
    db = SessionLocal()
    try:
        scanner = SecurityScanEngine(db)
        task_name = f"每日自动扫描_{datetime.now().strftime('%Y%m%d')}"
        scan_task = scanner.execute_scan(task_name=task_name)
        db.commit()

        ticket_service = TicketService(db)
        created_tickets = ticket_service.create_tickets_from_scan_task(scan_task)
        db.commit()

        logger.info(f"每日扫描完成: 扫描任务={scan_task.id}, 违规项={scan_task.total_violations}, 新增工单={created_tickets}")

        write_audit_log(
            db,
            log_type=models.LogType.SYSTEM,
            action="每日自动扫描任务执行完成",
            log_level=models.LogLevel.INFO if scan_task.total_violations == 0 else models.LogLevel.WARNING,
            details={
                "scan_task_id": scan_task.id,
                "total_assets": scan_task.total_assets,
                "violations": scan_task.total_violations,
                "created_tickets": created_tickets,
            },
        )
        db.commit()
    except Exception as e:
        logger.error(f"每日扫描任务执行失败: {e}", exc_info=True)
        db.rollback()
        try:
            write_audit_log(
                db,
                log_type=models.LogType.SYSTEM,
                action="每日自动扫描任务执行失败",
                log_level=models.LogLevel.ERROR,
                details={"error": str(e)},
            )
            db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _run_daily_report() -> None:
    logger.info("开始生成每日合规态势报告...")
    db = SessionLocal()
    try:
        report_service = ReportService(db)
        report = report_service.generate_compliance_report(
            generate_pdf=True,
            generate_excel=True,
        )
        db.commit()

        logger.info(
            f"每日报告生成完成: 报告ID={report.id}, "
            f"合规率={report.compliance_rate}%, 违规项={report.violation_count}"
        )

        write_audit_log(
            db,
            log_type=models.LogType.SYSTEM,
            action="每日合规报告生成完成",
            log_level=models.LogLevel.INFO,
            details={
                "report_id": report.id,
                "report_name": report.report_name,
                "compliance_rate": report.compliance_rate,
                "violations": report.violation_count,
                "pdf_path": report.pdf_path,
                "excel_path": report.excel_path,
            },
        )
        db.commit()
    except Exception as e:
        logger.error(f"每日报告生成失败: {e}", exc_info=True)
        db.rollback()
        try:
            write_audit_log(
                db,
                log_type=models.LogType.SYSTEM,
                action="每日合规报告生成失败",
                log_level=models.LogLevel.ERROR,
                details={"error": str(e)},
            )
            db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _run_ticket_monitoring() -> None:
    logger.info("开始执行工单超时监控与催办...")
    db = SessionLocal()
    try:
        ticket_service = TicketService(db)

        escalated_count = ticket_service.escalate_if_overdue()
        reminded_count = ticket_service.send_overdue_reminders()
        db.commit()

        if escalated_count > 0 or reminded_count > 0:
            logger.info(
                f"工单监控完成: 升级{escalated_count}条, 催办{reminded_count}条"
            )
            write_audit_log(
                db,
                log_type=models.LogType.SYSTEM,
                action="工单超时监控执行完成",
                log_level=models.LogLevel.WARNING if escalated_count > 0 else models.LogLevel.INFO,
                details={
                    "escalated": escalated_count,
                    "reminded": reminded_count,
                },
            )
            db.commit()
    except Exception as e:
        logger.error(f"工单监控任务执行失败: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


def _on_job_event(event) -> None:
    if event.exception:
        logger.error(
            f"定时任务 {event.job_id} 执行异常: {event.exception}",
            exc_info=event.traceback,
        )
    else:
        logger.debug(f"定时任务 {event.job_id} 执行完成")


def init_scheduler() -> BackgroundScheduler:
    global _scheduler

    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    _scheduler.add_listener(_on_job_event, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    _scheduler.add_job(
        _run_daily_scan,
        trigger=CronTrigger(
            hour=settings.SCAN_SCHEDULE_HOUR,
            minute=settings.SCAN_SCHEDULE_MINUTE,
        ),
        id="daily_scan",
        name="每日安全扫描",
        replace_existing=True,
        misfire_grace_time=3600,
    )

    _scheduler.add_job(
        _run_daily_report,
        trigger=CronTrigger(
            hour=settings.REPORT_SCHEDULE_HOUR,
            minute=settings.REPORT_SCHEDULE_MINUTE,
        ),
        id="daily_report",
        name="每日合规报告",
        replace_existing=True,
        misfire_grace_time=3600,
    )

    _scheduler.add_job(
        _run_ticket_monitoring,
        trigger=IntervalTrigger(hours=settings.REMINDER_INTERVAL_HOURS),
        id="ticket_monitoring",
        name="工单超时监控与催办",
        replace_existing=True,
        misfire_grace_time=1800,
    )

    try:
        _scheduler.start()
        logger.info("定时任务调度器已启动")
        logger.info(f"  - 每日扫描: 每天 {settings.SCAN_SCHEDULE_HOUR:02d}:{settings.SCAN_SCHEDULE_MINUTE:02d}")
        logger.info(f"  - 每日报告: 每天 {settings.REPORT_SCHEDULE_HOUR:02d}:{settings.REPORT_SCHEDULE_MINUTE:02d}")
        logger.info(f"  - 工单监控: 每 {settings.REMINDER_INTERVAL_HOURS} 小时")
    except Exception as e:
        logger.error(f"调度器启动失败: {e}", exc_info=True)

    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("定时任务调度器已关闭")


def trigger_job(job_id: str) -> bool:
    global _scheduler
    if not _scheduler or not _scheduler.running:
        return False

    job = _scheduler.get_job(job_id)
    if not job:
        return False

    _scheduler.add_job(
        job.func,
        id=f"{job_id}_manual_{datetime.now().strftime('%Y%m%d%H%M%S')}",
        name=f"{job.name}_手动触发",
        replace_existing=True,
    )
    return True


def get_scheduler_status() -> dict:
    global _scheduler
    if not _scheduler:
        return {"running": False, "jobs": []}

    jobs = []
    for job in _scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
            "trigger": str(job.trigger),
        })

    return {
        "running": _scheduler.running,
        "jobs": jobs,
    }
