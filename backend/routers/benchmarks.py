from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
import io

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log
from backend.services import BenchmarkService
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api/benchmarks", tags=["安全基准"])


@router.get("", response_model=dict)
def list_benchmarks(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    category: Optional[models.BenchmarkCategory] = None,
    severity: Optional[models.Severity] = None,
    is_active: Optional[bool] = None,
    keyword: Optional[str] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.SecurityBenchmark)
    if category:
        query = query.filter(models.SecurityBenchmark.category == category)
    if severity:
        query = query.filter(models.SecurityBenchmark.severity == severity)
    if is_active is not None:
        query = query.filter(models.SecurityBenchmark.is_active == is_active)
    if keyword:
        query = query.filter(
            (models.SecurityBenchmark.name.contains(keyword)) |
            (models.SecurityBenchmark.benchmark_id.contains(keyword)) |
            (models.SecurityBenchmark.check_item.contains(keyword))
        )

    total = query.count()
    benchmarks = query.order_by(
        models.SecurityBenchmark.category,
        models.SecurityBenchmark.severity,
    ).offset((page - 1) * page_size).limit(page_size).all()

    return {"total": total, "page": page, "page_size": page_size, "items": benchmarks}


@router.post("", response_model=schemas.SecurityBenchmarkResponse)
def create_benchmark(
    benchmark_in: schemas.SecurityBenchmarkCreate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    existing = db.query(models.SecurityBenchmark).filter(
        models.SecurityBenchmark.benchmark_id == benchmark_in.benchmark_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"基准ID {benchmark_in.benchmark_id} 已存在")

    benchmark = models.SecurityBenchmark(**benchmark_in.model_dump())
    db.add(benchmark)
    db.flush()

    write_audit_log(
        db,
        log_type=models.LogType.BENCHMARK,
        action=f"创建安全基准: {benchmark.benchmark_id}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="security_benchmark",
        target_id=benchmark.id,
    )
    db.commit()
    db.refresh(benchmark)
    return benchmark


@router.get("/{benchmark_id}", response_model=schemas.SecurityBenchmarkResponse)
def get_benchmark(
    benchmark_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    benchmark = db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.id == benchmark_id).first()
    if not benchmark:
        raise HTTPException(status_code=404, detail="安全基准不存在")
    return benchmark


@router.put("/{benchmark_id}", response_model=schemas.SecurityBenchmarkResponse)
def update_benchmark(
    benchmark_id: int,
    benchmark_in: schemas.SecurityBenchmarkUpdate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    benchmark = db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.id == benchmark_id).first()
    if not benchmark:
        raise HTTPException(status_code=404, detail="安全基准不存在")

    update_data = benchmark_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(benchmark, field, value)
    benchmark.updated_at = datetime.now()

    write_audit_log(
        db,
        log_type=models.LogType.BENCHMARK,
        action=f"更新安全基准: {benchmark.benchmark_id}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="security_benchmark",
        target_id=benchmark.id,
        details=update_data,
    )
    db.commit()
    db.refresh(benchmark)
    return benchmark


@router.delete("/{benchmark_id}")
def delete_benchmark(
    benchmark_id: int,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    benchmark = db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.id == benchmark_id).first()
    if not benchmark:
        raise HTTPException(status_code=404, detail="安全基准不存在")

    bid = benchmark.benchmark_id
    db.delete(benchmark)

    write_audit_log(
        db,
        log_type=models.LogType.BENCHMARK,
        action=f"删除安全基准: {bid}",
        user=current_user,
        log_level=models.LogLevel.WARNING,
        target_type="security_benchmark",
        target_id=benchmark_id,
    )
    db.commit()
    return {"message": "删除成功"}


@router.post("/upload", response_model=schemas.BenchmarkUploadResult)
def upload_benchmarks(
    file: UploadFile = File(...),
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="仅支持CSV格式文件")

    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件内容为空")

    service = BenchmarkService(db, current_user)
    result = service.upload_and_import(file.filename, content)
    db.commit()
    return result


@router.get("/export/template")
def download_template(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    csv_content = """benchmark_id,name,category,severity,asset_type,check_item,expected_value,check_method,remediation,reference,is_active,version
PWD-001,口令最小长度要求,password_policy,high,server,min_password_length,12,gte,修改口令策略，要求最小长度不低于12位,GB/T 22239-2019,1,1.0
PRT-001,防火墙启用状态,port_security,high,,firewall_enabled,enabled,iequals,启用系统防火墙,,1,1.0
PTC-001,紧急补丁安装,patch_status,high,,critical_patches,0,lte,立即安装所有紧急级别安全补丁,,1,1.0
"""
    stream = io.BytesIO(csv_content.encode("utf-8-sig"))
    return StreamingResponse(
        stream,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=benchmark_template.csv"}
    )


@router.get("/export/data")
def export_benchmarks(
    category: Optional[models.BenchmarkCategory] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = BenchmarkService(db, current_user)
    csv_content = service.export_benchmarks(category)
    stream = io.BytesIO(csv_content.encode("utf-8-sig"))
    return StreamingResponse(
        stream,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=benchmarks_{datetime.now().strftime('%Y%m%d')}.csv"}
    )


@router.get("/statistics/summary")
def get_benchmark_statistics(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = BenchmarkService(db)
    return service.get_benchmark_statistics()
