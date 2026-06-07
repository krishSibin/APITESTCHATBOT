from sqlalchemy.orm import Session as DbSession
from sqlalchemy import desc
from db.models import TestRun, User, Session

def save_run(db: DbSession, run_data: dict):
    run = TestRun(**run_data)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run

def get_runs_for_user(db: DbSession, user_id: str, limit: int = 20):
    return db.query(TestRun).filter(TestRun.user_id == user_id).order_by(desc(TestRun.created_at)).limit(limit).all()

def get_all_runs(db: DbSession, limit: int = 100):
    return db.query(TestRun).order_by(desc(TestRun.created_at)).limit(limit).all()
