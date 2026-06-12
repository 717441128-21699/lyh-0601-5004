from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log

router = APIRouter(prefix="/api/assets", tags=["资产管理"])


@router.get("", response_model=dict)
def list_assets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    asset_type: Optional[models.AssetType] = None,
    department: Optional[str] = None,
    keyword: Optional[str] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Asset)
    if asset_type:
        query = query.filter(models.Asset.asset_type == asset_type)
    if department:
        query = query.filter(models.Asset.department == department)
    if keyword:
        query = query.filter(
            (models.Asset.name.contains(keyword)) |
            (models.Asset.ip_address.contains(keyword)) |
            (models.Asset.owner.contains(keyword))
        )

    total = query.count()
    assets = query.order_by(models.Asset.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {"total": total, "page": page, "page_size": page_size, "items": assets}


@router.post("", response_model=schemas.AssetResponse)
def create_asset(
    asset_in: schemas.AssetCreate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    asset = models.Asset(**asset_in.model_dump())
    db.add(asset)
    db.flush()

    write_audit_log(
        db,
        log_type=models.LogType.SYSTEM,
        action=f"创建资产: {asset.name}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="asset",
        target_id=asset.id,
    )
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{asset_id}", response_model=schemas.AssetResponse)
def get_asset(
    asset_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = db.query(models.Asset).filter(models.Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="资产不存在")
    return asset


@router.put("/{asset_id}", response_model=schemas.AssetResponse)
def update_asset(
    asset_id: int,
    asset_in: schemas.AssetUpdate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    asset = db.query(models.Asset).filter(models.Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="资产不存在")

    update_data = asset_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(asset, field, value)
    asset.updated_at = datetime.now()

    write_audit_log(
        db,
        log_type=models.LogType.SYSTEM,
        action=f"更新资产: {asset.name}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="asset",
        target_id=asset.id,
        details=update_data,
    )
    db.commit()
    db.refresh(asset)
    return asset


@router.delete("/{asset_id}")
def delete_asset(
    asset_id: int,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    asset = db.query(models.Asset).filter(models.Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="资产不存在")

    asset_name = asset.name
    db.delete(asset)

    write_audit_log(
        db,
        log_type=models.LogType.SYSTEM,
        action=f"删除资产: {asset_name}",
        user=current_user,
        log_level=models.LogLevel.WARNING,
        target_type="asset",
        target_id=asset_id,
    )
    db.commit()
    return {"message": "删除成功"}


@router.get("/statistics/summary")
def get_asset_statistics(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total = db.query(models.Asset).count()
    active = db.query(models.Asset).filter(models.Asset.status == "active").count()

    by_type = {}
    for t in models.AssetType:
        by_type[t.value] = db.query(models.Asset).filter(models.Asset.asset_type == t).count()

    departments = db.query(models.Asset.department).distinct().all()
    by_department = {}
    for (dept,) in departments:
        if dept:
            by_department[dept] = db.query(models.Asset).filter(models.Asset.department == dept).count()

    return {
        "total": total,
        "active": active,
        "inactive": total - active,
        "by_type": by_type,
        "by_department": by_department,
    }


@router.get("/options/departments")
def get_departments(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    departments = db.query(models.Asset.department).distinct().all()
    return [d[0] for d in departments if d[0]]


@router.get("/options/list")
def get_asset_options(
    asset_type: Optional[models.AssetType] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Asset).filter(models.Asset.status == "active")
    if asset_type:
        query = query.filter(models.Asset.asset_type == asset_type)
    assets = query.all()
    return [
        {"value": a.id, "label": f"{a.name} ({a.ip_address or a.asset_type.value})"}
        for a in assets
    ]
