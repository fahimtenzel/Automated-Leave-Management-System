# models/models.py
from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    Text,
    Boolean,
    TIMESTAMP,
    ForeignKey,
    Numeric,
    DateTime,
    func,
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    emp_id = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    role = Column(String(50), nullable=False, default="employee")  # employee, manager, hr, admin
    department = Column(String(100), nullable=True)
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    hire_date = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    manager = relationship("User", remote_side=[id], backref="reports", uselist=False)

    def __repr__(self):
        return f"<User id={self.id} emp_id={self.emp_id} name={self.name} role={self.role}>"


class LeaveType(Base):
    __tablename__ = "leave_types"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    yearly_allocation = Column(Numeric(5, 2), nullable=False, default=0)

    def __repr__(self):
        return f"<LeaveType id={self.id} name={self.name} allocation={self.yearly_allocation}>"


class LeaveBalance(Base):
    __tablename__ = "leave_balances"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    leave_type_id = Column(Integer, ForeignKey("leave_types.id"), nullable=False)
    year = Column(Integer, nullable=False)
    allocated = Column(Numeric(6, 2), nullable=False, default=0)
    used = Column(Numeric(6, 2), nullable=False, default=0)

    user = relationship("User", backref="leave_balances")
    leave_type = relationship("LeaveType")

    def remaining(self):
        return float(self.allocated) - float(self.used)

    def __repr__(self):
        return f"<LeaveBalance user={self.user_id} type={self.leave_type_id} year={self.year} allocated={self.allocated} used={self.used}>"


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    leave_type_id = Column(Integer, ForeignKey("leave_types.id"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    days = Column(Numeric(6, 2), nullable=False)
    status = Column(String(30), nullable=False, default="pending")  # pending, approved, rejected, cancelled
    applied_on = Column(DateTime(timezone=True), server_default=func.now())
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    manager_remarks = Column(Text, nullable=True)
    hr_override = Column(Boolean, default=False)
    updated_on = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User", foreign_keys=[user_id], backref="leave_requests")
    manager = relationship("User", foreign_keys=[manager_id])

    def __repr__(self):
        return f"<LeaveRequest id={self.id} user={self.user_id} {self.start_date}..{self.end_date} days={self.days} status={self.status}>"


class PublicHoliday(Base):
    __tablename__ = "public_holidays"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    date = Column(Date, nullable=False, index=True)

    def __repr__(self):
        return f"<PublicHoliday {self.name} {self.date}>"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    entity = Column(String(100), nullable=False)
    entity_id = Column(Integer, nullable=True)
    action = Column(String(100), nullable=False)
    performed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    details = Column(Text, nullable=True)
    created_on = Column(DateTime(timezone=True), server_default=func.now())

    actor = relationship("User", foreign_keys=[performed_by])

    def __repr__(self):
        return f"<AuditLog {self.action} {self.entity}:{self.entity_id} by={self.performed_by}>"
