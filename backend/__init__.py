from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from backend.config import settings
from backend.init_data import init_database
from backend.routers import all_routers
from backend.scheduler import init_scheduler, shutdown_scheduler
from backend.utils.logger import get_logger

logger = get_logger()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="安全合规管理系统 - 自动扫描、工单管理、合规报告一体化平台",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    logger.info(f"启动 {settings.APP_NAME} v{settings.APP_VERSION}...")
    init_database()
    init_scheduler()

    static_dir = os.path.join(settings.PROJECT_ROOT, "frontend", "dist")
    if os.path.exists(static_dir):
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
        logger.info("已挂载前端静态资源")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("关闭系统...")
    shutdown_scheduler()


for router in all_routers:
    app.include_router(router)


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": os.times(),
    }


@app.get("/api/info")
async def system_info():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "features": [
            "每日安全配置基线自动扫描",
            "安全基准与资产自动比对",
            "违规偏离自动生成整改工单",
            "按严重程度分级设置截止时间",
            "超时自动升级至部门主管",
            "定时催办提醒机制",
            "整改完成自动复检",
            "不达标退回并提升优先级",
            "CSV格式安全基准文件上传",
            "数据完整性校验与影响分析",
            "每日合规态势报告生成",
            "PDF/Excel导出带趋势图表",
            "详细操作日志记录",
            "高风险偏离实时推送",
        ],
        "severity_rules": {
            "high": f"{settings.HIGH_SEVERITY_HOURS}小时截止",
            "medium": f"{settings.MEDIUM_SEVERITY_HOURS}小时截止",
            "low": f"{settings.LOW_SEVERITY_HOURS // 24}天截止",
        },
        "schedules": {
            "daily_scan": f"每天 {settings.SCAN_SCHEDULE_HOUR:02d}:{settings.SCAN_SCHEDULE_MINUTE:02d}",
            "daily_report": f"每天 {settings.REPORT_SCHEDULE_HOUR:02d}:{settings.REPORT_SCHEDULE_MINUTE:02d}",
            "ticket_reminder": f"每 {settings.REMINDER_INTERVAL_HOURS} 小时",
        },
    }
