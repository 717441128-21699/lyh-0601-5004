import os
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    APP_NAME: str = "安全合规管理系统"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
    PROJECT_ROOT: str = os.path.dirname(BASE_DIR)

    DATABASE_URL: str = f"sqlite:///{os.path.join(PROJECT_ROOT, 'data', 'security.db')}"
    DATA_DIR: str = os.path.join(PROJECT_ROOT, "data")
    UPLOAD_DIR: str = os.path.join(DATA_DIR, "uploads")
    REPORT_DIR: str = os.path.join(DATA_DIR, "reports")
    LOG_DIR: str = os.path.join(DATA_DIR, "logs")

    SECRET_KEY: str = "security-compliance-management-secret-key-2024"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    SCAN_SCHEDULE_HOUR: int = 2
    SCAN_SCHEDULE_MINUTE: int = 0
    REPORT_SCHEDULE_HOUR: int = 3
    REPORT_SCHEDULE_MINUTE: int = 0
    REMINDER_INTERVAL_HOURS: int = 4

    HIGH_SEVERITY_HOURS: int = 24
    MEDIUM_SEVERITY_HOURS: int = 72
    LOW_SEVERITY_HOURS: int = 168

    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_PASSWORD: str = "admin123"

    WEBHOOK_URL: Optional[str] = None
    ENABLE_WEBHOOK: bool = False

    CORS_ORIGINS: list = ["*"]

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

for directory in [settings.DATA_DIR, settings.UPLOAD_DIR, settings.REPORT_DIR, settings.LOG_DIR]:
    os.makedirs(directory, exist_ok=True)
