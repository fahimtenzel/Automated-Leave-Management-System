# api/routes.py
from flask import Blueprint, jsonify, request, current_app
from config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, date
from models.models import (
    Base, User, LeaveRequest, LeaveType, LeaveBalance, PublicHoliday, AuditLog
)
from services.leave_service import compute_working_days, detect_overlap, check_balance

# Setup engine & sessionmaker (use same DB as app)
ENGINE = create_engine(Config.SQLALCHEMY_DATABASE_URI, echo=False, future=True)
Session = sessionmaker(bind=ENGINE, future=True)

api_bp = Blueprint("api", __name__)


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "component": "api"}), 200


# -------------------------
# Basic list & create (keep from Phase 1)
# -------------------------
@api_bp.route("/leave-requests", methods=["GET"])
def list_leave_requests():
    s = Session()
    try:
        lrs = s.query(LeaveRequest).order_by(LeaveRequest.applied_on.desc()).all()
        out = []
        for lr in lrs:
            out.append({
                "id": lr.id,
                "user_id": lr.user_id,
                "leave_type_id": lr.leave_type_id,
                "start_date": lr.start_date.isoformat(),
                "end_date": lr.end_date.isoformat(),
                "days": float(lr.days),
                "status": lr.status,
                "manager_id": lr.manager_id,
                "manager_remarks": lr.manager_remarks
            })
        return jsonify({"leave_requests": out}), 200
    finally:
        s.close()


@api_bp.route("/leave-requests", methods=["POST"])
def create_leave_request():
    payload = request.get_json(silent=True) or {}
    required = ("user_id", "leave_type_id", "start_date", "end_date")
    missing = [k for k in required if k not in payload]
    if missing:
        return jsonify({"error": "missing_fields", "details": missing}), 400

    # parse dates
    try:
        start = datetime.strptime(payload["start_date"], "%Y-%m-%d").date()
        end = datetime.strptime(payload["end_date"], "%Y-%m-%d").date()
    except Exception as e:
        return jsonify({"error": "invalid_date_format", "details": str(e)}), 400

    if end < start:
        return jsonify({"error": "end_before_start"}), 400

    s = Session()
    try:
        # Validate user & leave type
        user = s.get(User, int(payload["user_id"]))
        lt = s.get(LeaveType, int(payload["leave_type_id"]))
        if not user or not lt:
            return jsonify({"error": "invalid_user_or_leave_type"}), 400

        # Prevent overlap (using our service)
        if detect_overlap(s, user.id, start, end):
            return jsonify({"error": "overlap_detected"}), 400

        # Load holidays for compute_working_days
        phs = s.query(PublicHoliday).all()
        holidays = set([p.date for p in phs])

        days = compute_working_days(start, end, holidays)

        # Simple balance check: find balance for user, this year
        year = start.year
        allowed, remaining = check_balance(s, user.id, lt.id, year, days)
        if not allowed:
            return jsonify({"error": "insufficient_balance", "days_requested": days, "remaining": remaining}), 400

        # Create leave request (status pending)
        lr = LeaveRequest(
            user_id=user.id,
            leave_type_id=lt.id,
            start_date=start,
            end_date=end,
            days=days,
            status="pending",
            manager_id=user.manager_id
        )
        s.add(lr)
        s.commit()

        # Audit log
        log = AuditLog(entity="leave_request", entity_id=lr.id,
                       action="created", performed_by=user.id,
                       details=f"created by user {user.id}")
        s.add(log)
        s.commit()

        return jsonify({
            "message": "created",
            "leave_request": {
                "id": lr.id,
                "user_id": lr.user_id,
                "start_date": lr.start_date.isoformat(),
                "end_date": lr.end_date.isoformat(),
                "days": float(lr.days),
                "status": lr.status
            }
        }), 201
    except SQLAlchemyError as e:
        s.rollback()
        current_app.logger.exception("DB error creating leave request: %s", e)
        return jsonify({"error": "internal_db_error", "details": str(e)}), 500
    except Exception as e:
        s.rollback()
        current_app.logger.exception("Error creating leave request: %s", e)
        return jsonify({"error": "internal_error", "details": str(e)}), 500
    finally:
        s.close()


