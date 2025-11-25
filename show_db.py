from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import Config
from models.models import User, LeaveType

engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, future=True)
Session = sessionmaker(bind=engine, future=True)
s = Session()

print("USERS:")
for u in s.query(User).all():
    print(f"id={u.id} emp_id={u.emp_id} name={u.name} role={u.role} department={u.department}")

print("\nLEAVE TYPES:")
for lt in s.query(LeaveType).all():
    print(f"id={lt.id} name={lt.name} allocation={float(lt.yearly_allocation)}")

s.close()
