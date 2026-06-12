from datetime import datetime, timedelta
import random
import json

from sqlalchemy.orm import Session

from backend.database import engine, Base, SessionLocal
from backend import models
from backend.auth import get_password_hash
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger()


def init_database() -> None:
    Base.metadata.create_all(bind=engine)
    logger.info("数据库表结构初始化完成")

    db = SessionLocal()
    try:
        _init_default_users(db)
        _init_default_benchmarks(db)
        _init_sample_assets(db)
        db.commit()
        logger.info("初始数据加载完成")
    except Exception as e:
        logger.error(f"初始数据加载失败: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


def _init_default_users(db: Session) -> None:
    existing_admin = db.query(models.User).filter(
        models.User.username == settings.DEFAULT_ADMIN_USERNAME
    ).first()
    if not existing_admin:
        admin = models.User(
            username=settings.DEFAULT_ADMIN_USERNAME,
            email="admin@security.local",
            full_name="系统管理员",
            hashed_password=get_password_hash(settings.DEFAULT_ADMIN_PASSWORD),
            role=models.UserRole.ADMIN,
            department="信息安全部",
            phone="13800000000",
            is_active=True,
        )
        db.add(admin)
        logger.info(f"创建默认管理员用户: {settings.DEFAULT_ADMIN_USERNAME}/{settings.DEFAULT_ADMIN_PASSWORD}")

    sample_users = [
        {
            "username": "manager_it",
            "email": "manager_it@security.local",
            "full_name": "张经理",
            "password": "123456",
            "role": models.UserRole.MANAGER,
            "department": "信息技术部",
            "phone": "13800000001",
        },
        {
            "username": "manager_ops",
            "email": "manager_ops@security.local",
            "full_name": "李运维",
            "password": "123456",
            "role": models.UserRole.MANAGER,
            "department": "运维管理部",
            "phone": "13800000002",
        },
        {
            "username": "engineer01",
            "email": "eng01@security.local",
            "full_name": "王工程师",
            "password": "123456",
            "role": models.UserRole.ENGINEER,
            "department": "信息技术部",
            "phone": "13800000003",
        },
        {
            "username": "engineer02",
            "email": "eng02@security.local",
            "full_name": "赵工程师",
            "password": "123456",
            "role": models.UserRole.ENGINEER,
            "department": "运维管理部",
            "phone": "13800000004",
        },
        {
            "username": "auditor",
            "email": "auditor@security.local",
            "full_name": "刘审计",
            "password": "123456",
            "role": models.UserRole.AUDITOR,
            "department": "审计合规部",
            "phone": "13800000005",
        },
    ]

    for u in sample_users:
        existing = db.query(models.User).filter(models.User.username == u["username"]).first()
        if not existing:
            user = models.User(
                username=u["username"],
                email=u["email"],
                full_name=u["full_name"],
                hashed_password=get_password_hash(u["password"]),
                role=u["role"],
                department=u["department"],
                phone=u["phone"],
                is_active=True,
            )
            db.add(user)


def _init_default_benchmarks(db: Session) -> None:
    count = db.query(models.SecurityBenchmark).count()
    if count > 0:
        return

    benchmarks_data = [
        {
            "benchmark_id": "PWD-001",
            "name": "口令最小长度要求",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.HIGH,
            "check_item": "min_password_length",
            "expected_value": "gte",
            "check_method": "gte",
            "remediation": "修改口令策略，要求最小长度不低于12位",
            "reference": "GB/T 22239-2019 第三级 8.3.3.1",
            "asset_type": models.AssetType.SERVER,
        },
        {
            "benchmark_id": "PWD-001_VAL",
            "name": "口令最小长度要求",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.HIGH,
            "check_item": "min_password_length",
            "expected_value": "12",
            "check_method": "gte",
            "remediation": "修改口令策略，要求最小长度不低于12位",
            "reference": "GB/T 22239-2019",
        },
        {
            "benchmark_id": "PWD-002",
            "name": "口令复杂度要求",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.HIGH,
            "check_item": "password_complexity",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用口令复杂度策略，要求包含大小写字母、数字和特殊字符",
            "reference": "GB/T 22239-2019",
        },
        {
            "benchmark_id": "PWD-003",
            "name": "口令历史记录限制",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.MEDIUM,
            "check_item": "password_history",
            "expected_value": "5",
            "check_method": "gte",
            "remediation": "配置口令历史记录，禁止使用最近5次的历史口令",
        },
        {
            "benchmark_id": "PWD-004",
            "name": "口令最大有效期",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.MEDIUM,
            "check_item": "max_password_age_days",
            "expected_value": "90",
            "check_method": "lte",
            "remediation": "设置口令最长有效期不超过90天",
        },
        {
            "benchmark_id": "PWD-005",
            "name": "账户锁定阈值",
            "category": models.BenchmarkCategory.PASSWORD_POLICY,
            "severity": models.Severity.MEDIUM,
            "check_item": "account_lockout_threshold",
            "expected_value": "5",
            "check_method": "lte",
            "remediation": "设置连续5次登录失败后锁定账户",
        },
        {
            "benchmark_id": "PRT-001",
            "name": "禁止高危端口开放",
            "category": models.BenchmarkCategory.PORT_SECURITY,
            "severity": models.Severity.HIGH,
            "check_item": "open_ports",
            "expected_value": "23,135,137,138,139,445,1433,3306,3389,5900",
            "check_method": "port_scan",
            "remediation": "关闭不必要的高危端口，如Telnet(23)、SMB(445)、RDP(3389)等",
            "reference": "等保2.0边界安全要求",
        },
        {
            "benchmark_id": "PRT-002",
            "name": "防火墙启用状态",
            "category": models.BenchmarkCategory.PORT_SECURITY,
            "severity": models.Severity.HIGH,
            "check_item": "firewall_enabled",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用系统防火墙，配置严格的访问控制策略",
        },
        {
            "benchmark_id": "PTC-001",
            "name": "紧急补丁安装状态",
            "category": models.BenchmarkCategory.PATCH_STATUS,
            "severity": models.Severity.HIGH,
            "check_item": "critical_patches",
            "expected_value": "0",
            "check_method": "lte",
            "remediation": "立即安装所有紧急级别安全补丁",
        },
        {
            "benchmark_id": "PTC-002",
            "name": "高危补丁安装状态",
            "category": models.BenchmarkCategory.PATCH_STATUS,
            "severity": models.Severity.MEDIUM,
            "check_item": "high_patches",
            "expected_value": "0",
            "check_method": "lte",
            "remediation": "在72小时内安装所有高危险级别安全补丁",
        },
        {
            "benchmark_id": "PTC-003",
            "name": "中危补丁安装状态",
            "category": models.BenchmarkCategory.PATCH_STATUS,
            "severity": models.Severity.LOW,
            "check_item": "medium_patches",
            "expected_value": "5",
            "check_method": "lte",
            "remediation": "计划安装中危级别安全补丁，避免漏洞积压",
        },
        {
            "benchmark_id": "PTC-004",
            "name": "系统自动更新启用",
            "category": models.BenchmarkCategory.PATCH_STATUS,
            "severity": models.Severity.MEDIUM,
            "check_item": "os_update_enabled",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用系统自动更新功能，确保补丁及时安装",
        },
        {
            "benchmark_id": "ACC-001",
            "name": "匿名访问控制",
            "category": models.BenchmarkCategory.ACCESS_CONTROL,
            "severity": models.Severity.HIGH,
            "check_item": "anonymous_access",
            "expected_value": "disabled",
            "check_method": "iequals",
            "remediation": "禁用匿名访问，确保所有访问需身份验证",
        },
        {
            "benchmark_id": "ACC-002",
            "name": "默认口令修改",
            "category": models.BenchmarkCategory.ACCESS_CONTROL,
            "severity": models.Severity.HIGH,
            "check_item": "default_password_changed",
            "expected_value": "yes",
            "check_method": "iequals",
            "remediation": "立即修改所有默认账户的默认口令",
        },
        {
            "benchmark_id": "ACC-003",
            "name": "Root远程登录限制",
            "category": models.BenchmarkCategory.ACCESS_CONTROL,
            "severity": models.Severity.HIGH,
            "check_item": "root_remote_login",
            "expected_value": "disabled",
            "check_method": "iequals",
            "remediation": "禁止root账户直接远程登录，使用普通账户登录后sudo提权",
            "asset_type": models.AssetType.SERVER,
        },
        {
            "benchmark_id": "ACC-004",
            "name": "多因素认证启用",
            "category": models.BenchmarkCategory.ACCESS_CONTROL,
            "severity": models.Severity.MEDIUM,
            "check_item": "mfa_enabled",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "为所有管理账户启用双因素或多因素认证",
        },
        {
            "benchmark_id": "ENC-001",
            "name": "静态数据加密",
            "category": models.BenchmarkCategory.ENCRYPTION,
            "severity": models.Severity.MEDIUM,
            "check_item": "data_at_rest_encryption",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "对敏感数据启用静态加密存储",
        },
        {
            "benchmark_id": "ENC-002",
            "name": "传输数据加密",
            "category": models.BenchmarkCategory.ENCRYPTION,
            "severity": models.Severity.HIGH,
            "check_item": "data_in_transit_encryption",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用TLS/SSL对数据传输进行加密保护",
        },
        {
            "benchmark_id": "ENC-003",
            "name": "TLS协议版本",
            "category": models.BenchmarkCategory.ENCRYPTION,
            "severity": models.Severity.HIGH,
            "check_item": "ssl_tls_version",
            "expected_value": "TLSv1.2",
            "check_method": "contains",
            "remediation": "升级TLS协议至1.2或以上版本，禁用TLS1.0/1.1及SSLv3",
        },
        {
            "benchmark_id": "AUD-001",
            "name": "审计日志启用",
            "category": models.BenchmarkCategory.AUDIT_LOGGING,
            "severity": models.Severity.HIGH,
            "check_item": "audit_log_enabled",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用系统审计日志功能，记录关键操作和安全事件",
        },
        {
            "benchmark_id": "AUD-002",
            "name": "日志保留时长",
            "category": models.BenchmarkCategory.AUDIT_LOGGING,
            "severity": models.Severity.MEDIUM,
            "check_item": "log_retention_days",
            "expected_value": "180",
            "check_method": "gte",
            "remediation": "配置日志保留时间不少于180天，满足等保合规要求",
        },
        {
            "benchmark_id": "AUD-003",
            "name": "日志完整性校验",
            "category": models.BenchmarkCategory.AUDIT_LOGGING,
            "severity": models.Severity.MEDIUM,
            "check_item": "log_integrity_check",
            "expected_value": "enabled",
            "check_method": "iequals",
            "remediation": "启用日志完整性校验机制，防止日志被篡改",
        },
        {
            "benchmark_id": "SVC-001",
            "name": "不必要服务禁用",
            "category": models.BenchmarkCategory.SERVICE_CONFIG,
            "severity": models.Severity.MEDIUM,
            "check_item": "unnecessary_services",
            "expected_value": "stopped",
            "check_method": "iequals",
            "remediation": "停止并禁用所有不需要的系统服务，减少攻击面",
        },
        {
            "benchmark_id": "SVC-002",
            "name": "调试模式禁用",
            "category": models.BenchmarkCategory.SERVICE_CONFIG,
            "severity": models.Severity.HIGH,
            "check_item": "debug_mode",
            "expected_value": "disabled",
            "check_method": "iequals",
            "remediation": "禁用生产环境的调试模式，防止敏感信息泄露",
        },
        {
            "benchmark_id": "SVC-003",
            "name": "关键文件权限",
            "category": models.BenchmarkCategory.SERVICE_CONFIG,
            "severity": models.Severity.MEDIUM,
            "check_item": "file_permissions",
            "expected_value": "0644",
            "check_method": "equals",
            "remediation": "设置关键配置文件权限为644，禁止普通用户修改",
            "asset_type": models.AssetType.SERVER,
        },
    ]

    for b in benchmarks_data:
        benchmark = models.SecurityBenchmark(
            benchmark_id=b["benchmark_id"],
            name=b["name"],
            category=b["category"],
            severity=b["severity"],
            asset_type=b.get("asset_type"),
            check_item=b["check_item"],
            expected_value=b["expected_value"],
            check_method=b.get("check_method"),
            remediation=b.get("remediation"),
            reference=b.get("reference"),
            is_active=True,
            version="1.0",
        )
        db.add(benchmark)

    logger.info(f"加载默认安全基准: {len(benchmarks_data)} 条")


def _init_sample_assets(db: Session) -> None:
    count = db.query(models.Asset).count()
    if count > 0:
        return

    departments = ["信息技术部", "运维管理部", "金融业务部", "客户服务部", "人力资源部"]

    server_config_templates = [
        {
            "name_prefix": "Web服务器",
            "os_info": "CentOS 7.9",
            "asset_type": models.AssetType.SERVER,
            "base_ip": "192.168.1.",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([6, 8, 10, 12]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                    "password_history": random.choice([0, 3, 5, 8]),
                    "max_password_age_days": random.choice([30, 60, 90, 180]),
                    "account_lockout_threshold": random.choice([0, 3, 5, 10]),
                },
                "port_security": {
                    "open_ports": random.choice(["22,80,443", "22,80,443,3306", "22,23,80,445,3389", "80,443"]),
                    "blocked_ports": "23,135,445,3389",
                    "firewall_enabled": random.choice(["enabled", "disabled"]),
                },
                "patch_status": {
                    "critical_patches": random.choice([0, 1, 2, 5]),
                    "high_patches": random.choice([0, 2, 4, 8]),
                    "medium_patches": random.choice([0, 3, 6, 12]),
                    "last_patch_date": "2024-12-15",
                    "os_update_enabled": random.choice(["enabled", "disabled"]),
                },
                "access_control": {
                    "anonymous_access": random.choice(["enabled", "disabled"]),
                    "default_password_changed": random.choice(["yes", "no"]),
                    "root_remote_login": random.choice(["enabled", "disabled"]),
                    "mfa_enabled": random.choice(["enabled", "disabled"]),
                },
                "encryption": {
                    "data_at_rest_encryption": random.choice(["enabled", "disabled"]),
                    "data_in_transit_encryption": random.choice(["enabled", "disabled"]),
                    "ssl_tls_version": random.choice(["TLSv1.0", "TLSv1.1", "TLSv1.2", "TLSv1.3"]),
                },
                "audit_logging": {
                    "audit_log_enabled": random.choice(["enabled", "disabled"]),
                    "log_retention_days": random.choice([30, 90, 180, 365]),
                    "log_integrity_check": random.choice(["enabled", "disabled"]),
                },
                "service_config": {
                    "unnecessary_services": random.choice(["running", "stopped"]),
                    "debug_mode": random.choice(["enabled", "disabled"]),
                    "file_permissions": random.choice(["0644", "0755", "0777"]),
                },
            },
        },
        {
            "name_prefix": "应用服务器",
            "os_info": "Ubuntu 22.04 LTS",
            "asset_type": models.AssetType.SERVER,
            "base_ip": "192.168.2.",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([8, 10, 12, 14]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                    "password_history": random.choice([3, 5, 8, 10]),
                    "max_password_age_days": random.choice([60, 90, 120]),
                    "account_lockout_threshold": random.choice([3, 5, 8]),
                },
                "port_security": {
                    "open_ports": random.choice(["22,8080,8443", "22,8080,8443,3306,6379", "8080,8443"]),
                    "firewall_enabled": random.choice(["enabled", "disabled"]),
                },
                "patch_status": {
                    "critical_patches": random.choice([0, 1, 3]),
                    "high_patches": random.choice([0, 3, 6]),
                    "medium_patches": random.choice([2, 5, 10]),
                    "os_update_enabled": random.choice(["enabled", "disabled"]),
                },
                "access_control": {
                    "anonymous_access": random.choice(["enabled", "disabled"]),
                    "default_password_changed": random.choice(["yes", "no"]),
                    "root_remote_login": random.choice(["enabled", "disabled"]),
                    "mfa_enabled": random.choice(["enabled", "disabled"]),
                },
                "encryption": {
                    "data_at_rest_encryption": random.choice(["enabled", "disabled"]),
                    "data_in_transit_encryption": random.choice(["enabled", "disabled"]),
                    "ssl_tls_version": random.choice(["TLSv1.1", "TLSv1.2", "TLSv1.3"]),
                },
                "audit_logging": {
                    "audit_log_enabled": random.choice(["enabled", "disabled"]),
                    "log_retention_days": random.choice([60, 90, 180]),
                    "log_integrity_check": random.choice(["enabled", "disabled"]),
                },
                "service_config": {
                    "unnecessary_services": random.choice(["running", "stopped"]),
                    "debug_mode": random.choice(["enabled", "disabled"]),
                },
            },
        },
        {
            "name_prefix": "数据库服务器",
            "os_info": "Windows Server 2019",
            "asset_type": models.AssetType.DATABASE,
            "base_ip": "192.168.3.",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([8, 12, 16]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                    "password_history": random.choice([5, 8, 12]),
                    "max_password_age_days": random.choice([45, 60, 90]),
                    "account_lockout_threshold": random.choice([3, 5, 10]),
                },
                "port_security": {
                    "open_ports": random.choice(["1433", "1433,3389", "3306,22", "3306"]),
                    "firewall_enabled": random.choice(["enabled", "disabled"]),
                },
                "patch_status": {
                    "critical_patches": random.choice([0, 2, 4]),
                    "high_patches": random.choice([0, 4, 8]),
                    "medium_patches": random.choice([3, 8, 15]),
                    "os_update_enabled": random.choice(["enabled", "disabled"]),
                },
                "access_control": {
                    "anonymous_access": random.choice(["enabled", "disabled"]),
                    "default_password_changed": random.choice(["yes", "no"]),
                    "mfa_enabled": random.choice(["enabled", "disabled"]),
                },
                "encryption": {
                    "data_at_rest_encryption": random.choice(["enabled", "disabled"]),
                    "data_in_transit_encryption": random.choice(["enabled", "disabled"]),
                    "ssl_tls_version": random.choice(["TLSv1.0", "TLSv1.2", "TLSv1.3"]),
                },
                "audit_logging": {
                    "audit_log_enabled": random.choice(["enabled", "disabled"]),
                    "log_retention_days": random.choice([90, 180, 365]),
                    "log_integrity_check": random.choice(["enabled", "disabled"]),
                },
                "service_config": {
                    "debug_mode": random.choice(["enabled", "disabled"]),
                },
            },
        },
    ]

    app_templates = [
        {
            "name": "核心业务系统",
            "asset_type": models.AssetType.APPLICATION,
            "version": "v3.2.1",
            "owner": "王开发",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([6, 8, 12]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                    "max_password_age_days": random.choice([90, 180, 365]),
                },
                "encryption": {
                    "data_at_rest_encryption": random.choice(["enabled", "disabled"]),
                    "data_in_transit_encryption": random.choice(["enabled", "disabled"]),
                    "ssl_tls_version": random.choice(["TLSv1.0", "TLSv1.2", "TLSv1.3"]),
                },
                "audit_logging": {
                    "audit_log_enabled": random.choice(["enabled", "disabled"]),
                    "log_retention_days": random.choice([90, 180]),
                },
                "service_config": {
                    "debug_mode": random.choice(["enabled", "disabled"]),
                },
            },
        },
        {
            "name": "OA办公系统",
            "asset_type": models.AssetType.APPLICATION,
            "version": "v2.8.0",
            "owner": "李产品",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([6, 8, 10]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                    "max_password_age_days": random.choice([180, 365]),
                },
                "encryption": {
                    "data_in_transit_encryption": random.choice(["enabled", "disabled"]),
                    "ssl_tls_version": random.choice(["TLSv1.1", "TLSv1.2"]),
                },
                "audit_logging": {
                    "audit_log_enabled": random.choice(["enabled", "disabled"]),
                    "log_retention_days": random.choice([90, 180]),
                },
            },
        },
        {
            "name": "客户管理系统",
            "asset_type": models.AssetType.APPLICATION,
            "version": "v1.5.3",
            "owner": "张经理",
            "config": {
                "password_policy": {
                    "min_password_length": random.choice([8, 10, 12]),
                    "password_complexity": random.choice(["enabled", "disabled"]),
                },
                "access_control": {
                    "mfa_enabled": random.choice(["enabled", "disabled"]),
                },
                "encryption": {
                    "data_at_rest_encryption": random.choice(["enabled", "disabled"]),
                    "data_in_transit_encryption": "enabled",
                },
            },
        },
    ]

    network_devices = [
        {
            "name": "核心交换机-01",
            "asset_type": models.AssetType.NETWORK,
            "ip": "192.168.254.1",
            "os_info": "Cisco IOS 15.6",
        },
        {
            "name": "核心防火墙",
            "asset_type": models.AssetType.NETWORK,
            "ip": "192.168.254.254",
            "os_info": "Huawei USG6000",
        },
    ]

    asset_counter = 1

    for template in server_config_templates:
        for i in range(random.randint(2, 4)):
            asset = models.Asset(
                name=f"{template['name_prefix']}-{asset_counter:03d}",
                ip_address=f"{template['base_ip']}{100 + asset_counter}",
                asset_type=template["asset_type"],
                os_info=template["os_info"],
                version=template.get("os_info"),
                owner=f"管理员{random.randint(1, 5)}",
                department=random.choice(departments),
                location=f"机房A-{random.randint(1, 10)}号机柜",
                status="active",
                description=f"{template['name_prefix']}资产，编号{asset_counter}",
                config_snapshot=template["config"],
            )
            db.add(asset)
            asset_counter += 1

    for template in app_templates:
        for i in range(random.randint(1, 2)):
            asset = models.Asset(
                name=f"{template['name']}{f'-集群{i}' if i > 1 else ''}",
                ip_address=f"10.0.{random.randint(1, 10)}.{random.randint(1, 254)}",
                asset_type=template["asset_type"],
                os_info="Web Application",
                version=template["version"],
                owner=template["owner"],
                department=random.choice(departments),
                location=f"云平台-可用区{random.choice(['A', 'B'])}",
                status="active",
                description=f"{template['name']}业务应用",
                config_snapshot=template["config"],
            )
            db.add(asset)
            asset_counter += 1

    for dev in network_devices:
        asset = models.Asset(
            name=dev["name"],
            ip_address=dev["ip"],
            asset_type=dev["asset_type"],
            os_info=dev["os_info"],
            version=dev["os_info"].split()[-1],
            owner="网络管理组",
            department="信息技术部",
            location=f"核心机房-{random.randint(1, 5)}号机柜",
            status="active",
            description="核心网络设备",
            config_snapshot={
                "password_policy": {
                    "min_password_length": 12,
                    "password_complexity": "enabled",
                },
                "access_control": {
                    "root_remote_login": "enabled",
                    "mfa_enabled": random.choice(["enabled", "disabled"]),
                },
                "audit_logging": {
                    "audit_log_enabled": "enabled",
                    "log_retention_days": 180,
                },
            },
        )
        db.add(asset)
        asset_counter += 1

    logger.info(f"加载示例资产数据: {asset_counter - 1} 条")
