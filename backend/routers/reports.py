from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta
import os

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log
from backend.services import ReportService
from backend import scheduler as scheduler_module
from fastapi.responses import FileResponse

router = APIRouter(prefix="/api/reports", tags=["合规报告"])


@router.get("", response_model=dict)
def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = ReportService(db, current_user)
    reports, total = service.get_reports_list(limit=page_size, skip=(page - 1) * page_size)

    items = []
    for r in reports:
        items.append({
            "id": r.id,
            "report_name": r.report_name,
            "report_period": r.report_period,
            "report_date": r.report_date,
            "compliance_rate": r.compliance_rate,
            "violation_count": r.violation_count,
            "high_count": r.high_count,
            "medium_count": r.medium_count,
            "low_count": r.low_count,
            "pending_tickets": r.pending_tickets,
            "overdue_tickets": r.overdue_tickets,
            "has_pdf": bool(r.pdf_path and os.path.exists(r.pdf_path)),
            "has_excel": bool(r.excel_path and os.path.exists(r.excel_path)),
            "generated_by": r.generated_by,
            "created_at": r.created_at,
        })

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/generate", response_model=schemas.ComplianceReportResponse)
def generate_report(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER, models.UserRole.AUDITOR)),
    db: Session = Depends(get_db),
):
    service = ReportService(db, current_user)

    start_dt = None
    end_dt = None
    if start_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    if end_date:
        end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1) - timedelta(seconds=1)

    report = service.generate_compliance_report(start_date=start_dt, end_date=end_dt)
    db.commit()
    db.refresh(report)

    return {
        "id": report.id,
        "report_name": report.report_name,
        "report_period": report.report_period,
        "report_date": report.report_date,
        "total_assets": report.total_assets,
        "total_benchmarks": report.total_benchmarks,
        "total_checks": report.total_checks,
        "compliant_count": report.compliant_count,
        "violation_count": report.violation_count,
        "compliance_rate": report.compliance_rate,
        "high_count": report.high_count,
        "medium_count": report.medium_count,
        "low_count": report.low_count,
        "pending_tickets": report.pending_tickets,
        "in_progress_tickets": report.in_progress_tickets,
        "completed_tickets": report.completed_tickets,
        "overdue_tickets": report.overdue_tickets,
        "avg_fix_hours": report.avg_fix_hours,
        "median_fix_hours": report.median_fix_hours,
        "trend_data": report.trend_data,
        "category_breakdown": report.category_breakdown,
        "department_breakdown": report.department_breakdown,
        "has_pdf": bool(report.pdf_path and os.path.exists(report.pdf_path)),
        "has_excel": bool(report.excel_path and os.path.exists(report.excel_path)),
        "generated_by": report.generated_by,
        "created_at": report.created_at,
    }


@router.get("/{report_id}", response_model=dict)
def get_report_detail(
    report_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.query(models.ComplianceReport).filter(models.ComplianceReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")

    return {
        "id": report.id,
        "report_name": report.report_name,
        "report_period": report.report_period,
        "report_date": report.report_date,
        "total_assets": report.total_assets,
        "total_benchmarks": report.total_benchmarks,
        "total_checks": report.total_checks,
        "compliant_count": report.compliant_count,
        "violation_count": report.violation_count,
        "compliance_rate": report.compliance_rate,
        "high_count": report.high_count,
        "medium_count": report.medium_count,
        "low_count": report.low_count,
        "pending_tickets": report.pending_tickets,
        "in_progress_tickets": report.in_progress_tickets,
        "completed_tickets": report.completed_tickets,
        "overdue_tickets": report.overdue_tickets,
        "avg_fix_hours": report.avg_fix_hours,
        "median_fix_hours": report.median_fix_hours,
        "trend_data": report.trend_data,
        "category_breakdown": report.category_breakdown,
        "department_breakdown": report.department_breakdown,
        "has_pdf": bool(report.pdf_path and os.path.exists(report.pdf_path)),
        "has_excel": bool(report.excel_path and os.path.exists(report.excel_path)),
        "generated_by": report.generated_by,
        "created_at": report.created_at,
    }


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    report_type: str = Query("pdf", pattern="^(pdf|excel)$"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = ReportService(db)
    file_path = service.get_report_path(report_id, report_type)

    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="报告文件不存在")

    filename = os.path.basename(file_path)
    media_type = "application/pdf" if report_type == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    write_audit_log(
        db,
        log_type=models.LogType.REPORT,
        action=f"下载报告 {report_type.upper()}: {filename}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="compliance_report",
        target_id=report_id,
    )
    db.commit()

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=media_type,
    )


@router.get("/scheduler/status")
def get_scheduler_status(
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
):
    return scheduler_module.get_scheduler_status()


@router.post("/scheduler/trigger/{job_id}")
def trigger_scheduled_job(
    job_id: str,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    success = scheduler_module.trigger_job(job_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"任务 {job_id} 不存在或调度器未启动")

    write_audit_log(
        db,
        log_type=models.LogType.SYSTEM,
        action=f"手动触发定时任务: {job_id}",
        user=current_user,
        log_level=models.LogLevel.INFO,
    )
    db.commit()

    return {"message": f"任务 {job_id} 已触发"}
