from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime
import enum

from backend.models import (
    UserRole, AssetType, Severity, TicketStatus,
    BenchmarkCategory, LogType, LogLevel
)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    username: Optional[str] = None


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    role: UserRole = UserRole.ENGINEER
    department: Optional[str] = None
    phone: Optional[str] = None


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    department: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None


class UserPasswordChange(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=6)


class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AssetBase(BaseModel):
    name: str = Field(..., max_length=200)
    ip_address: Optional[str] = None
    asset_type: AssetType
    os_info: Optional[str] = None
    version: Optional[str] = None
    owner: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = "active"
    description: Optional[str] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class AssetCreate(AssetBase):
    pass


class AssetUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[str] = None
    asset_type: Optional[AssetType] = None
    os_info: Optional[str] = None
    version: Optional[str] = None
    owner: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = None
    description: Optional[str] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class AssetResponse(AssetBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SecurityBenchmarkBase(BaseModel):
    benchmark_id: str = Field(..., max_length=100)
    name: str = Field(..., max_length=200)
    category: BenchmarkCategory
    severity: Severity
    asset_type: Optional[AssetType] = None
    check_item: str = Field(..., max_length=500)
    expected_value: str
    check_method: Optional[str] = None
    remediation: Optional[str] = None
    reference: Optional[str] = None
    is_active: Optional[bool] = True
    version: Optional[str] = "1.0"


class SecurityBenchmarkCreate(SecurityBenchmarkBase):
    pass


class SecurityBenchmarkUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[BenchmarkCategory] = None
    severity: Optional[Severity] = None
    asset_type: Optional[AssetType] = None
    check_item: Optional[str] = None
    expected_value: Optional[str] = None
    check_method: Optional[str] = None
    remediation: Optional[str] = None
    reference: Optional[str] = None
    is_active: Optional[bool] = None
    version: Optional[str] = None


class SecurityBenchmarkResponse(SecurityBenchmarkBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ScanTaskBase(BaseModel):
    task_name: str = Field(..., max_length=200)
    trigger_type: Optional[str] = "manual"


class ScanTaskResponse(BaseModel):
    id: int
    task_name: str
    trigger_type: str
    status: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    total_assets: int = 0
    scanned_assets: int = 0
    total_violations: int = 0
    created_at: datetime

    class Config:
        from_attributes = True


class ScanResultResponse(BaseModel):
    id: int
    scan_task_id: int
    asset_id: int
    benchmark_id: int
    is_compliant: bool
    actual_value: Optional[str] = None
    expected_value: Optional[str] = None
    deviation_detail: Optional[str] = None
    severity: Severity
    scan_time: datetime
    asset_name: Optional[str] = None
    benchmark_name: Optional[str] = None

    class Config:
        from_attributes = True


class TicketBase(BaseModel):
    title: str = Field(..., max_length=500)
    description: Optional[str] = None
    severity: Severity
    asset_id: Optional[int] = None
    assignee_id: Optional[int] = None


class TicketCreate(TicketBase):
    scan_result_id: Optional[int] = None


class TicketUpdate(BaseModel):
    status: Optional[TicketStatus] = None
    assignee_id: Optional[int] = None
    priority: Optional[int] = None
    review_notes: Optional[str] = None
    remediation_note: Optional[str] = None
    description: Optional[str] = None


class TicketAction(BaseModel):
    action: str
    comment: Optional[str] = None
    remediation_note: Optional[str] = None


class TicketHistoryResponse(BaseModel):
    id: int
    ticket_id: int
    action: str
    old_status: Optional[TicketStatus] = None
    new_status: Optional[TicketStatus] = None
    operator_name: Optional[str] = None
    comment: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class TicketResponse(BaseModel):
    id: int
    ticket_no: str
    title: str
    description: Optional[str] = None
    severity: Severity
    status: TicketStatus
    priority: int
    asset_id: Optional[int] = None
    asset_name: Optional[str] = None
    scan_result_id: Optional[int] = None
    assignee_id: Optional[int] = None
    assignee_name: Optional[str] = None
    escalated_to_id: Optional[int] = None
    escalated_to_name: Optional[str] = None
    deadline: datetime
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    escalated_at: Optional[datetime] = None
    reminder_count: int = 0
    rejection_count: int = 0
    review_notes: Optional[str] = None
    remediation_note: Optional[str] = None
    history: List[TicketHistoryResponse] = []

    class Config:
        from_attributes = True


class NotificationResponse(BaseModel):
    id: int
    title: str
    content: Optional[str] = None
    notify_type: str
    severity: Optional[Severity] = None
    ticket_id: Optional[int] = None
    is_read: bool
    is_pushed: bool
    push_channel: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ComplianceReportResponse(BaseModel):
    id: int
    report_name: str
    report_period: Optional[str] = None
    report_date: datetime
    total_assets: int = 0
    total_benchmarks: int = 0
    total_checks: int = 0
    compliant_count: int = 0
    violation_count: int = 0
    compliance_rate: float = 0.0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    pending_tickets: int = 0
    in_progress_tickets: int = 0
    completed_tickets: int = 0
    overdue_tickets: int = 0
    avg_fix_hours: float = 0.0
    median_fix_hours: float = 0.0
    trend_data: Optional[Dict[str, Any]] = None
    category_breakdown: Optional[Dict[str, Any]] = None
    department_breakdown: Optional[Dict[str, Any]] = None
    has_pdf: bool = False
    has_excel: bool = False
    generated_by: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AuditLogResponse(BaseModel):
    id: int
    log_type: LogType
    log_level: LogLevel
    user_id: Optional[int] = None
    username: Optional[str] = None
    action: str
    target_type: Optional[str] = None
    target_id: Optional[int] = None
    details: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ScanExecuteRequest(BaseModel):
    asset_ids: Optional[List[int]] = None
    benchmark_ids: Optional[List[int]] = None
    task_name: Optional[str] = None


class BenchmarkUploadResult(BaseModel):
    success: int = 0
    updated: int = 0
    failed: int = 0
    errors: List[str] = []
    affected_assets: int = 0


class DashboardStats(BaseModel):
    total_assets: int = 0
    total_benchmarks: int = 0
    pending_tickets: int = 0
    overdue_tickets: int = 0
    compliance_rate: float = 0.0
    high_violations: int = 0
    medium_violations: int = 0
    low_violations: int = 0
    today_scans: int = 0
    avg_fix_hours: float = 0.0


class PaginationResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[Any]
