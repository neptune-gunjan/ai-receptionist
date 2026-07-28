from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey,
    Integer, String, Text, JSON
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from database import Base

_UTC = timezone.utc


def _now():
    return datetime.now(_UTC)


# Use JSON type that falls back to JSONB on PostgreSQL and JSON on SQLite
JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class CallSession(Base):
    __tablename__ = "chat_callsession"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_sid = Column(String(100), default="", index=True)
    candidate_name = Column(String(200), default="Caller")
    candidate_phone = Column(String(20), default="", index=True)
    job_description = Column(Text, default="")
    resume_text = Column(Text, default="")
    transcript = Column(JSON_TYPE, default=list)
    notes = Column(JSON_TYPE, default=dict)
    summary = Column(Text, default="")
    intent_score = Column(Integer, nullable=True)
    call_outcome = Column(String(30), default="")
    call_channel = Column(String(20), default="web")
    call_type = Column(String(30), default="receptionist")  # receptionist or screening
    created_at = Column(DateTime(timezone=True), default=_now)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    interview_context = Column(JSON_TYPE, default=dict)
    dimension_scores = Column(JSON_TYPE, nullable=True)
    eval_confidence = Column(Float, nullable=True)
    eval_reasoning = Column(Text, default="")
    candidate_summary = Column(JSON_TYPE, nullable=True)
    session_token = Column(String(36), default="", index=True)
    session_data = Column(JSON_TYPE, default=dict)

    appointments = relationship("Appointment", back_populates="call_session")
    messages = relationship("CallMessage", back_populates="call_session")


class Campaign(Base):
    __tablename__ = "chat_campaign"

    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200))
    job_description = Column(Text, default="")
    voice_id = Column(String(50), default="priya")
    delay_seconds = Column(Integer, default=30)
    status = Column(String(20), default="draft")
    total_uploaded = Column(Integer, default=0)
    valid_count = Column(Integer, default=0)
    invalid_count = Column(Integer, default=0)
    duplicate_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    candidates = relationship("CampaignCandidate", back_populates="campaign", lazy="select", cascade="all, delete-orphan")


class CampaignCandidate(Base):
    __tablename__ = "chat_campaigncandidate"

    PENDING = "pending"
    CALLING = "calling"
    COMPLETED = "completed"
    FAILED = "failed"

    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("chat_campaign.id", ondelete="CASCADE"))
    name = Column(String(200))
    phone = Column(String(20))
    status = Column(String(20), default="pending")
    call_sid = Column(String(100), default="")
    call_duration = Column(Integer, default=0)
    call_outcome = Column(String(50), default="")
    transcript = Column(JSON_TYPE, default=list)
    notes = Column(JSON_TYPE, default=dict)
    ai_summary = Column(Text, default="")
    interest_level = Column(String(30), default="")
    is_valid = Column(Boolean, default=True)
    is_duplicate = Column(Boolean, default=False)
    validation_error = Column(String(200), default="")
    created_at = Column(DateTime(timezone=True), default=_now)
    called_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    campaign = relationship("Campaign", back_populates="candidates")


class BusinessProfile(Base):
    __tablename__ = "business_profile"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_name = Column(String(200), default="Acme Corp")
    business_hours = Column(String(500), default="Mon-Fri 9:00 AM - 5:00 PM")
    address = Column(String(500), default="123 Innovation Way, Tech Suite 100")
    phone_number = Column(String(50), default="")
    voice_id = Column(String(50), default="priya")
    greeting_message = Column(Text, default="")
    services_and_faqs = Column(JSON_TYPE, default=dict)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class Appointment(Base):
    __tablename__ = "appointment"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_session_id = Column(Integer, ForeignKey("chat_callsession.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(200), nullable=False)
    customer_phone = Column(String(50), nullable=False)
    service_type = Column(String(200), default="General Consultation")
    appointment_time = Column(DateTime(timezone=True), nullable=False)
    notes = Column(Text, default="")
    status = Column(String(50), default="scheduled")  # scheduled, completed, cancelled
    created_at = Column(DateTime(timezone=True), default=_now)

    call_session = relationship("CallSession", back_populates="appointments")


class CallMessage(Base):
    __tablename__ = "call_message"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_session_id = Column(Integer, ForeignKey("chat_callsession.id", ondelete="SET NULL"), nullable=True)
    caller_name = Column(String(200), nullable=False)
    caller_phone = Column(String(50), default="")
    recipient = Column(String(200), default="Front Desk")
    message = Column(Text, nullable=False)
    urgency = Column(String(20), default="normal")  # normal, urgent
    status = Column(String(20), default="unread")  # unread, read, archived
    created_at = Column(DateTime(timezone=True), default=_now)

    call_session = relationship("CallSession", back_populates="messages")