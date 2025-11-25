# scripts/seed_db.py
"""
Seed script for the leave-mgr project.
Run:
    (.venv) python scripts/seed_db.py
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import Config
from models.models import Base, User, LeaveType, LeaveBalance, PublicHoliday, LeaveRequest
from datetime import date

ENGINE = create_engine(Config.SQLALCHEMY_DATABASE_URI, echo=False, future=True)
Session = sessionmaker(bind=ENGINE, future=True)

def reset_db():
    print("Creating / resetting database tables...")
    Base.metadata.create_all(bind=ENGINE)
    print("Tables created.")

def seed():
    s = Session()
    try:
        # Check if users already exist
        existing = s.query(User).first()
        if existing:
            print("Data already exists. Exiting seed (to avoid duplicates).")
            return

        # Create sample users
        alice = User(emp_id="E001", name="Alice Manager", email="alice@example.com", role="manager", department="Engineering")
        bob = User(emp_id="E002", name="Bob Employee", email="bob@example.com", role="employee", department="Engineering", manager=alice)
        charlie = User(emp_id="E003", name="Charlie HR", email="charlie@example.com", role="hr", department="HR")

        s.add_all([alice, bob, charlie])
        s.commit()
        print("Inserted users.")

        # Leave types
        lt_casual = LeaveType(name="Casual", description="Casual leave", yearly_allocation=12)
        lt_sick = LeaveType(name="Sick", description="Sick leave", yearly_allocation=10)
        s.add_all([lt_casual, lt_sick])
        s.commit()
        print("Inserted leave types.")

        # Leave balances for Bob (employee)
        # ensure Bob has both balances (Casual=1, Sick=2)
        lb_bob_casual = LeaveBalance(user_id=bob.id, leave_type_id=lt_casual.id, year=2025, allocated=12, used=0)
        lb_bob_sick   = LeaveBalance(user_id=bob.id, leave_type_id=lt_sick.id,   year=2025, allocated=10, used=0)
        s.add_all([lb_bob_casual, lb_bob_sick])
        s.commit()

        print("Inserted leave balances.")

        # Public holidays
        ph1 = PublicHoliday(name="New Year", date=date(2025, 1, 1))
        ph2 = PublicHoliday(name="Independence Day", date=date(2025, 8, 15))
        s.add_all([ph1, ph2])
        s.commit()
        print("Inserted public holidays.")

        # Sample approved leave so calendar won't be empty
        sample_lr = LeaveRequest(
            user_id=bob.id,
            leave_type_id=lt_casual.id,
            start_date=date(2025, 11, 25),
            end_date=date(2025, 11, 26),
            days=2,
            status="approved",
            manager_id=alice.id
        )
        s.add(sample_lr)
        s.commit()
        print("Inserted sample leave request.")

        print("Seed completed.")
    except Exception as e:
        s.rollback()
        print("Error during seed:", e)
    finally:
        s.close()


if __name__ == "__main__":
    reset_db()
    seed()
