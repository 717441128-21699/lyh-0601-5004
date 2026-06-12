from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float, JSON, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from backend.database import Base


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    ENGINEER = "engineer"
    AUDITOR = "auditor"


class AssetType(str, enum.Enum):
    SERVER = "server"
    APPLICATION = "application"
    DATABASE = "database"
    NETWORK = "network"


class Severity(str, enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TicketStatus(str, enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    PENDING_REVIEW = "pending_review"
    COMPLETED = "completed"
    REJECTED = "rejected"
    ESCALATED = "escalated"


class BenchmarkCategory(str, enum.Enum):
    PASSWORD_POLICY = "password_policy"
    PORT_SECURITY = "port_security"
    PATCH_STATUS = "patch_status"
    ACCESS_CONTROL = "access_control"
    ENCRYPTION = "encryption"
    AUDIT_LOGGING = "audit_logging"
    SERVICE_CONFIG = "service_config"
    OTHER = "other"


class LogType(str, enum.Enum):
    SCAN = "scan"
    TICKET = "ticket"
    USER = "user"
    BENCHMARK = "benchmark"
    REPORT = "report"
    SYSTEM = "system"


class LogLevel(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    role = Column(Enum(UserRole), default=UserRole.ENGINEER, nullable=False)
    department = Column(String(100), nullable=True)
    phone = Column(String(20), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    assigned_tickets = relationship("Ticket", back_populates="assignee", foreign_keys="Ticket.assignee_id")
    escalated_tickets = relationship("Ticket", back_populates="escalated_to", foreign_keys="Ticket.escalated_to_id")
    scan_results = relationship("ScanResult", back_populates="operator")


class Asset(Base):
    __tablename__ = "assets"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    ip_address = Column(String(50), nullable=True, index=True)
    asset_type = Column(Enum(AssetType), nullable=False, index=True)
    os_info = Column(String(200), nullable=True)
    version = Column(String(100), nullable=True)
    owner = Column(String(100), nullable=True)
    department = Column(String(100), nullable=True)
    location = Column(String(200), nullable=True)
    status = Column(String(50), default="active")
    description = Column(Text, nullable=True)
    config_snapshot = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    scan_results = relationship("ScanResult", back_populates="asset", cascade="all, delete-orphan")
    tickets = relationship("Ticket", back_populates="asset")


class SecurityBenchmark(Base):
    __tablename__ = "security_benchmarks"

    id = Column(Integer, primary_key=True, index=True)
    benchmark_id = Column(String(100), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(Enum(BenchmarkCategory), nullable=False, index=True)
    severity = Column(Enum(Severity), nullable=False, index=True)
    asset_type = Column(Enum(AssetType), nullable=True, index=True)
    check_item = Column(String(500), nullable=False)
    expected_value = Column(Text, nullable=False)
    check_method = Column(String(200), nullable=True)
    remediation = Column(Text, nullable=True)
    reference = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    version = Column(String(50), default="1.0")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ScanTask(Base):
    __tablename__ = "scan_tasks"

    id = Column(Integer, primary_key=True, index=True)
    task_name = Column(String(200), nullable=False)
    trigger_type = Column(String(50), default="scheduled")
    status = Column(String(50), default="running")
    start_time = Column(DateTime, default=datetime.now)
    end_time = Column(DateTime, nullable=True)
    total_assets = Column(Integer, default=0)
    scanned_assets = Column(Integer, default=0)
    total_violations = Column(Integer, default=0)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    scan_results = relationship("ScanResult", back_populates="scan_task", cascade="all, delete-orphan")


class ScanResult(Base):
    __tablename__ = "scan_results"

    id = Column(Integer, primary_key=True, index=True)
    scan_task_id = Column(Integer, ForeignKey("scan_tasks.id"), nullable=False)
    asset_id = Column(Integer, ForeignKey("assets.id"), nullable=False)
    benchmark_id = Column(Integer, ForeignKey("security_benchmarks.id"), nullable=False)
    is_compliant = Column(Boolean, nullable=False, index=True)
    actual_value = Column(Text, nullable=True)
    expected_value = Column(Text, nullable=True)
    deviation_detail = Column(Text, nullable=True)
    severity = Column(Enum(Severity), nullable=False, index=True)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    scan_time = Column(DateTime, default=datetime.now, index=True)

    scan_task = relationship("ScanTask", back_populates="scan_results")
    asset = relationship("Asset", back_populates="scan_results")
    operator = relationship("User", back_populates="scan_results")
    ticket = relationship("Ticket", back_populates="scan_result", uselist=False)
    benchmark = relationship("SecurityBenchmark", foreign_keys=[benchmark_id])


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_no = Column(String(50), unique=True, index=True, nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(Enum(Severity), nullable=False, index=True)
    status = Column(Enum(TicketStatus), default=TicketStatus.PENDING, nullable=False, index=True)
    priority = Column(Integer, default=1)

    asset_id = Column(Integer, ForeignKey("assets.id"), nullable=True)
    scan_result_id = Column(Integer, ForeignKey("scan_results.id"), nullable=True, unique=True)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    escalated_to_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    deadline = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    resolved_at = Column(DateTime, nullable=True)
    escalated_at = Column(DateTime, nullable=True)

    last_reminder_at = Column(DateTime, nullable=True)
    reminder_count = Column(Integer, default=0)
    rejection_count = Column(Integer, default=0)
    review_notes = Column(Text, nullable=True)
    remediation_note = Column(Text, nullable=True)

    asset = relationship("Asset", back_populates="tickets")
    scan_result = relationship("ScanResult", back_populates="ticket")
    assignee = relationship("User", back_populates="assigned_tickets", foreign_keys=[assignee_id])
    escalated_to = relationship("User", back_populates="escalated_tickets", foreign_keys=[escalated_to_id])
    history = relationship("TicketHistory", back_populates="ticket", cascade="all, delete-orphan")


class TicketHistory(Base):
    __tablename__ = "ticket_history"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    action = Column(String(50), nullable=False)
    old_status = Column(Enum(TicketStatus), nullable=True)
    new_status = Column(Enum(TicketStatus), nullable=True)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    operator_name = Column(String(100), nullable=True)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)

    ticket = relationship("Ticket", back_populates="history")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=True)
    notify_type = Column(String(50), default="ticket")
    severity = Column(Enum(Severity), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    is_read = Column(Boolean, default=False)
    is_pushed = Column(Boolean, default=False)
    push_channel = Column(String(50), nullable=True)
    push_response = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)


class ComplianceReport(Base):
    __tablename__ = "compliance_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_name = Column(String(200), nullable=False)
    report_period = Column(String(100), nullable=True)
    report_date = Column(DateTime, default=datetime.now, index=True)

    total_assets = Column(Integer, default=0)
    total_benchmarks = Column(Integer, default=0)
    total_checks = Column(Integer, default=0)
    compliant_count = Column(Integer, default=0)
    violation_count = Column(Integer, default=0)
    compliance_rate = Column(Float, default=0.0)

    high_count = Column(Integer, default=0)
    medium_count = Column(Integer, default=0)
    low_count = Column(Integer, default=0)

    pending_tickets = Column(Integer, default=0)
    in_progress_tickets = Column(Integer, default=0)
    completed_tickets = Column(Integer, default=0)
    overdue_tickets = Column(Integer, default=0)

    avg_fix_hours = Column(Float, default=0.0)
    median_fix_hours = Column(Float, default=0.0)

    trend_data = Column(JSON, nullable=True)
    category_breakdown = Column(JSON, nullable=True)
    department_breakdown = Column(JSON, nullable=True)

    pdf_path = Column(String(500), nullable=True)
    excel_path = Column(String(500), nullable=True)

    generated_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    log_type = Column(Enum(LogType), nullable=False, index=True)
    log_level = Column(Enum(LogLevel), default=LogLevel.INFO, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    username = Column(String(100), nullable=True)
    action = Column(String(200), nullable=False)
    target_type = Column(String(100), nullable=True)
    target_id = Column(Integer, nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)