# -------------------------
# Manager inbox: pending approvals for a manager
# -------------------------
@api_bp.route("/manager/<int:manager_id>/pending", methods=["GET"])
def manager_pending(manager_id: int):
    s = Session()
    try:
        # pending requests where manager_id == manager_id
        lrs = s.query(LeaveRequest).filter_by(manager_id=manager_id, status="pending").order_by(LeaveRequest.applied_on.desc()).all()
        out = []
        for lr in lrs:
            out.append({
                "id": lr.id,
                "user_id": lr.user_id,
                "user_name": (s.get(User, lr.user_id).name if s.get(User, lr.user_id) else None),
                "leave_type_id": lr.leave_type_id,
                "start_date": lr.start_date.isoformat(),
                "end_date": lr.end_date.isoformat(),
                "days": float(lr.days),
                "status": lr.status,
                "applied_on": lr.applied_on.isoformat() if lr.applied_on else None
            })
        return jsonify({"pending": out}), 200
    finally:
        s.close()


# -------------------------
# Approve leave (manager or HR)
# -------------------------
@api_bp.route("/leave-requests/<int:lr_id>/approve", methods=["PUT"])
def approve_leave(lr_id: int):
    """
    Approve a leave request. Body optional: { "performed_by": <user_id>, "manager_remarks": "..." }
    This endpoint:
      - checks current status
      - marks request approved
      - increments LeaveBalance.used (transactionally)
      - logs AuditLog
    """
    payload = request.get_json(silent=True) or {}
    performed_by = payload.get("performed_by")
    manager_remarks = payload.get("manager_remarks")
    s = Session()
    try:
        lr = s.get(LeaveRequest, lr_id)
        if not lr:
            return jsonify({"error": "not_found"}), 404
        if lr.status != "pending":
            return jsonify({"error": "invalid_status", "current": lr.status}), 400

        # Re-check balance to avoid race conditions
        year = lr.start_date.year
        allowed, remaining = check_balance(s, lr.user_id, lr.leave_type_id, year, float(lr.days))
        if not allowed:
            return jsonify({"error": "insufficient_balance_on_approval", "remaining": remaining}), 400

        # Perform DB updates in one explicit transaction (commit/rollback manually)
        try:
            # Update leave balance used
            lb = s.query(LeaveBalance).filter_by(
                user_id=lr.user_id,
                leave_type_id=lr.leave_type_id,
                year=year
            ).first()
            if not lb:
                return jsonify({"error": "no_balance_found"}), 400

            lb.used = float(lb.used) + float(lr.days)
            s.add(lb)

            # Update leave request status
            lr.status = "approved"
            lr.manager_remarks = manager_remarks
            if performed_by:
                # record who approved
                lr.manager_id = performed_by

            s.add(lr)

            # Create audit log
            log = AuditLog(
                entity="leave_request",
                entity_id=lr.id,
                action="approved",
                performed_by=performed_by or lr.manager_id,
                details=f"approved by {performed_by or lr.manager_id}; remarks={manager_remarks}"
            )
            s.add(log)

            # commit all changes
            s.commit()
        except Exception as inner_e:
            s.rollback()
            current_app.logger.exception("DB error during approve transaction: %s", inner_e)
            return jsonify({"error": "internal_db_error", "details": str(inner_e)}), 500

        return jsonify({"message": "approved", "leave_request_id": lr.id}), 200
    except Exception as e:
        current_app.logger.exception("Error approving leave: %s", e)
        # make sure we rollback if anything odd happened
        try:
            s.rollback()
        except Exception:
            pass
        return jsonify({"error": "internal_db_error", "details": str(e)}), 500
    finally:
        s.close()


