from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timedelta
import os
import io
import base64

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib import rcParams

from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.utils import get_column_letter

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image as RLImage, PageBreak,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from backend.config import settings
from backend import models
from backend.utils.logger import get_logger, write_audit_log

logger = get_logger()

plt.rcParams["axes.unicode_minus"] = False

_chinese_font_paths = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyh.ttf",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_chinese_font_registered = False
for font_path in _chinese_font_paths:
    if os.path.exists(font_path):
        try:
            fm.fontManager.addfont(font_path)
            prop = fm.FontProperties(fname=font_path)
            rcParams["font.family"] = prop.get_name()
            try:
                pdfmetrics.registerFont(TTFont("ChineseFont", font_path))
                _chinese_font_registered = True
            except Exception:
                pass
            break
        except Exception:
            continue


class ReportService:
    def __init__(self, db: Session, operator: Optional[models.User] = None):
        self.db = db
        self.operator = operator

    def _collect_statistics(self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None) -> Dict[str, Any]:
        now = end_date or datetime.now()
        if not start_date:
            start_date = now - timedelta(days=30)

        total_assets = self.db.query(models.Asset).filter(models.Asset.status == "active").count()
        total_benchmarks = self.db.query(models.SecurityBenchmark).filter(models.SecurityBenchmark.is_active == True).count()

        latest_scan = (
            self.db.query(models.ScanTask)
            .filter(
                models.ScanTask.status == "completed",
                models.ScanTask.created_at <= now,
            )
            .order_by(models.ScanTask.created_at.desc())
            .first()
        )

        total_checks = 0
        compliant_count = 0
        violation_count = 0
        high_count = 0
        medium_count = 0
        low_count = 0
        category_breakdown: Dict[str, Dict[str, int]] = {}
        department_breakdown: Dict[str, Dict[str, int]] = {}

        if latest_scan:
            scan_results = (
                self.db.query(models.ScanResult)
                .filter(models.ScanResult.scan_task_id == latest_scan.id)
                .all()
            )
            total_checks = len(scan_results)
            compliant_count = sum(1 for r in scan_results if r.is_compliant)
            violation_count = sum(1 for r in scan_results if not r.is_compliant)

            for r in scan_results:
                if not r.is_compliant:
                    if r.severity == models.Severity.HIGH:
                        high_count += 1
                    elif r.severity == models.Severity.MEDIUM:
                        medium_count += 1
                    else:
                        low_count += 1

                    benchmark = self.db.query(models.SecurityBenchmark).filter(
                        models.SecurityBenchmark.id == r.benchmark_id
                    ).first()
                    if benchmark:
                        cat = benchmark.category.value
                        if cat not in category_breakdown:
                            category_breakdown[cat] = {"total": 0, "violation": 0}
                        category_breakdown[cat]["violation"] += 1

                    asset = r.asset
                    if asset and asset.department:
                        dept = asset.department
                        if dept not in department_breakdown:
                            department_breakdown[dept] = {"total": 0, "violation": 0}
                        department_breakdown[dept]["violation"] += 1

            for cat_data in category_breakdown.values():
                cat_data["total"] = total_checks // max(1, len(category_breakdown))
            for dept_data in department_breakdown.values():
                dept_data["total"] = total_assets // max(1, len(department_breakdown)) if total_assets else 0

        compliance_rate = round((compliant_count / total_checks * 100), 2) if total_checks else 100.0

        pending_tickets = self.db.query(models.Ticket).filter(
            models.Ticket.status == models.TicketStatus.PENDING
        ).count()
        in_progress_tickets = self.db.query(models.Ticket).filter(
            models.Ticket.status == models.TicketStatus.IN_PROGRESS
        ).count()
        completed_tickets = self.db.query(models.Ticket).filter(
            models.Ticket.status == models.TicketStatus.COMPLETED,
            models.Ticket.resolved_at >= start_date,
            models.Ticket.resolved_at <= now,
        ).count()
        overdue_tickets = self.db.query(models.Ticket).filter(
            models.Ticket.deadline < now,
            models.Ticket.status != models.TicketStatus.COMPLETED,
        ).count()

        completed_list = (
            self.db.query(models.Ticket)
            .filter(
                models.Ticket.status == models.TicketStatus.COMPLETED,
                models.Ticket.resolved_at.isnot(None),
                models.Ticket.resolved_at >= start_date,
                models.Ticket.resolved_at <= now,
            )
            .all()
        )

        fix_times = []
        for t in completed_list:
            if t.created_at and t.resolved_at:
                hours = (t.resolved_at - t.created_at).total_seconds() / 3600
                fix_times.append(hours)

        avg_fix_hours = round(sum(fix_times) / len(fix_times), 2) if fix_times else 0.0
        median_fix_hours = 0.0
        if fix_times:
            fix_times_sorted = sorted(fix_times)
            mid = len(fix_times_sorted) // 2
            median_fix_hours = round(
                fix_times_sorted[mid] if len(fix_times_sorted) % 2
                else (fix_times_sorted[mid - 1] + fix_times_sorted[mid]) / 2,
                2
            )

        trend_data = self._build_trend_data(start_date, now)

        return {
            "total_assets": total_assets,
            "total_benchmarks": total_benchmarks,
            "total_checks": total_checks,
            "compliant_count": compliant_count,
            "violation_count": violation_count,
            "compliance_rate": compliance_rate,
            "high_count": high_count,
            "medium_count": medium_count,
            "low_count": low_count,
            "pending_tickets": pending_tickets,
            "in_progress_tickets": in_progress_tickets,
            "completed_tickets": completed_tickets,
            "overdue_tickets": overdue_tickets,
            "avg_fix_hours": avg_fix_hours,
            "median_fix_hours": median_fix_hours,
            "trend_data": trend_data,
            "category_breakdown": category_breakdown,
            "department_breakdown": department_breakdown,
        }

    def _build_trend_data(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        daily_rates: List[Dict[str, Any]] = []
        daily_tickets: List[Dict[str, Any]] = []

        current = start_date
        while current <= end_date:
            day_end = current + timedelta(days=1)
            date_str = current.strftime("%Y-%m-%d")

            scan_task = (
                self.db.query(models.ScanTask)
                .filter(
                    models.ScanTask.status == "completed",
                    models.ScanTask.created_at >= current,
                    models.ScanTask.created_at < day_end,
                )
                .order_by(models.ScanTask.created_at.desc())
                .first()
            )

            rate = None
            total = 0
            violations = 0
            if scan_task:
                results = self.db.query(models.ScanResult).filter(
                    models.ScanResult.scan_task_id == scan_task.id
                ).all()
                total = len(results)
                violations = sum(1 for r in results if not r.is_compliant)
                if total > 0:
                    rate = round((total - violations) / total * 100, 2)

            daily_rates.append({
                "date": date_str,
                "compliance_rate": rate if rate is not None else (daily_rates[-1]["compliance_rate"] if daily_rates else 100.0),
                "total_checks": total,
                "violations": violations,
            })

            new_count = self.db.query(models.Ticket).filter(
                models.Ticket.created_at >= current,
                models.Ticket.created_at < day_end,
            ).count()
            completed_count = self.db.query(models.Ticket).filter(
                models.Ticket.resolved_at >= current,
                models.Ticket.resolved_at < day_end,
                models.Ticket.status == models.TicketStatus.COMPLETED,
            ).count()

            daily_tickets.append({
                "date": date_str,
                "new": new_count,
                "completed": completed_count,
            })

            current = day_end

        return {
            "compliance_trend": daily_rates,
            "ticket_trend": daily_tickets,
        }

    def generate_compliance_report(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        generate_pdf: bool = True,
        generate_excel: bool = True,
    ) -> models.ComplianceReport:
        now = datetime.now()
        stats = self._collect_statistics(start_date, end_date)

        period = ""
        if start_date and end_date:
            period = f"{start_date.strftime('%Y-%m-%d')} 至 {end_date.strftime('%Y-%m-%d')}"
        else:
            period = f"截至 {now.strftime('%Y-%m-%d')}"

        report = models.ComplianceReport(
            report_name=f"安全合规态势报告_{now.strftime('%Y%m%d')}",
            report_period=period,
            report_date=now,
            **{k: v for k, v in stats.items() if k in [
                "total_assets", "total_benchmarks", "total_checks",
                "compliant_count", "violation_count", "compliance_rate",
                "high_count", "medium_count", "low_count",
                "pending_tickets", "in_progress_tickets", "completed_tickets", "overdue_tickets",
                "avg_fix_hours", "median_fix_hours",
                "trend_data", "category_breakdown", "department_breakdown",
            ]},
            generated_by=(self.operator.full_name or self.operator.username) if self.operator else "SYSTEM",
        )
        self.db.add(report)
        self.db.flush()

        timestamp = now.strftime("%Y%m%d_%H%M%S")
        os.makedirs(settings.REPORT_DIR, exist_ok=True)

        if generate_pdf:
            pdf_path = os.path.join(settings.REPORT_DIR, f"compliance_report_{timestamp}.pdf")
            try:
                self._generate_pdf(report, pdf_path, stats)
                report.pdf_path = pdf_path
            except Exception as e:
                logger.error(f"生成PDF失败: {e}")

        if generate_excel:
            excel_path = os.path.join(settings.REPORT_DIR, f"compliance_report_{timestamp}.xlsx")
            try:
                self._generate_excel(report, excel_path, stats)
                report.excel_path = excel_path
            except Exception as e:
                logger.error(f"生成Excel失败: {e}")

        self.db.flush()

        write_audit_log(
            self.db,
            log_type=models.LogType.REPORT,
            action=f"生成合规报告: {report.report_name}",
            user=self.operator,
            log_level=models.LogLevel.INFO,
            target_type="compliance_report",
            target_id=report.id,
            details={
                "compliance_rate": stats["compliance_rate"],
                "violations": stats["violation_count"],
                "pdf_generated": bool(report.pdf_path),
                "excel_generated": bool(report.excel_path),
            },
        )

        logger.info(f"合规报告已生成: {report.report_name}")
        return report

    def _generate_charts(self, stats: Dict[str, Any], report_dir: str, timestamp: str) -> Dict[str, str]:
        chart_paths = {}

        compliance_trend = stats.get("trend_data", {}).get("compliance_trend", [])
        if compliance_trend:
            dates = [d["date"] for d in compliance_trend]
            rates = [d["compliance_rate"] for d in compliance_trend]

            fig, ax = plt.subplots(figsize=(10, 5))
            ax.plot(dates, rates, marker="o", linewidth=2, color="#2563eb")
            ax.fill_between(dates, rates, alpha=0.2, color="#93c5fd")
            ax.set_title("合规率趋势", fontsize=14, fontweight="bold")
            ax.set_xlabel("日期")
            ax.set_ylabel("合规率 (%)")
            ax.set_ylim(0, 105)
            ax.grid(True, alpha=0.3)
            if len(dates) > 10:
                ax.set_xticks(range(0, len(dates), len(dates) // 10))
            plt.xticks(rotation=45)
            plt.tight_layout()
            path = os.path.join(report_dir, f"trend_{timestamp}.png")
            fig.savefig(path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            chart_paths["trend"] = path

        severity_data = {
            "高危": stats["high_count"],
            "中危": stats["medium_count"],
            "低危": stats["low_count"],
        }
        if sum(severity_data.values()) > 0:
            fig, ax = plt.subplots(figsize=(7, 7))
            colors_list = ["#dc2626", "#f59e0b", "#22c55e"]
            explode = [0.05, 0.05, 0.05]
            ax.pie(
                severity_data.values(),
                labels=severity_data.keys(),
                autopct="%1.1f%%",
                colors=colors_list,
                explode=explode,
                startangle=90,
            )
            ax.set_title("风险等级分布", fontsize=14, fontweight="bold")
            plt.tight_layout()
            path = os.path.join(report_dir, f"severity_{timestamp}.png")
            fig.savefig(path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            chart_paths["severity"] = path

        category_data = stats.get("category_breakdown", {})
        if category_data:
            cats = list(category_data.keys())
            violations = [v.get("violation", 0) for v in category_data.values()]

            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(cats, violations, color="#6366f1", edgecolor="#4338ca")
            ax.set_title("各分类违规项分布", fontsize=14, fontweight="bold")
            ax.set_xlabel("安全分类")
            ax.set_ylabel("违规数量")
            for bar in bars:
                height = bar.get_height()
                if height > 0:
                    ax.text(bar.get_x() + bar.get_width() / 2., height + 0.1,
                            f"{int(height)}", ha="center", va="bottom")
            plt.xticks(rotation=30, ha="right")
            plt.tight_layout()
            path = os.path.join(report_dir, f"category_{timestamp}.png")
            fig.savefig(path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            chart_paths["category"] = path

        return chart_paths

    def _generate_pdf(self, report: models.ComplianceReport, pdf_path: str, stats: Dict[str, Any]) -> None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        chart_paths = self._generate_charts(stats, settings.REPORT_DIR, timestamp)

        doc = SimpleDocTemplate(
            pdf_path,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
        )

        styles = getSampleStyleSheet()
        font_name = "ChineseFont" if _chinese_font_registered else "Helvetica"

        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Title"],
            fontName=font_name,
            fontSize=20,
            leading=28,
            alignment=1,
            spaceAfter=20,
        )
        heading1_style = ParagraphStyle(
            "CustomH1",
            parent=styles["Heading1"],
            fontName=font_name,
            fontSize=16,
            leading=22,
            spaceBefore=16,
            spaceAfter=10,
            textColor=colors.HexColor("#1e40af"),
        )
        heading2_style = ParagraphStyle(
            "CustomH2",
            parent=styles["Heading2"],
            fontName=font_name,
            fontSize=13,
            leading=18,
            spaceBefore=12,
            spaceAfter=8,
        )
        normal_style = ParagraphStyle(
            "CustomNormal",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=10,
            leading=15,
        )
        table_header_style = ParagraphStyle(
            "TableHeader",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=10,
            leading=14,
            textColor=colors.white,
            alignment=1,
        )

        story = []

        story.append(Paragraph("安全合规态势报告", title_style))
        story.append(Paragraph(f"报告期间: {report.report_period}", normal_style))
        story.append(Paragraph(f"生成时间: {report.report_date.strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        story.append(Paragraph(f"生成人: {report.generated_by}", normal_style))
        story.append(Spacer(1, 0.5 * cm))

        story.append(Paragraph("一、总体概览", heading1_style))

        overview_data = [
            ["指标", "数值", "指标", "数值"],
            ["资产总数", str(stats["total_assets"]), "基准总数", str(stats["total_benchmarks"])],
            ["检查项总数", str(stats["total_checks"]), "合规项", str(stats["compliant_count"])],
            ["违规项", str(stats["violation_count"]), "整体合规率", f"{stats['compliance_rate']}%"],
            ["待处理工单", str(stats["pending_tickets"]), "处理中工单", str(stats["in_progress_tickets"])],
            ["已完成工单", str(stats["completed_tickets"]), "超时工单", str(stats["overdue_tickets"])],
            ["平均修复时长", f"{stats['avg_fix_hours']} 小时", "修复时长中位数", f"{stats['median_fix_hours']} 小时"],
        ]

        overview_table = Table(overview_data, colWidths=[3.8 * cm, 3.8 * cm, 3.8 * cm, 3.8 * cm])
        overview_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e40af")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.gray),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(overview_table)

        story.append(Paragraph("二、风险分布", heading1_style))

        risk_data = [
            ["风险等级", "数量", "占比"],
            ["🔴 高危 (High)", str(stats["high_count"]),
             f"{round(stats['high_count'] / max(1, stats['violation_count']) * 100, 1)}%"],
            ["🟡 中危 (Medium)", str(stats["medium_count"]),
             f"{round(stats['medium_count'] / max(1, stats['violation_count']) * 100, 1)}%"],
            ["🟢 低危 (Low)", str(stats["low_count"]),
             f"{round(stats['low_count'] / max(1, stats['violation_count']) * 100, 1)}%"],
        ]

        risk_table = Table(risk_data, colWidths=[5 * cm, 4 * cm, 4 * cm])
        risk_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dc2626")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.gray),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(risk_table)
        story.append(Spacer(1, 0.3 * cm))

        if "severity" in chart_paths and os.path.exists(chart_paths["severity"]):
            img_width = 10 * cm
            story.append(RLImage(chart_paths["severity"], width=img_width, height=img_width))
            story.append(Spacer(1, 0.3 * cm))

        story.append(Paragraph("三、合规趋势分析", heading1_style))

        if "trend" in chart_paths and os.path.exists(chart_paths["trend"]):
            story.append(RLImage(chart_paths["trend"], width=16 * cm, height=8 * cm))
            story.append(Spacer(1, 0.3 * cm))

        story.append(PageBreak())
        story.append(Paragraph("四、分类违规分析", heading1_style))

        category_data = stats.get("category_breakdown", {})
        if category_data:
            cat_table_data = [["安全分类", "违规数量", "占比"]]
            total_violations = sum(v.get("violation", 0) for v in category_data.values())
            for cat, data in sorted(category_data.items(), key=lambda x: -x[1].get("violation", 0)):
                v_count = data.get("violation", 0)
                cat_table_data.append([
                    cat,
                    str(v_count),
                    f"{round(v_count / max(1, total_violations) * 100, 1)}%",
                ])
            cat_table = Table(cat_table_data, colWidths=[6 * cm, 4 * cm, 4 * cm])
            cat_table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6366f1")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.gray),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(cat_table)
            story.append(Spacer(1, 0.3 * cm))

            if "category" in chart_paths and os.path.exists(chart_paths["category"]):
                story.append(RLImage(chart_paths["category"], width=16 * cm, height=9 * cm))

        story.append(Spacer(1, 0.5 * cm))
        story.append(Paragraph("五、部门合规分析", heading1_style))

        dept_data = stats.get("department_breakdown", {})
        if dept_data:
            dept_table_data = [["部门", "违规数量", "占比"]]
            total_dept = sum(v.get("violation", 0) for v in dept_data.values())
            for dept, data in sorted(dept_data.items(), key=lambda x: -x[1].get("violation", 0)):
                v_count = data.get("violation", 0)
                dept_table_data.append([
                    dept,
                    str(v_count),
                    f"{round(v_count / max(1, total_dept) * 100, 1)}%",
                ])
            dept_table = Table(dept_table_data, colWidths=[6 * cm, 4 * cm, 4 * cm])
            dept_table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#059669")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.gray),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(dept_table)

        story.append(Spacer(1, 0.5 * cm))
        story.append(Paragraph("六、整改时效分析", heading1_style))
        story.append(Paragraph(
            f"本期共完成工单 <b>{stats['completed_tickets']}</b> 条，"
            f"平均修复时长为 <b>{stats['avg_fix_hours']}</b> 小时，"
            f"修复时长中位数为 <b>{stats['median_fix_hours']}</b> 小时。",
            normal_style
        ))

        if stats["overdue_tickets"] > 0:
            story.append(Paragraph(
                f"<font color='#dc2626'><b>⚠️ 注意：当前存在 {stats['overdue_tickets']} 条超时未处理工单，"
                f"请相关部门尽快跟进处理！</b></font>",
                normal_style
            ))

        story.append(Spacer(1, 1 * cm))
        story.append(Paragraph("— 报告结束 —", ParagraphStyle(
            "EndNote", parent=normal_style, alignment=1, textColor=colors.gray)))

        doc.build(story)
        logger.info(f"PDF报告已生成: {pdf_path}")

    def _generate_excel(self, report: models.ComplianceReport, excel_path: str, stats: Dict[str, Any]) -> None:
        wb = Workbook()
        header_font = Font(bold=True, color="FFFFFF", size=11)
        header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )

        def style_header(ws, row: int, max_col: int):
            for col in range(1, max_col + 1):
                cell = ws.cell(row=row, column=col)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = center_align
                cell.border = thin_border

        def style_data(ws, start_row: int, end_row: int, max_col: int):
            for r in range(start_row, end_row + 1):
                for c in range(1, max_col + 1):
                    cell = ws.cell(row=r, column=c)
                    cell.alignment = center_align
                    cell.border = thin_border

        ws1 = wb.active
        ws1.title = "总览"

        ws1.cell(row=1, column=1, value="安全合规态势报告").font = Font(bold=True, size=16)
        ws1.merge_cells("A1:D1")
        ws1.cell(row=2, column=1, value=f"报告期间: {report.report_period}")
        ws1.cell(row=3, column=1, value=f"生成时间: {report.report_date.strftime('%Y-%m-%d %H:%M:%S')}")
        ws1.cell(row=4, column=1, value=f"生成人: {report.generated_by}")

        row = 6
        ws1.cell(row=row, column=1, value="指标")
        ws1.cell(row=row, column=2, value="数值")
        ws1.cell(row=row, column=3, value="指标")
        ws1.cell(row=row, column=4, value="数值")
        style_header(ws1, row, 4)

        overview_items = [
            ("资产总数", stats["total_assets"], "基准总数", stats["total_benchmarks"]),
            ("检查项总数", stats["total_checks"], "合规项", stats["compliant_count"]),
            ("违规项", stats["violation_count"], "整体合规率", f"{stats['compliance_rate']}%"),
            ("待处理工单", stats["pending_tickets"], "处理中工单", stats["in_progress_tickets"]),
            ("已完成工单", stats["completed_tickets"], "超时工单", stats["overdue_tickets"]),
            ("平均修复时长", f"{stats['avg_fix_hours']}小时", "修复时长中位数", f"{stats['median_fix_hours']}小时"),
            ("高风险项", stats["high_count"], "中风险项", stats["medium_count"]),
            ("低风险项", stats["low_count"], "", ""),
        ]

        for i, (a, b, c, d) in enumerate(overview_items):
            r = row + 1 + i
            ws1.cell(row=r, column=1, value=a)
            ws1.cell(row=r, column=2, value=b)
            ws1.cell(row=r, column=3, value=c)
            ws1.cell(row=r, column=4, value=d)
        style_data(ws1, row + 1, row + len(overview_items), 4)

        for col in range(1, 5):
            ws1.column_dimensions[get_column_letter(col)].width = 22

        ws2 = wb.create_sheet("风险分布")
        ws2.cell(row=1, column=1, value="风险等级分布统计").font = Font(bold=True, size=14)
        ws2.merge_cells("A1:C1")

        ws2.cell(row=3, column=1, value="风险等级")
        ws2.cell(row=3, column=2, value="数量")
        ws2.cell(row=3, column=3, value="占比")
        style_header(ws2, 3, 3)

        severity_items = [
            ("高危 (High)", stats["high_count"], "#dc2626"),
            ("中危 (Medium)", stats["medium_count"], "#f59e0b"),
            ("低危 (Low)", stats["low_count"], "#22c55e"),
        ]
        total_v = max(1, stats["violation_count"])
        for i, (name, count, color) in enumerate(severity_items):
            r = 4 + i
            ws2.cell(row=r, column=1, value=name)
            ws2.cell(row=r, column=2, value=count)
            ws2.cell(row=r, column=3, value=f"{round(count / total_v * 100, 1)}%")
        style_data(ws2, 4, 4 + len(severity_items) - 1, 3)

        pie = PieChart()
        pie.title = "风险等级分布"
        labels = Reference(ws2, min_col=1, min_row=4, max_row=4 + len(severity_items) - 1)
        data_ref = Reference(ws2, min_col=2, min_row=3, max_row=4 + len(severity_items) - 1)
        pie.add_data(data_ref, titles_from_data=True)
        pie.set_categories(labels)
        pie.height = 12
        pie.width = 16
        ws2.add_chart(pie, "E3")

        for col in range(1, 4):
            ws2.column_dimensions[get_column_letter(col)].width = 18

        ws3 = wb.create_sheet("合规趋势")
        ws3.cell(row=1, column=1, value="合规率趋势数据").font = Font(bold=True, size=14)
        ws3.merge_cells("A1:E1")

        trend = stats.get("trend_data", {}).get("compliance_trend", [])
        ws3.cell(row=3, column=1, value="日期")
        ws3.cell(row=3, column=2, value="合规率(%)")
        ws3.cell(row=3, column=3, value="检查总数")
        ws3.cell(row=3, column=4, value="违规数")
        style_header(ws3, 3, 4)

        for i, d in enumerate(trend):
            r = 4 + i
            ws3.cell(row=r, column=1, value=d["date"])
            ws3.cell(row=r, column=2, value=d["compliance_rate"])
            ws3.cell(row=r, column=3, value=d["total_checks"])
            ws3.cell(row=r, column=4, value=d["violations"])

        if trend:
            style_data(ws3, 4, 3 + len(trend), 4)

            line_chart = LineChart()
            line_chart.title = "合规率趋势"
            line_chart.y_axis.title = "合规率 (%)"
            line_chart.x_axis.title = "日期"
            data_ref = Reference(ws3, min_col=2, min_row=3, max_row=3 + len(trend), max_col=2)
            cats_ref = Reference(ws3, min_col=1, min_row=4, max_row=3 + len(trend))
            line_chart.add_data(data_ref, titles_from_data=True)
            line_chart.set_categories(cats_ref)
            line_chart.height = 10
            line_chart.width = 20
            ws3.add_chart(line_chart, "F3")

        for col in range(1, 5):
            ws3.column_dimensions[get_column_letter(col)].width = 16

        ws4 = wb.create_sheet("分类分析")
        ws4.cell(row=1, column=1, value="各安全分类违规分析").font = Font(bold=True, size=14)
        ws4.merge_cells("A1:C1")

        ws4.cell(row=3, column=1, value="安全分类")
        ws4.cell(row=3, column=2, value="违规数量")
        ws4.cell(row=3, column=3, value="占比")
        style_header(ws4, 3, 3)

        category_data = stats.get("category_breakdown", {})
        total_cat = sum(v.get("violation", 0) for v in category_data.values()) or 1
        sorted_cats = sorted(category_data.items(), key=lambda x: -x[1].get("violation", 0))
        for i, (cat, data) in enumerate(sorted_cats):
            r = 4 + i
            v_count = data.get("violation", 0)
            ws4.cell(row=r, column=1, value=cat)
            ws4.cell(row=r, column=2, value=v_count)
            ws4.cell(row=r, column=3, value=f"{round(v_count / total_cat * 100, 1)}%")

        if sorted_cats:
            style_data(ws4, 4, 3 + len(sorted_cats), 3)

            bar = BarChart()
            bar.title = "各分类违规项分布"
            bar.y_axis.title = "违规数量"
            bar.x_axis.title = "安全分类"
            data_ref = Reference(ws4, min_col=2, min_row=3, max_row=3 + len(sorted_cats), max_col=2)
            cats_ref = Reference(ws4, min_col=1, min_row=4, max_row=3 + len(sorted_cats))
            bar.add_data(data_ref, titles_from_data=True)
            bar.set_categories(cats_ref)
            bar.height = 10
            bar.width = 16
            ws4.add_chart(bar, "E3")

        for col in range(1, 4):
            ws4.column_dimensions[get_column_letter(col)].width = 22

        ws5 = wb.create_sheet("部门分析")
        ws5.cell(row=1, column=1, value="各部门合规分析").font = Font(bold=True, size=14)
        ws5.merge_cells("A1:C1")

        ws5.cell(row=3, column=1, value="部门")
        ws5.cell(row=3, column=2, value="违规数量")
        ws5.cell(row=3, column=3, value="占比")
        style_header(ws5, 3, 3)

        dept_data = stats.get("department_breakdown", {})
        total_dept = sum(v.get("violation", 0) for v in dept_data.values()) or 1
        sorted_depts = sorted(dept_data.items(), key=lambda x: -x[1].get("violation", 0))
        for i, (dept, data) in enumerate(sorted_depts):
            r = 4 + i
            v_count = data.get("violation", 0)
            ws5.cell(row=r, column=1, value=dept)
            ws5.cell(row=r, column=2, value=v_count)
            ws5.cell(row=r, column=3, value=f"{round(v_count / total_dept * 100, 1)}%")

        if sorted_depts:
            style_data(ws5, 4, 3 + len(sorted_depts), 3)

        for col in range(1, 4):
            ws5.column_dimensions[get_column_letter(col)].width = 22

        ws6 = wb.create_sheet("工单明细")
        ws6.cell(row=1, column=1, value="工单明细数据").font = Font(bold=True, size=14)
        ws6.merge_cells("A1:J1")

        headers = ["工单号", "标题", "风险等级", "状态", "责任人", "截止时间", "创建时间", "完成时间", "修复时长(小时)", "优先级"]
        for i, h in enumerate(headers, 1):
            ws6.cell(row=3, column=i, value=h)
        style_header(ws6, 3, len(headers))

        tickets = self.db.query(models.Ticket).order_by(models.Ticket.created_at.desc()).limit(500).all()
        for i, t in enumerate(tickets):
            r = 4 + i
            fix_hours = ""
            if t.created_at and t.resolved_at:
                fix_hours = round((t.resolved_at - t.created_at).total_seconds() / 3600, 2)
            ws6.cell(row=r, column=1, value=t.ticket_no)
            ws6.cell(row=r, column=2, value=t.title)
            ws6.cell(row=r, column=3, value=t.severity.value)
            ws6.cell(row=r, column=4, value=t.status.value)
            ws6.cell(row=r, column=5, value=t.assignee.full_name if t.assignee else (t.assignee.username if t.assignee else ""))
            ws6.cell(row=r, column=6, value=t.deadline.strftime("%Y-%m-%d %H:%M"))
            ws6.cell(row=r, column=7, value=t.created_at.strftime("%Y-%m-%d %H:%M"))
            ws6.cell(row=r, column=8, value=t.resolved_at.strftime("%Y-%m-%d %H:%M") if t.resolved_at else "")
            ws6.cell(row=r, column=9, value=fix_hours)
            ws6.cell(row=r, column=10, value=f"P{t.priority}")

        if tickets:
            style_data(ws6, 4, 3 + len(tickets), len(headers))

        col_widths = [24, 50, 10, 14, 14, 18, 18, 18, 14, 10]
        for i, w in enumerate(col_widths, 1):
            ws6.column_dimensions[get_column_letter(i)].width = w

        wb.save(excel_path)
        logger.info(f"Excel报告已生成: {excel_path}")

    def get_reports_list(
        self,
        limit: int = 50,
        skip: int = 0,
    ) -> Tuple[List[models.ComplianceReport], int]:
        query = self.db.query(models.ComplianceReport)
        total = query.count()
        reports = query.order_by(models.ComplianceReport.created_at.desc()).offset(skip).limit(limit).all()
        return reports, total

    def get_report_path(self, report_id: int, report_type: str = "pdf") -> Optional[str]:
        report = self.db.query(models.ComplianceReport).filter(models.ComplianceReport.id == report_id).first()
        if not report:
            return None
        if report_type == "pdf":
            return report.pdf_path
        elif report_type == "excel":
            return report.excel_path
        return None
