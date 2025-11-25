# services/leave_service.py
from datetime import date, timedelta
from typing import Set
from sqlalchemy import and_
from models.models import LeaveRequest

def compute_working_days(start: date, end: date, holidays: Set[date], weekend_days={5,6}) -> int:
    """
    Count working days between start and end (inclusive), excluding weekend days and dates in holidays set.
    weekend_days uses Python weekday numbers (Mon=0 ... Sun=6). Default excludes Saturday(5) and Sunday(6).
    """
    if end < start:
        return 0
    days = 0
    d = start
    while d <= end:
        if d.weekday() not in weekend_days and d not in holidays:
            days += 1
        d += timedelta(days=1)
    return days


def detect_overlap(session, user_id: int, start: date, end: date) -> bool:
    """
    Check if the given user has any existing leave requests that overlap with [start, end].
    This checks approved or pending requests (customize as needed).
    Returns True if any overlap exists.
    """
    # Query LeaveRequest table for same user and overlapping date ranges
    overlaps = session.query(LeaveRequest).filter(
        LeaveRequest.user_id == user_id,
        LeaveRequest.status.in_(["pending", "approved"]),
        # overlap condition: (existing.start <= end) and (existing.end >= start)
        and_(LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)
    ).count()
    return overlaps > 0


def check_balance(session, user_id: int, leave_type_id: int, year: int, days_requested: float) -> (bool, float):
    """
    Check whether the user has enough leave balance for a given leave type and year.
    Returns (is_allowed: bool, remaining_days: float)
    Note: This does not mutate DB — caller should update balance on approval.
    """
    from models.models import LeaveBalance
    lb = session.query(LeaveBalance).filter_by(user_id=user_id, leave_type_id=leave_type_id, year=year).first()
    if not lb:
        return False, 0.0
    remaining = float(lb.allocated) - float(lb.used)
    return (days_requested <= remaining), remaining
