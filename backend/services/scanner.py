from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
import re
import ipaddress

from sqlalchemy.orm import Session

from backend import models
from backend.utils.logger import get_logger, write_audit_log

logger = get_logger()


class SecurityScanEngine:
    def __init__(self, db: Session, operator: Optional[models.User] = None):
        self.db = db
        self.operator = operator

    def _compare_value(self, actual: Any, expected: str, check_method: Optional[str] = None) -> Tuple[bool, str]:
        if actual is None:
            return False, "实际值为空"

        actual_str = str(actual).strip()
        expected_str = str(expected).strip()

        if check_method:
            method = check_method.lower()
            try:
                if method == "regex" or method == "match":
                    if re.match(expected_str, actual_str, re.IGNORECASE):
                        return True, ""
                    return False, f"正则匹配失败: 预期模式={expected_str}, 实际值={actual_str}"

                if method == "contains":
                    if expected_str.lower() in actual_str.lower():
                        return True, ""
                    return False, f"未包含预期内容: 预期包含={expected_str}, 实际值={actual_str}"

                if method == "not_contains":
                    if expected_str.lower() not in actual_str.lower():
                        return True, ""
                    return False, f"包含禁止内容: 禁止包含={expected_str}, 实际值={actual_str}"

                if method == "gte":
                    try:
                        if float(actual_str) >= float(expected_str):
                            return True, ""
                        return False, f"数值过低: 预期>={expected_str}, 实际={actual_str}"
                    except ValueError:
                        return False, f"数值转换失败: {actual_str}"

                if method == "lte":
                    try:
                        if float(actual_str) <= float(expected_str):
                            return True, ""
                        return False, f"数值过高: 预期<={expected_str}, 实际={actual_str}"
                    except ValueError:
                        return False, f"数值转换失败: {actual_str}"

                if method == "equals":
                    if actual_str == expected_str:
                        return True, ""
                    return False, f"值不相等: 预期={expected_str}, 实际={actual_str}"

                if method == "iequals":
                    if actual_str.lower() == expected_str.lower():
                        return True, ""
                    return False, f"值不相等(忽略大小写): 预期={expected_str}, 实际={actual_str}"

                if method == "in_list":
                    expected_list = [x.strip().lower() for x in expected_str.split(",")]
                    if actual_str.lower() in expected_list:
                        return True, ""
                    return False, f"不在允许列表: 允许值={expected_str}, 实际={actual_str}"

                if method == "port_scan":
                    try:
                        blocked_ports = [int(x.strip()) for x in expected_str.split(",") if x.strip()]
                        open_ports = [int(x.strip()) for x in actual_str.split(",") if x.strip()]
                        bad_ports = [p for p in open_ports if p in blocked_ports]
                        if not bad_ports:
                            return True, ""
                        return False, f"存在禁止开放端口: {bad_ports}"
                    except ValueError:
                        return False, f"端口解析失败"

                if method == "ip_range":
                    try:
                        ip_obj = ipaddress.ip_address(actual_str)
                        if "/" in expected_str:
                            network = ipaddress.ip_network(expected_str, strict=False)
                            if ip_obj in network:
                                return True, ""
                            return False, f"IP不在允许网段: 预期={expected_str}, 实际={actual_str}"
                        elif "-" in expected_str:
                            start, end = expected_str.split("-", 1)
                            start_ip = ipaddress.ip_address(start.strip())
                            end_ip = ipaddress.ip_address(end.strip())
                            if start_ip <= ip_obj <= end_ip:
                                return True, ""
                            return False, f"IP不在允许范围: 预期={expected_str}, 实际={actual_str}"
                    except (ValueError, ipaddress.AddressValueError):
                        return False, f"IP格式错误: {actual_str}"

            except Exception as e:
                return False, f"校验方法执行异常: {method} - {str(e)}"

        if actual_str == expected_str:
            return True, ""
        if actual_str.lower() == expected_str.lower():
            return True, ""
        return False, f"值不匹配: 预期={expected_str}, 实际={actual_str}"

    def _get_actual_value(self, asset: models.Asset, benchmark: models.SecurityBenchmark) -> Any:
        if asset.config_snapshot and isinstance(asset.config_snapshot, dict):
            snapshot = asset.config_snapshot
            check_item = benchmark.check_item

            if check_item in snapshot:
                return snapshot[check_item]

            for key, value in snapshot.items():
                if key.lower() == check_item.lower():
                    return value

            category_key = benchmark.category.value
            if category_key in snapshot and isinstance(snapshot[category_key], dict):
                category_data = snapshot[category_key]
                if check_item in category_data:
                    return category_data[check_item]
                for key, value in category_data.items():
                    if key.lower() == check_item.lower():
                        return value

        return self._get_default_value(asset, benchmark)

    def _get_default_value(self, asset: models.Asset, benchmark: models.SecurityBenchmark) -> Any:
        category = benchmark.category
        check = benchmark.check_item.lower()

        defaults = {
            "password_policy": {
                "min_password_length": 8,
                "password_complexity": "disabled",
                "password_history": 0,
                "max_password_age_days": 90,
                "account_lockout_threshold": 0,
                "account_lockout_duration_min": 30,
            },
            "port_security": {
                "open_ports": "22,80,443",
                "blocked_ports": "",
                "firewall_enabled": "enabled",
            },
            "patch_status": {
                "critical_patches": "0",
                "high_patches": "0",
                "medium_patches": "0",
                "last_patch_date": "2024-01-01",
                "os_update_enabled": "disabled",
            },
            "access_control": {
                "anonymous_access": "disabled",
                "default_password_changed": "yes",
                "root_remote_login": "disabled",
                "mfa_enabled": "disabled",
            },
            "encryption": {
                "data_at_rest_encryption": "disabled",
                "data_in_transit_encryption": "disabled",
                "ssl_tls_version": "TLSv1.0",
            },
            "audit_logging": {
                "audit_log_enabled": "disabled",
                "log_retention_days": 7,
                "log_integrity_check": "disabled",
            },
            "service_config": {
                "unnecessary_services": "running",
                "debug_mode": "enabled",
                "file_permissions": "0755",
            },
        }

        category_defaults = defaults.get(category.value, {})
        for key, value in category_defaults.items():
            if key in check or check in key:
                return value

        return "N/A"

    def _is_benchmark_applicable(self, asset: models.Asset, benchmark: models.SecurityBenchmark) -> bool:
        if not benchmark.is_active:
            return False
        if benchmark.asset_type and benchmark.asset_type != asset.asset_type:
            return False
        return True

    def scan_single_asset(
        self,
        asset: models.Asset,
        benchmarks: List[models.SecurityBenchmark],
        scan_task: models.ScanTask,
    ) -> List[models.ScanResult]:
        results = []
        applicable_benchmarks = [b for b in benchmarks if self._is_benchmark_applicable(asset, b)]

        for benchmark in applicable_benchmarks:
            actual_value = self._get_actual_value(asset, benchmark)
            is_compliant, deviation_detail = self._compare_value(
                actual_value,
                benchmark.expected_value,
                benchmark.check_method,
            )

            result = models.ScanResult(
                scan_task_id=scan_task.id,
                asset_id=asset.id,
                benchmark_id=benchmark.id,
                is_compliant=is_compliant,
                actual_value=str(actual_value) if actual_value is not None else None,
                expected_value=benchmark.expected_value,
                deviation_detail=None if is_compliant else deviation_detail,
                severity=benchmark.severity,
                operator_id=self.operator.id if self.operator else None,
            )
            results.append(result)

        logger.info(f"资产 {asset.name} 扫描完成: {len(applicable_benchmarks)} 项检查, "
                     f"合规 {sum(1 for r in results if r.is_compliant)} 项, "
                     f"不合规 {sum(1 for r in results if not r.is_compliant)} 项")

        return results

    def execute_scan(
        self,
        asset_ids: Optional[List[int]] = None,
        benchmark_ids: Optional[List[int]] = None,
        task_name: Optional[str] = None,
    ) -> models.ScanTask:
        assets_query = self.db.query(models.Asset).filter(models.Asset.status == "active")
        if asset_ids:
            assets_query = assets_query.filter(models.Asset.id.in_(asset_ids))
        assets = assets_query.all()

        benchmarks_query = self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.is_active == True)
        if benchmark_ids:
            benchmarks_query = benchmarks_query.filter(models.SecurityBenchmark.id.in_(benchmark_ids))
        benchmarks = benchmarks_query.all()

        task_name = task_name or f"自动扫描任务_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        scan_task = models.ScanTask(
            task_name=task_name,
            trigger_type="manual" if self.operator else "scheduled",
            status="running",
            total_assets=len(assets),
            scanned_assets=0,
            total_violations=0,
            operator_id=self.operator.id if self.operator else None,
        )
        self.db.add(scan_task)
        self.db.flush()

        all_results = []
        total_violations = 0

        for idx, asset in enumerate(assets, 1):
            asset_results = self.scan_single_asset(asset, benchmarks, scan_task)
            all_results.extend(asset_results)
            violations = sum(1 for r in asset_results if not r.is_compliant)
            total_violations += violations
            scan_task.scanned_assets = idx
            self.db.flush()

        for result in all_results:
            self.db.add(result)

        scan_task.total_violations = total_violations
        scan_task.status = "completed"
        scan_task.end_time = datetime.now()

        write_audit_log(
            self.db,
            log_type=models.LogType.SCAN,
            action=f"执行安全扫描: {task_name}",
            user=self.operator,
            log_level=models.LogLevel.CRITICAL if total_violations > 0 else models.LogLevel.INFO,
            target_type="scan_task",
            target_id=scan_task.id,
            details={
                "total_assets": len(assets),
                "total_checks": len(all_results),
                "violations": total_violations,
                "compliance_rate": round(
                    (len(all_results) - total_violations) / len(all_results) * 100, 2
                ) if all_results else 100.0,
            },
        )

        self.db.flush()
        logger.info(f"扫描任务完成: {task_name}, 资产数={len(assets)}, "
                     f"检查项={len(all_results)}, 违规={total_violations}")

        return scan_task

    def get_last_scan_results(self, asset_id: Optional[int] = None) -> List[models.ScanResult]:
        last_task = (
            self.db.query(models.ScanTask)
            .filter(models.ScanTask.status == "completed")
            .order_by(models.ScanTask.created_at.desc())
            .first()
        )
        if not last_task:
            return []

        query = self.db.query(models.ScanResult).filter(models.ScanResult.scan_task_id == last_task.id)
        if asset_id:
            query = query.filter(models.ScanResult.asset_id == asset_id)
        return query.all()

    def recheck_violation(self, scan_result_id: int) -> Tuple[bool, str]:
        scan_result = self.db.query(models.ScanResult).filter(
            models.ScanResult.id == scan_result_id
        ).first()
        if not scan_result:
            return False, "扫描结果不存在"

        asset = scan_result.asset
        benchmark = self.db.query(models.SecurityBenchmark).filter(
            models.SecurityBenchmark.id == scan_result.benchmark_id
        ).first()
        if not asset or not benchmark:
            return False, "关联资产或基准不存在"

        actual_value = self._get_actual_value(asset, benchmark)
        is_compliant, deviation_detail = self._compare_value(
            actual_value,
            benchmark.expected_value,
            benchmark.check_method,
        )

        scan_result.is_compliant = is_compliant
        scan_result.actual_value = str(actual_value) if actual_value is not None else None
        scan_result.deviation_detail = None if is_compliant else deviation_detail
        scan_result.scan_time = datetime.now()
        scan_result.operator_id = self.operator.id if self.operator else scan_result.operator_id

        self.db.flush()

        write_audit_log(
            self.db,
            log_type=models.LogType.SCAN,
            action=f"复检扫描结果 #{scan_result_id}",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            target_type="scan_result",
            target_id=scan_result_id,
            details={
                "is_compliant": is_compliant,
                "deviation": deviation_detail,
            },
        )

        return is_compliant, deviation_detail
