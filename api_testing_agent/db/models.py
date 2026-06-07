from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import uuid

Base = declarative_base()

def generate_uuid():
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=generate_uuid)
    username = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    sessions = relationship("Session", back_populates="user")

class Session(Base):
    __tablename__ = "sessions"
    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    last_active = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="sessions")

class TestRun(Base):
    __tablename__ = "test_runs"
    id = Column(String, primary_key=True, default=generate_uuid)
    session_id = Column(String)
    user_id = Column(String)
    collection_name = Column(String)
    endpoint_path = Column(String)
    method = Column(String)
    payload_json = Column(Text)
    response_json = Column(Text)
    status_code = Column(Integer)
    latency_ms = Column(Float)
    verdict = Column(String)
    analysis = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class APICollection(Base):
    __tablename__ = "api_collections"
    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String)
    source_file = Column(String)
    format = Column(String)
    base_url = Column(String)
    endpoint_count = Column(Integer)
    last_parsed_at = Column(DateTime, default=datetime.utcnow)
