from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log
from backend.auth import get_password_hash

router = APIRouter(prefix="/api/users", tags=["用户管理"])


@router.get("", response_model=dict)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    role: Optional[models.UserRole] = None,
    keyword: Optional[str] = None,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    query = db.query(models.User)
    if role:
        query = query.filter(models.User.role == role)
    if keyword:
        query = query.filter(
            (models.User.username.contains(keyword)) |
            (models.User.full_name.contains(keyword)) |
            (models.User.email.contains(keyword))
        )

    total = query.count()
    users = query.order_by(models.User.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {"total": total, "page": page, "page_size": page_size, "items": users}


@router.post("", response_model=schemas.UserResponse)
def create_user(
    user_in: schemas.UserCreate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    existing = db.query(models.User).filter(
        (models.User.username == user_in.username) |
        (models.User.email == user_in.email)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名或邮箱已存在")

    user = models.User(
        username=user_in.username,
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
        role=user_in.role,
        department=user_in.department,
        phone=user_in.phone,
        is_active=True,
    )
    db.add(user)
    db.flush()

    write_audit_log(
        db,
        log_type=models.LogType.USER,
        action=f"创建用户: {user.username}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}", response_model=schemas.UserResponse)
def get_user(
    user_id: int,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


@router.put("/{user_id}", response_model=schemas.UserResponse)
def update_user(
    user_id: int,
    user_in: schemas.UserUpdate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    update_data = user_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)
    user.updated_at = datetime.now()

    write_audit_log(
        db,
        log_type=models.LogType.USER,
        action=f"更新用户: {user.username}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="user",
        target_id=user.id,
        details=update_data,
    )
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    username = user.username
    db.delete(user)

    write_audit_log(
        db,
        log_type=models.LogType.USER,
        action=f"删除用户: {username}",
        user=current_user,
        log_level=models.LogLevel.WARNING,
        target_type="user",
        target_id=user_id,
    )
    db.commit()
    return {"message": "删除成功"}


@router.get("/options/list")
def get_user_options(
    role: Optional[models.UserRole] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.User).filter(models.User.is_active == True)
    if role:
        query = query.filter(models.User.role == role)
    users = query.all()
    return [
        {"value": u.id, "label": f"{u.full_name or u.username} ({u.role.value})", "department": u.department}
        for u in users
    ]
