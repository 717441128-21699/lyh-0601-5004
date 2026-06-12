from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from datetime import timedelta
from sqlalchemy.orm import Session

from backend.database import get_db
from backend import models, schemas
from backend.auth import (
    authenticate_user, create_access_token, get_current_user,
    verify_password, get_password_hash,
)
from backend.config import settings
from backend.utils.logger import write_audit_log

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        write_audit_log(
            db,
            log_type=models.LogType.USER,
            action=f"登录失败: 用户名 {form_data.username}",
            log_level=models.LogLevel.WARNING,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role.value},
        expires_delta=access_token_expires,
    )

    write_audit_log(
        db,
        log_type=models.LogType.USER,
        action="用户登录",
        user=user,
        log_level=models.LogLevel.INFO,
    )
    db.commit()

    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=schemas.UserResponse)
def get_current_user_info(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(
    data: schemas.UserPasswordChange,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(data.old_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="原密码错误")

    current_user.hashed_password = get_password_hash(data.new_password)
    current_user.updated_at = __import__("datetime").datetime.now()

    write_audit_log(
        db,
        log_type=models.LogType.USER,
        action="修改密码",
        user=current_user,
        log_level=models.LogLevel.INFO,
    )
    db.commit()
    return {"message": "密码修改成功"}
