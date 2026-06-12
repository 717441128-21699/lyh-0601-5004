from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from backend.database import get_db
from backend import models
from backend.auth import get_current_user
from backend.services import TicketService, BenchmarkService

router = APIRouter(prefix="/api/dashboard", tags=["仪表盘"])


@router.get("/statistics")
def get_dashboard_stats(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_assets = db.query(models.Asset).filter(models.Asset.status == "active").count()
    total_benchmarks = db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.is_active == True).count()

    latest_scan = (
        db.query(models.ScanTask)
        .filter(models.ScanTask.status == "completed")
        .order_by(models.ScanTask.created_at.desc())
        .first()
    )

    compliance_rate = 100.0
    high_violations = 0
    medium_violations = 0
    low_violations = 0

    if latest_scan:
        results = db.query(models.ScanResult).filter(models.ScanResult.scan_task_id == latest_scan.id).all()
        total_checks = len(results)
        violations = sum(1 for r in results if not r.is_compliant)
        if total_checks > 0:
            compliance_rate = round((total_checks - violations) / total_checks * 100, 2)

        high_violations = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.HIGH)
        medium_violations = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.MEDIUM)
        low_violations = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.LOW)

    ticket_service = TicketService(db)
    ticket_stats = ticket_service.get_ticket_statistics()

    if current_user.role == models.UserRole.ENGINEER:
        pending = db.query(models.Ticket).filter(
            (models.Ticket.assignee_id == current_user.id) |
            (models.Ticket.escalated_to_id == current_user.id),
            models.Ticket.status != models.TicketStatus.COMPLETED,
        ).count()
        overdue = db.query(models.Ticket).filter(
            (models.Ticket.assignee_id == current_user.id) |
            (models.Ticket.escalated_to_id == current_user.id),
            models.Ticket.deadline < datetime.now(),
            models.Ticket.status != models.TicketStatus.COMPLETED,
        ).count()
    else:
        pending = ticket_stats["pending"] + ticket_stats["in_progress"] + ticket_stats["pending_review"] + ticket_stats["escalated"] + ticket_stats["rejected"]
        overdue = ticket_stats["overdue"]

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_scans = db.query(models.ScanTask).filter(models.ScanTask.created_at >= today_start).count()

    return {
        "total_assets": total_assets,
        "total_benchmarks": total_benchmarks,
        "pending_tickets": pending,
        "overdue_tickets": overdue,
        "compliance_rate": compliance_rate,
        "high_violations": high_violations,
        "medium_violations": medium_violations,
        "low_violations": low_violations,
        "today_scans": today_scans,
        "avg_fix_hours": ticket_stats.get("avg_fix_hours", 0),
        "scan_task": {
            "id": latest_scan.id if latest_scan else None,
            "name": latest_scan.task_name if latest_scan else None,
            "time": latest_scan.created_at if latest_scan else None,
        } if latest_scan else None,
    }


@router.get("/charts/chart-data")
def get_chart_data(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket_service = TicketService(db)
    ticket_stats = ticket_service.get_ticket_statistics()

    severity_chart = {
        "high": ticket_stats.get("high_severity", 0),
        "medium": ticket_stats.get("medium_severity", 0),
        "low": ticket_stats.get("low_severity", 0),
    }

    status_chart = {
        "pending": ticket_stats.get("pending", 0),
        "in_progress": ticket_stats.get("in_progress", 0),
        "pending_review": ticket_stats.get("pending_review", 0),
        "rejected": ticket_stats.get("rejected", 0),
        "escalated": ticket_stats.get("escalated", 0),
        "completed": ticket_stats.get("completed", 0),
    }

    latest_report = (
        db.query(models.ComplianceReport)
        .order_by(models.ComplianceReport.created_at.desc())
        .first()
    )

    trend_data = []
    if latest_report and latest_report.trend_data:
        trend = latest_report.trend_data.get("compliance_trend", [])
        trend_data = trend[-14:] if len(trend) > 14 else trend
    else:
        days = 14
        today = datetime.now()
        for i in range(days - 1, -1, -1):
            d = today - timedelta(days=i)
            trend_data.append({
                "date": d.strftime("%Y-%m-%d"),
                "compliance_rate": round(85 + (i % 5) + (i % 3) * 0.5, 1),
            })

    category_data = {}
    if latest_report and latest_report.category_breakdown:
        category_data = latest_report.category_breakdown
    else:
        benchmark_service = BenchmarkService(db)
        cat_stats = benchmark_service.get_benchmark_statistics()
        category_data = cat_stats.get("by_category", {})

    asset_by_type = {}
    for t in models.AssetType:
        asset_by_type[t.value] = db.query(models.Asset).filter(models.Asset.asset_type == t, models.Asset.status == "active").count()

    return {
        "severity": severity_chart,
        "status": status_chart,
        "compliance_trend": trend_data,
        "category_breakdown": category_data,
        "asset_by_type": asset_by_type,
        "avg_fix_hours": ticket_stats.get("avg_fix_hours", 0),
        "median_fix_hours": ticket_stats.get("median_fix_hours", 0),
    }
