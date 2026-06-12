from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log
from backend.services import SecurityScanEngine, TicketService

router = APIRouter(prefix="/api/scans", tags=["安全扫描"])


@router.get("/tasks", response_model=dict)
def list_scan_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    trigger_type: Optional[str] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.ScanTask)
    if status:
        query = query.filter(models.ScanTask.status == status)
    if trigger_type:
        query = query.filter(models.ScanTask.trigger_type == trigger_type)

    total = query.count()
    tasks = query.order_by(models.ScanTask.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {"total": total, "page": page, "page_size": page_size, "items": tasks}


@router.post("/tasks/execute", response_model=schemas.ScanTaskResponse)
def execute_scan(
    request: schemas.ScanExecuteRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scanner = SecurityScanEngine(db, current_user)
    scan_task = scanner.execute_scan(
        asset_ids=request.asset_ids,
        benchmark_ids=request.benchmark_ids,
        task_name=request.task_name,
    )

    ticket_service = TicketService(db, current_user)
    ticket_service.create_tickets_from_scan_task(scan_task)

    db.commit()
    db.refresh(scan_task)
    return scan_task


@router.get("/tasks/{task_id}", response_model=dict)
def get_scan_task_detail(
    task_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    only_violation: bool = Query(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scan_task = db.query(models.ScanTask).filter(models.ScanTask.id == task_id).first()
    if not scan_task:
        raise HTTPException(status_code=404, detail="扫描任务不存在")

    query = db.query(models.ScanResult).filter(models.ScanResult.scan_task_id == task_id)
    if only_violation:
        query = query.filter(models.ScanResult.is_compliant == False)

    total = query.count()
    results = query.order_by(models.ScanResult.severity, models.ScanResult.id).offset((page - 1) * page_size).limit(page_size).all()

    result_items = []
    for r in results:
        item = {
            "id": r.id,
            "asset_id": r.asset_id,
            "asset_name": r.asset.name if r.asset else None,
            "asset_ip": r.asset.ip_address if r.asset else None,
            "benchmark_id": r.benchmark_id,
            "benchmark_name": r.benchmark.name if r.benchmark else None,
            "benchmark_category": r.benchmark.category.value if r.benchmark else None,
            "is_compliant": r.is_compliant,
            "actual_value": r.actual_value,
            "expected_value": r.expected_value,
            "deviation_detail": r.deviation_detail,
            "severity": r.severity.value,
            "scan_time": r.scan_time,
        }
        result_items.append(item)

    return {
        "task": scan_task,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": result_items,
    }


@router.get("/results/latest")
def get_latest_scan_results(
    asset_id: Optional[int] = None,
    only_violation: bool = Query(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    last_task = (
        db.query(models.ScanTask)
        .filter(models.ScanTask.status == "completed")
        .order_by(models.ScanTask.created_at.desc())
        .first()
    )
    if not last_task:
        return {"task": None, "items": [], "summary": {}}

    query = db.query(models.ScanResult).filter(models.ScanResult.scan_task_id == last_task.id)
    if asset_id:
        query = query.filter(models.ScanResult.asset_id == asset_id)
    if only_violation:
        query = query.filter(models.ScanResult.is_compliant == False)

    results = query.order_by(models.ScanResult.severity, models.ScanResult.asset_id).all()

    total = len(results)
    violations = sum(1 for r in results if not r.is_compliant)
    high = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.HIGH)
    medium = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.MEDIUM)
    low = sum(1 for r in results if not r.is_compliant and r.severity == models.Severity.LOW)

    result_items = []
    for r in results:
        result_items.append({
            "id": r.id,
            "asset_id": r.asset_id,
            "asset_name": r.asset.name if r.asset else None,
            "asset_ip": r.asset.ip_address if r.asset else None,
            "benchmark_name": r.benchmark.name if r.benchmark else None,
            "benchmark_category": r.benchmark.category.value if r.benchmark else None,
            "is_compliant": r.is_compliant,
            "deviation_detail": r.deviation_detail,
            "severity": r.severity.value,
            "scan_time": r.scan_time,
        })

    return {
        "task": last_task,
        "items": result_items,
        "summary": {
            "total": total,
            "compliant": total - violations,
            "violations": violations,
            "high": high,
            "medium": medium,
            "low": low,
            "compliance_rate": round((total - violations) / total * 100, 2) if total else 100.0,
        },
    }


@router.post("/results/{result_id}/recheck")
def recheck_result(
    result_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scanner = SecurityScanEngine(db, current_user)
    is_compliant, message = scanner.recheck_violation(result_id)
    db.commit()

    return {
        "is_compliant": is_compliant,
        "message": message,
    }
