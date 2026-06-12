from typing import List, Tuple, Set, Dict, Any
import csv
import io
import os
from datetime import datetime

from sqlalchemy.orm import Session

from backend.config import settings
from backend import models, schemas
from backend.utils.logger import get_logger, write_audit_log

logger = get_logger()


class BenchmarkService:
    REQUIRED_COLUMNS = {
        "benchmark_id",
        "name",
        "category",
        "severity",
        "check_item",
        "expected_value",
    }

    OPTIONAL_COLUMNS = {
        "asset_type",
        "check_method",
        "remediation",
        "reference",
        "is_active",
        "version",
    }

    VALID_CATEGORIES = {c.value for c in models.BenchmarkCategory}
    VALID_SEVERITIES = {s.value for s in models.Severity}
    VALID_ASSET_TYPES = {a.value for a in models.AssetType}
    VALID_CHECK_METHODS = {
        "equals", "iequals", "contains", "not_contains",
        "regex", "match", "gte", "lte", "in_list",
        "port_scan", "ip_range",
    }

    def __init__(self, db: Session, operator: models.User = None):
        self.db = db
        self.operator = operator

    def _validate_row(self, row: Dict[str, str], row_num: int) -> Tuple[bool, List[str], Dict[str, Any]]:
        errors = []
        cleaned = {}

        for col in self.REQUIRED_COLUMNS:
            val = row.get(col, "").strip()
            if not val:
                errors.append(f"第{row_num}行: 缺少必填列 '{col}'")
            cleaned[col] = val

        category = cleaned.get("category", "").lower()
        if category and category not in self.VALID_CATEGORIES:
            errors.append(f"第{row_num}行: category '{category}' 无效, 有效值: {sorted(self.VALID_CATEGORIES)}")
        cleaned["category"] = category

        severity = cleaned.get("severity", "").lower()
        if severity and severity not in self.VALID_SEVERITIES:
            errors.append(f"第{row_num}行: severity '{severity}' 无效, 有效值: {sorted(self.VALID_SEVERITIES)}")
        cleaned["severity"] = severity

        for col in self.OPTIONAL_COLUMNS:
            val = row.get(col, "").strip()
            if val:
                if col == "asset_type":
                    val_lower = val.lower()
                    if val_lower not in self.VALID_ASSET_TYPES:
                        errors.append(f"第{row_num}行: asset_type '{val}' 无效")
                    else:
                        cleaned[col] = val_lower
                elif col == "check_method":
                    val_lower = val.lower()
                    if val_lower not in self.VALID_CHECK_METHODS:
                        errors.append(f"第{row_num}行: check_method '{val}' 无效")
                    else:
                        cleaned[col] = val_lower
                elif col == "is_active":
                    cleaned[col] = val.lower() in ("true", "1", "yes", "是", "启用")
                else:
                    cleaned[col] = val

        return len(errors) == 0, errors, cleaned

    def parse_csv(self, file_content: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        results = []
        errors = []

        try:
            reader = csv.DictReader(io.StringIO(file_content))

            if not reader.fieldnames:
                return [], ["CSV文件为空或格式错误"]

            headers = {h.strip().lower().replace(" ", "_"): h for h in reader.fieldnames}
            normalized_rows = []
            for raw_row in reader:
                normalized = {}
                for old_key, value in raw_row.items():
                    new_key = old_key.strip().lower().replace(" ", "_")
                    normalized[new_key] = value.strip() if value else ""
                normalized_rows.append(normalized)

            missing_required = self.REQUIRED_COLUMNS - set(headers.keys())
            if missing_required:
                errors.append(f"缺少必填列: {sorted(missing_required)}")
                return [], errors

            for idx, row in enumerate(normalized_rows, start=2):
                is_valid, row_errors, cleaned = self._validate_row(row, idx)
                if is_valid:
                    results.append(cleaned)
                else:
                    errors.extend(row_errors)

        except csv.Error as e:
            errors.append(f"CSV解析错误: {str(e)}")
        except Exception as e:
            errors.append(f"文件处理异常: {str(e)}")

        return results, errors

    def import_benchmarks(self, data: List[Dict[str, Any]]) -> Tuple[int, int, Set[str]]:
        created = 0
        updated = 0
        affected_asset_ids: Set[int] = set()

        for item in data:
            benchmark_id = item["benchmark_id"]
            existing = (
                self.db.query(models.SecurityBenchmark)
                .filter(models.SecurityBenchmark.benchmark_id == benchmark_id)
                .first()
            )

            if existing:
                existing.name = item["name"]
                existing.category = models.BenchmarkCategory(item["category"])
                existing.severity = models.Severity(item["severity"])
                existing.check_item = item["check_item"]
                existing.expected_value = item["expected_value"]

                if "asset_type" in item and item["asset_type"]:
                    existing.asset_type = models.AssetType(item["asset_type"])
                if "check_method" in item:
                    existing.check_method = item.get("check_method")
                if "remediation" in item:
                    existing.remediation = item.get("remediation")
                if "reference" in item:
                    existing.reference = item.get("reference")
                if "is_active" in item:
                    existing.is_active = item["is_active"]
                if "version" in item:
                    existing.version = item["version"]

                existing.updated_at = datetime.now()
                updated += 1
            else:
                benchmark = models.SecurityBenchmark(
                    benchmark_id=item["benchmark_id"],
                    name=item["name"],
                    category=models.BenchmarkCategory(item["category"]),
                    severity=models.Severity(item["severity"]),
                    check_item=item["check_item"],
                    expected_value=item["expected_value"],
                    asset_type=models.AssetType(item["asset_type"]) if item.get("asset_type") else None,
                    check_method=item.get("check_method"),
                    remediation=item.get("remediation"),
                    reference=item.get("reference"),
                    is_active=item.get("is_active", True),
                    version=item.get("version", "1.0"),
                )
                self.db.add(benchmark)
                created += 1

            asset_type_filter = item.get("asset_type")
            if asset_type_filter:
                assets = (
                    self.db.query(models.Asset)
                    .filter(
                        models.Asset.asset_type == models.AssetType(asset_type_filter),
                        models.Asset.status == "active",
                    )
                    .all()
                )
            else:
                assets = self.db.query(models.Asset).filter(models.Asset.status == "active").all()

            for asset in assets:
                affected_asset_ids.add(asset.id)

        self.db.flush()

        write_audit_log(
            self.db,
            log_type=models.LogType.BENCHMARK,
            action=f"导入安全基准: 新增{created}条, 更新{updated}条",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            details={
                "created_count": created,
                "updated_count": updated,
                "affected_assets": len(affected_asset_ids),
            },
        )

        logger.info(f"基准导入完成: 新增={created}, 更新={updated}, 影响资产={len(affected_asset_ids)}")
        return created, updated, affected_asset_ids

    def upload_and_import(
        self,
        filename: str,
        content: bytes,
    ) -> schemas.BenchmarkUploadResult:
        result = schemas.BenchmarkUploadResult()

        save_dir = settings.UPLOAD_DIR
        os.makedirs(save_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        saved_filename = f"benchmark_{timestamp}_{filename}"
        saved_path = os.path.join(save_dir, saved_filename)
        with open(saved_path, "wb") as f:
            f.write(content)

        try:
            content_str = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                content_str = content.decode("gbk")
            except UnicodeDecodeError:
                result.failed = 1
                result.errors.append("无法识别文件编码，请使用UTF-8或GBK编码")
                return result

        parsed_data, parse_errors = self.parse_csv(content_str)
        if parse_errors:
            result.errors.extend(parse_errors)
            result.failed = len(parse_errors)

        if not parsed_data:
            return result

        created, updated, affected_assets = self.import_benchmarks(parsed_data)
        result.success = created
        result.updated = updated
        result.failed += len(parse_errors)
        result.affected_assets = len(affected_assets)

        return result

    def mark_assets_affected(self, asset_ids: Set[int]) -> None:
        assets = (
            self.db.query(models.Asset)
            .filter(models.Asset.id.in_(list(asset_ids)))
            .all()
        )
        for asset in assets:
            if asset.config_snapshot:
                if "_benchmark_updated" not in asset.config_snapshot:
                    asset.config_snapshot["_benchmark_updated"] = True
                    asset.config_snapshot["_benchmark_updated_at"] = datetime.now().isoformat()
            asset.updated_at = datetime.now()
        self.db.flush()

    def export_benchmarks(self, category: Optional[models.BenchmarkCategory] = None) -> str:
        query = self.db.query(models.SecurityBenchmark)
        if category:
            query = query.filter(models.SecurityBenchmark.category == category)
        benchmarks = query.order_by(models.SecurityBenchmark.category, models.SecurityBenchmark.severity).all()

        output = io.StringIO()
        fieldnames = [
            "benchmark_id", "name", "category", "severity", "asset_type",
            "check_item", "expected_value", "check_method",
            "remediation", "reference", "is_active", "version",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()

        for b in benchmarks:
            writer.writerow({
                "benchmark_id": b.benchmark_id,
                "name": b.name,
                "category": b.category.value,
                "severity": b.severity.value,
                "asset_type": b.asset_type.value if b.asset_type else "",
                "check_item": b.check_item,
                "expected_value": b.expected_value,
                "check_method": b.check_method or "",
                "remediation": b.remediation or "",
                "reference": b.reference or "",
                "is_active": "1" if b.is_active else "0",
                "version": b.version or "",
            })

        return output.getvalue()

    def get_benchmark_statistics(self) -> Dict[str, Any]:
        total = self.db.query(models.SecurityBenchmark).count()
        active = self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.is_active == True).count()

        by_category = {}
        for bm in self.db.query(models.SecurityBenchmark).all():
            cat = bm.category.value
            if cat not in by_category:
                by_category[cat] = {"total": 0, "active": 0, "high": 0, "medium": 0, "low": 0}
            by_category[cat]["total"] += 1
            if bm.is_active:
                by_category[cat]["active"] += 1
            sev = bm.severity.value
            if sev in by_category[cat]:
                by_category[cat][sev] += 1

        by_severity = {
            "high": self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.severity == models.Severity.HIGH).count(),
            "medium": self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.severity == models.Severity.MEDIUM).count(),
            "low": self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.severity == models.Severity.LOW).count(),
        }

        return {
            "total": total,
            "active": active,
            "inactive": total - active,
            "by_category": by_category,
            "by_severity": by_severity,
        }
