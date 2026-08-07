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
    __tablename__ = "call_session"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Call Information
    call_sid = Column(String(100), default="", index=True)
    call_channel = Column(String(20), default="phone")
    call_status = Column(String(30), default="completed")
    call_type = Column(String(30), default="incoming")

    # Customer Information
    caller_name = Column(String(200), default="Customer")
    caller_phone = Column(String(20), default="", index=True)

    # Business Information
    business_name = Column(String(200), default="")
    business_phone = Column(String(50), default="")
    business_email = Column(String(200), default="")

    # Conversation
    transcript = Column(JSON_TYPE, default=list)
    summary = Column(JSON_TYPE, default=dict, nullable=True)
    notes = Column(JSON_TYPE, default=dict)

    # AI Analysis
    caller_intent = Column(String(100), default="")
    sentiment = Column(String(50), default="")
    call_outcome = Column(String(50), default="")
    intent_score = Column(Integer, nullable=True)

    # Appointment / Message Flags
    appointment_requested = Column(Boolean, default=False)
    message_taken = Column(Boolean, default=False)
    transferred_to_human = Column(Boolean, default=False)

    # Retry Support
    retry_count = Column(Integer, default=0)
    is_callback = Column(Boolean, default=False)

    # Session Data
    session_token = Column(String(64), default="", index=True)
    session_data = Column(JSON_TYPE, default=dict)

    # Time
    created_at = Column(DateTime(timezone=True), default=_now)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    appointments = relationship("Appointment",back_populates="call_session",cascade="all, delete-orphan",)

    messages = relationship("CallMessage", back_populates="call_session",cascade="all, delete-orphan",)


class BusinessProfile(Base):
    __tablename__ = "business_profile"

    id = Column(Integer, primary_key=True, autoincrement=True)

    company_name = Column(String(200), nullable=False)

    phone_number = Column(String(50), default="")
    email = Column(String(200), default="")
    website = Column(String(200), default="")

    address = Column(String(500), default="")
    business_hours = Column(String(500), default="")

    language = Column(String(50), default="indian_english")
    voice_id = Column(String(50), default="Priya")

    greeting_message = Column(Text, default="")
    services = Column(JSON_TYPE, default=list)
    faq = Column(JSON_TYPE, default=list)
    pricing_information = Column(Text, default="")
    escalation_rules = Column(JSON_TYPE, default=list)

    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column( DateTime(timezone=True),default=_now,onupdate=_now)


class Appointment(Base):
    __tablename__ = "appointment"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_session_id = Column(Integer, ForeignKey("call_session.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(200), nullable=False)
    customer_phone = Column(String(50),nullable=False,index=True)
    service_type = Column(String(200), default="General Consultation")
    appointment_time = Column(DateTime(timezone=True), nullable=False)
    notes = Column(Text, default="")
    status = Column(String(50), default="scheduled")  # scheduled, completed, cancelled
    created_at = Column(DateTime(timezone=True), default=_now)

    call_session = relationship(
        "CallSession",
        back_populates="appointments",
    )



class CallMessage(Base):
    __tablename__ = "call_message"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_session_id = Column(Integer, ForeignKey("call_session.id", ondelete="SET NULL"), nullable=True)
    caller_name = Column(String(200), nullable=False)
    caller_phone = Column(String(50), default="", index=True)
    recipient = Column(String(200), default="Front Desk")
    message = Column(Text, nullable=False)
    urgency = Column(String(20), default="normal")  # normal, urgent
    status = Column(String(20), default="unread")  # unread, read, archived
    created_at = Column(DateTime(timezone=True), default=_now)

    call_session = relationship(
        "CallSession",
        back_populates="messages",
    )