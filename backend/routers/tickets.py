from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime

from backend.database import get_db
from backend import models, schemas
from backend.auth import get_current_user, require_roles
from backend.utils.logger import write_audit_log
from backend.services import TicketService

router = APIRouter(prefix="/api/tickets", tags=["工单管理"])


@router.get("", response_model=dict)
def list_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[models.TicketStatus] = None,
    severity: Optional[models.Severity] = None,
    assignee_id: Optional[int] = None,
    asset_id: Optional[int] = None,
    keyword: Optional[str] = None,
    only_overdue: bool = Query(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Ticket)

    if current_user.role in [models.UserRole.ENGINEER]:
        query = query.filter(
            (models.Ticket.assignee_id == current_user.id) |
            (models.Ticket.escalated_to_id == current_user.id)
        )

    if status:
        query = query.filter(models.Ticket.status == status)
    if severity:
        query = query.filter(models.Ticket.severity == severity)
    if assignee_id:
        query = query.filter(
            (models.Ticket.assignee_id == assignee_id) |
            (models.Ticket.escalated_to_id == assignee_id)
        )
    if asset_id:
        query = query.filter(models.Ticket.asset_id == asset_id)
    if keyword:
        query = query.filter(
            (models.Ticket.title.contains(keyword)) |
            (models.Ticket.ticket_no.contains(keyword))
        )
    if only_overdue:
        query = query.filter(
            models.Ticket.deadline < datetime.now(),
            models.Ticket.status != models.TicketStatus.COMPLETED,
        )

    total = query.count()
    tickets = query.order_by(models.Ticket.priority.desc(), models.Ticket.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    items = []
    for t in tickets:
        items.append({
            "id": t.id,
            "ticket_no": t.ticket_no,
            "title": t.title,
            "description": t.description,
            "severity": t.severity.value,
            "status": t.status.value,
            "priority": t.priority,
            "asset_id": t.asset_id,
            "asset_name": t.asset.name if t.asset else None,
            "scan_result_id": t.scan_result_id,
            "assignee_id": t.assignee_id,
            "assignee_name": f"{t.assignee.full_name or t.assignee.username}" if t.assignee else None,
            "escalated_to_id": t.escalated_to_id,
            "escalated_to_name": f"{t.escalated_to.full_name or t.escalated_to.username}" if t.escalated_to else None,
            "deadline": t.deadline,
            "created_at": t.created_at,
            "updated_at": t.updated_at,
            "resolved_at": t.resolved_at,
            "escalated_at": t.escalated_at,
            "reminder_count": t.reminder_count,
            "rejection_count": t.rejection_count,
            "is_overdue": t.deadline < datetime.now() and t.status != models.TicketStatus.COMPLETED,
        })

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("", response_model=schemas.TicketResponse)
def create_ticket(
    ticket_in: schemas.TicketCreate,
    current_user: models.User = Depends(require_roles(models.UserRole.ADMIN, models.UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    service = TicketService(db, current_user)
    scan_result = None
    if ticket_in.scan_result_id:
        scan_result = db.query(models.ScanResult).filter(models.ScanResult.id == ticket_in.scan_result_id).first()

    ticket = None
    if scan_result:
        ticket = service.create_ticket_from_scan_result(scan_result)
        if ticket:
            if ticket_in.assignee_id and not ticket.assignee_id:
                service.assign_ticket(ticket, ticket_in.assignee_id)
            if ticket_in.description:
                ticket.description = ticket_in.description
    else:
        from datetime import datetime as _dt
        _ticket = models.Ticket(
            ticket_no=service._generate_ticket_no(),
            title=ticket_in.title,
            description=ticket_in.description,
            severity=ticket_in.severity,
            status=models.TicketStatus.PENDING,
            priority=1 if ticket_in.severity == models.Severity.LOW else 2,
            asset_id=ticket_in.asset_id,
            assignee_id=ticket_in.assignee_id,
            deadline=service._get_deadline_by_severity(ticket_in.severity),
        )
        db.add(_ticket)
        db.flush()
        service._add_history(_ticket, action="created", new_status=models.TicketStatus.PENDING)
        ticket = _ticket

    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("/{ticket_id}", response_model=dict)
def get_ticket_detail(
    ticket_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = db.query(models.Ticket).filter(models.Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="工单不存在")

    if current_user.role == models.UserRole.ENGINEER:
        if ticket.assignee_id != current_user.id and ticket.escalated_to_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权查看该工单")

    history = sorted(ticket.history, key=lambda h: h.created_at)

    return {
        "id": ticket.id,
        "ticket_no": ticket.ticket_no,
        "title": ticket.title,
        "description": ticket.description,
        "severity": ticket.severity.value,
        "status": ticket.status.value,
        "priority": ticket.priority,
        "asset_id": ticket.asset_id,
        "asset_name": ticket.asset.name if ticket.asset else None,
        "asset_ip": ticket.asset.ip_address if ticket.asset else None,
        "scan_result_id": ticket.scan_result_id,
        "scan_result": {
            "benchmark_name": ticket.scan_result.benchmark.name if ticket.scan_result and ticket.scan_result.benchmark else None,
            "check_item": ticket.scan_result.benchmark.check_item if ticket.scan_result and ticket.scan_result.benchmark else None,
            "expected_value": ticket.scan_result.expected_value if ticket.scan_result else None,
            "actual_value": ticket.scan_result.actual_value if ticket.scan_result else None,
            "deviation_detail": ticket.scan_result.deviation_detail if ticket.scan_result else None,
            "remediation": ticket.scan_result.benchmark.remediation if ticket.scan_result and ticket.scan_result.benchmark else None,
        } if ticket.scan_result else None,
        "assignee_id": ticket.assignee_id,
        "assignee_name": f"{ticket.assignee.full_name or ticket.assignee.username}" if ticket.assignee else None,
        "assignee_department": ticket.assignee.department if ticket.assignee else None,
        "escalated_to_id": ticket.escalated_to_id,
        "escalated_to_name": f"{ticket.escalated_to.full_name or ticket.escalated_to.username}" if ticket.escalated_to else None,
        "deadline": ticket.deadline,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
        "resolved_at": ticket.resolved_at,
        "escalated_at": ticket.escalated_at,
        "reminder_count": ticket.reminder_count,
        "rejection_count": ticket.rejection_count,
        "review_notes": ticket.review_notes,
        "remediation_note": ticket.remediation_note,
        "is_overdue": ticket.deadline < datetime.now() and ticket.status != models.TicketStatus.COMPLETED,
        "history": [
            {
                "id": h.id,
                "action": h.action,
                "old_status": h.old_status.value if h.old_status else None,
                "new_status": h.new_status.value if h.new_status else None,
                "operator_name": h.operator_name,
                "comment": h.comment,
                "created_at": h.created_at,
            }
            for h in history
        ],
    }


@router.put("/{ticket_id}")
def update_ticket(
    ticket_id: int,
    ticket_in: schemas.TicketUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = db.query(models.Ticket).filter(models.Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="工单不存在")

    old_status = ticket.status
    old_assignee = ticket.assignee

    service = TicketService(db, current_user)

    update_data = ticket_in.model_dump(exclude_unset=True)

    if "assignee_id" in update_data and update_data["assignee_id"] != ticket.assignee_id:
        service.assign_ticket(ticket, update_data["assignee_id"])

    if "status" in update_data and update_data["status"] != ticket.status:
        ticket.status = update_data["status"]

    for field in ["priority", "review_notes", "remediation_note", "description"]:
        if field in update_data:
            setattr(ticket, field, update_data[field])

    ticket.updated_at = datetime.now()

    write_audit_log(
        db,
        log_type=models.LogType.TICKET,
        action=f"更新工单 {ticket.ticket_no}",
        user=current_user,
        log_level=models.LogLevel.INFO,
        target_type="ticket",
        target_id=ticket.id,
        details=update_data,
    )
    db.commit()
    db.refresh(ticket)
    return {"message": "更新成功", "ticket_no": ticket.ticket_no}


@router.post("/{ticket_id}/action")
def ticket_action(
    ticket_id: int,
    action_data: schemas.TicketAction,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = db.query(models.Ticket).filter(models.Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="工单不存在")

    service = TicketService(db, current_user)
    action = action_data.action.lower()

    try:
        if action == "submit":
            service.submit_for_review(ticket, action_data.remediation_note)
        elif action == "approve":
            if current_user.role not in [models.UserRole.ADMIN, models.UserRole.MANAGER, models.UserRole.AUDITOR]:
                raise HTTPException(status_code=403, detail="无审核权限")
            service.review_ticket(ticket, approved=True, review_notes=action_data.comment)
        elif action == "reject":
            if current_user.role not in [models.UserRole.ADMIN, models.UserRole.MANAGER, models.UserRole.AUDITOR]:
                raise HTTPException(status_code=403, detail="无审核权限")
            service.review_ticket(ticket, approved=False, review_notes=action_data.comment)
        elif action == "escalate":
            service.escalate_ticket(ticket, action_data.comment or "手动升级")
        else:
            raise HTTPException(status_code=400, detail=f"不支持的操作: {action}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    return {"message": "操作成功", "action": action, "status": ticket.status.value}


@router.get("/statistics/summary")
def get_ticket_statistics(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = TicketService(db)
    stats = service.get_ticket_statistics()

    if current_user.role == models.UserRole.ENGINEER:
        my_query = db.query(models.Ticket).filter(
            (models.Ticket.assignee_id == current_user.id) |
            (models.Ticket.escalated_to_id == current_user.id)
        )
        stats = {
            "total": my_query.count(),
            "pending": my_query.filter(models.Ticket.status == models.TicketStatus.PENDING).count(),
            "in_progress": my_query.filter(models.Ticket.status == models.TicketStatus.IN_PROGRESS).count(),
            "pending_review": my_query.filter(models.Ticket.status == models.TicketStatus.PENDING_REVIEW).count(),
            "rejected": my_query.filter(models.Ticket.status == models.TicketStatus.REJECTED).count(),
            "escalated": my_query.filter(models.Ticket.status == models.TicketStatus.ESCALATED).count(),
            "completed": my_query.filter(models.Ticket.status == models.TicketStatus.COMPLETED).count(),
            "overdue": my_query.filter(
                models.Ticket.deadline < datetime.now(),
                models.Ticket.status != models.TicketStatus.COMPLETED,
            ).count(),
            "high_severity": my_query.filter(models.Ticket.severity == models.Severity.HIGH).count(),
            "medium_severity": my_query.filter(models.Ticket.severity == models.Severity.MEDIUM).count(),
            "low_severity": my_query.filter(models.Ticket.severity == models.Severity.LOW).count(),
        }

    return stats
