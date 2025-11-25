# show_leaves.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import Config
from models.models import LeaveRequest

engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, future=True)
Session = sessionmaker(bind=engine, future=True)
s = Session()

print("ALL LEAVE REQUESTS (user_id, id, start, end, days, status):")
for lr in s.query(LeaveRequest).order_by(LeaveRequest.start_date).all():
    print(lr.user_id, lr.id, lr.start_date, lr.end_date, float(lr.days), lr.status)

print("\nLEAVES FOR BOB (user_id = 3):")
for lr in s.query(LeaveRequest).filter(LeaveRequest.user_id==3).order_by(LeaveRequest.start_date).all():
    print(lr.id, lr.start_date, lr.end_date, float(lr.days), lr.status)

s.close()