# -------------------------
# Reject leave (manager or HR)
# -------------------------
@api_bp.route("/leave-requests/<int:lr_id>/reject", methods=["PUT"])
def reject_leave(lr_id: int):
    """
    Reject a leave request. Body: { "performed_by": <user_id>, "manager_remarks": "reason" }
    Sets status to rejected and writes audit log. No balance mutation.
    """
    payload = request.get_json(silent=True) or {}
    performed_by = payload.get("performed_by")
    manager_remarks = payload.get("manager_remarks")
    s = Session()
    try:
        lr = s.get(LeaveRequest, lr_id)
        if not lr:
            return jsonify({"error": "not_found"}), 404
        if lr.status != "pending":
            return jsonify({"error": "invalid_status", "current": lr.status}), 400

        try:
            lr.status = "rejected"
            lr.manager_remarks = manager_remarks
            if performed_by:
                lr.manager_id = performed_by
            s.add(lr)

            # Log rejection
            log = AuditLog(
                entity="leave_request",
                entity_id=lr.id,
                action="rejected",
                performed_by=performed_by or lr.manager_id,
                details=f"rejected by {performed_by or lr.manager_id}; remarks={manager_remarks}"
            )
            s.add(log)

            s.commit()
        except Exception as inner_e:
            s.rollback()
            current_app.logger.exception("DB error during reject transaction: %s", inner_e)
            return jsonify({"error": "internal_db_error", "details": str(inner_e)}), 500

        return jsonify({"message": "rejected", "leave_request_id": lr.id}), 200
    except Exception as e:
        current_app.logger.exception("Error rejecting leave: %s", e)
        try:
            s.rollback()
        except Exception:
            pass
        return jsonify({"error": "internal_db_error", "details": str(e)}), 500
    finally:
        s.close()



# -------------------------
# Reject leave (manager or HR)
# -------------------------
@api_bp.route("/leave-requests/<int:lr_id>/reject", methods=["PUT"])
def reject_leave(lr_id: int):
    """
    Reject a leave request. Body: { "performed_by": <user_id>, "manager_remarks": "reason" }
    Sets status to rejected and writes audit log. No balance mutation.
    """
    payload = request.get_json(silent=True) or {}
    performed_by = payload.get("performed_by")
    manager_remarks = payload.get("manager_remarks")
    s = Session()
    try:
        lr = s.get(LeaveRequest, lr_id)
        if not lr:
            return jsonify({"error": "not_found"}), 404
        if lr.status != "pending":
            return jsonify({"error": "invalid_status", "current": lr.status}), 400

        with s.begin():
            lr.status = "rejected"
            lr.manager_remarks = manager_remarks
            # Log rejection
            log = AuditLog(entity="leave_request", entity_id=lr.id, action="rejected", performed_by=performed_by or lr.manager_id,
                           details=f"rejected by {performed_by or lr.manager_id}; remarks={manager_remarks}")
            s.add(log)

        return jsonify({"message": "rejected", "leave_request_id": lr.id}), 200
    except SQLAlchemyError as e:
        s.rollback()
        current_app.logger.exception("DB error rejecting leave: %s", e)
        return jsonify({"error": "internal_db_error", "details": str(e)}), 500
    except Exception as e:
        s.rollback()
        current_app.logger.exception("Error rejecting leave: %s", e)
        return jsonify({"error": "internal_error", "details": str(e)}), 500
    finally:
        s.close()


# -------------------------
# Department availability (simple)
# -------------------------
@api_bp.route("/availability", methods=["GET"])
def department_availability():
    """
    Query params:
      - department (optional)
      - date (YYYY-MM-DD) optional; defaults to today.
    Returns list of absent users on the given date and %unavailable.
    """
    department = request.args.get("department")
    date_str = request.args.get("date")
    try:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()
    except Exception:
        return jsonify({"error": "invalid_date_format"}), 400

    s = Session()
    try:
        # Query approved leave requests that include target_date
        q = s.query(LeaveRequest).filter(
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= target_date,
            LeaveRequest.end_date >= target_date
        )
        if department:
            # join with users to filter by department
            q = q.join(User, LeaveRequest.user_id == User.id).filter(User.department == department)

        results = q.all()
        absent_user_ids = [r.user_id for r in results]
        # compute department size if department provided, else total employees
        if department:
            total = s.query(User).filter(User.department == department).count()
        else:
            total = s.query(User).count()

        unavailable_pct = (len(absent_user_ids) / total * 100) if total > 0 else 0.0

        # include simple details
        users = []
        for uid in absent_user_ids:
            u = s.get(User, uid)
            users.append({"id": u.id, "name": u.name, "department": u.department})

        return jsonify({
            "date": target_date.isoformat(),
            "department": department,
            "absent_count": len(absent_user_ids),
            "total": total,
            "unavailable_pct": round(unavailable_pct, 2),
            "absent_users": users
        }), 200
    finally:
        s.close()
