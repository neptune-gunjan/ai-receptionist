from datetime import datetime, timezone, time

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now():
    return datetime.now(timezone.utc)


JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class Base(DeclarativeBase):
    pass


# ==========================================================
# User
# ==========================================================

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(30),
        default="owner",
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    businesses = relationship(
        "BusinessUser",
        back_populates="user",
        cascade="all, delete-orphan",
    )



# ==========================================================
# Business
# ==========================================================

class Business(Base):
    __tablename__ = "businesses"
    
    id: Mapped[int] = mapped_column(primary_key=True,autoincrement=True,)

    name: Mapped[str] = mapped_column(String(200), nullable=False,)

    slug: Mapped[str] = mapped_column(
        String(200),
        unique=True,
        nullable=False,
        index=True,
    )

    phone: Mapped[str] = mapped_column(
        String(50),
        default="",
    )

    email: Mapped[str] = mapped_column(
        String(200),
        default="",
    )

    website: Mapped[str] = mapped_column(
        String(300),
        default="",
    )

    address: Mapped[str] = mapped_column(
        String(500),
        default="",
    )

    timezone: Mapped[str] = mapped_column(
        String(100),
        default="Asia/Kolkata",
    )

    industry: Mapped[str] = mapped_column(
        String(100),
        default="general",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        index=True,
    )

    greeting_message: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    default_language: Mapped[str] = mapped_column(
        String(20),
        default="en-IN",
    )

    supported_languages: Mapped[list] = mapped_column(
        JSON_TYPE,
        default=list,
    )

    ai_settings: Mapped[dict] = mapped_column(
        JSON_TYPE,
        default=dict,
    )

    escalation_rules: Mapped[list] = mapped_column(
        JSON_TYPE,
        default=list,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    users = relationship(
        "BusinessUser",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    hours = relationship(
        "BusinessHours",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    services = relationship(
        "Service",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    faqs = relationship(
        "FAQ",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    staff = relationship(
        "Staff",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    customers = relationship(
        "Customer",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    calls = relationship(
        "Call",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    leads = relationship(
        "Lead",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    appointments = relationship(
        "Appointment",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    messages = relationship(
        "Message",
        back_populates="business",
        cascade="all, delete-orphan",
    )

    ai_actions = relationship(
        "AIAction",
        back_populates="business",
        cascade="all, delete-orphan",
    )
    


# ==========================================================
# Business User
# ==========================================================

class BusinessUser(Base):
    __tablename__ = "business_users"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    role: Mapped[str] = mapped_column(
        String(30),
        default="staff",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="users",
    )

    user = relationship(
        "User",
        back_populates="businesses",
    )

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "user_id",
            name="uq_business_user",
        ),
    )
    



# ==========================================================
# Business Hours
# ==========================================================

class BusinessHours(Base):
    __tablename__ = "business_hours"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    day_of_week: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    is_open: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    open_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    close_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    business = relationship(
        "Business",
        back_populates="hours",
    )

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "day_of_week",
            name="uq_business_day",
        ),
    )



# ==========================================================
# Services
# ==========================================================

class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    duration_minutes: Mapped[int] = mapped_column(
        Integer,
        default=30,
    )

    price: Mapped[float | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="services",
    )

    appointments = relationship(
        "Appointment",
        back_populates="service",
    )


# ==========================================================
# FAQ
# ==========================================================

class FAQ(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    answer: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(100),
        default="general",
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="faqs",
    )



# ==========================================================
# Staff
# ==========================================================

class Staff(Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    phone: Mapped[str] = mapped_column(
        String(50),
        default="",
    )

    email: Mapped[str] = mapped_column(
        String(200),
        default="",
    )

    role: Mapped[str] = mapped_column(
        String(100),
        default="staff",
    )

    is_available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="staff",
    )

    appointments = relationship(
        "Appointment",
        back_populates="staff",
    )



# ==========================================================
# Customer
# ==========================================================

class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        default="",
    )

    phone: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        default="",
    )

    notes: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    source: Mapped[str] = mapped_column(
        String(50),
        default="phone",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="customers",
    )

    calls = relationship(
        "Call",
        back_populates="customer",
    )

    leads = relationship(
        "Lead",
        back_populates="customer",
    )

    appointments = relationship(
        "Appointment",
        back_populates="customer",
    )

    messages = relationship(
        "Message",
        back_populates="customer",
    )

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "phone",
            name="uq_customer_business_phone",
        ),
    )


# ==========================================================
# Call
# ==========================================================

class Call(Base):
    __tablename__ = "calls"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "customers.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    twilio_call_sid: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )

    direction: Mapped[str] = mapped_column(
        String(30),
        default="inbound",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="ringing",
        index=True,
    )

    caller_phone: Mapped[str] = mapped_column(
        String(50),
        default="",
        index=True,
    )

    called_phone: Mapped[str] = mapped_column(
        String(50),
        default="",
    )

    intent: Mapped[str] = mapped_column(
        String(100),
        default="",
        index=True,
    )

    outcome: Mapped[str] = mapped_column(
        String(100),
        default="",
    )

    lead_score: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    sentiment: Mapped[str] = mapped_column(
        String(50),
        default="",
    )

    summary: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    metadata_json: Mapped[dict] = mapped_column(
        JSON_TYPE,
        default=dict,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    answered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    duration_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="calls",
    )

    customer = relationship(
        "Customer",
        back_populates="calls",
    )

    transcripts = relationship(
        "CallTranscript",
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="CallTranscript.sequence",
    )

    leads = relationship(
        "Lead",
        back_populates="call",
    )

    ai_actions = relationship(
        "AIAction",
        back_populates="call",
        cascade="all, delete-orphan",
    )

    appointments = relationship(
        "Appointment",
        back_populates="call",
    )

    messages = relationship(
        "Message",
        back_populates="call",
    )



# ==========================================================
# Call Transcript
# ==========================================================

class CallTranscript(Base):
    __tablename__ = "call_transcripts"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    call_id: Mapped[int] = mapped_column(
        ForeignKey(
            "calls.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    speaker: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    language: Mapped[str] = mapped_column(
        String(20),
        default="en-IN",
    )

    confidence: Mapped[float | None] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )

    latency_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    call = relationship(
        "Call",
        back_populates="transcripts",
    )


# ==========================================================
# Lead
# ==========================================================

class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey(
            "customers.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    call_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "calls.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    intent: Mapped[str] = mapped_column(
        String(100),
        default="",
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="new",
        index=True,
    )

    priority: Mapped[str] = mapped_column(
        String(20),
        default="warm",
        index=True,
    )

    score: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    requirement: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    estimated_value: Mapped[float | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    source: Mapped[str] = mapped_column(
        String(50),
        default="phone",
    )

    next_action: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="leads",
    )

    customer = relationship(
        "Customer",
        back_populates="leads",
    )

    call = relationship(
        "Call",
        back_populates="leads",
    )

# ==========================================================
# Appointment
# ==========================================================

class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey(
            "customers.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    staff_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "staff.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    service_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "services.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    call_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "calls.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    end_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="confirmed",
        index=True,
    )

    source: Mapped[str] = mapped_column(
        String(50),
        default="phone",
    )

    notes: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    cancellation_reason: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="appointments",
    )

    customer = relationship(
        "Customer",
        back_populates="appointments",
    )

    staff = relationship(
        "Staff",
        back_populates="appointments",
    )

    service = relationship(
        "Service",
        back_populates="appointments",
    )

    call = relationship(
        "Call",
        back_populates="appointments",
    )

# ==========================================================
# Message
# ==========================================================

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey(
            "customers.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    call_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "calls.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    channel: Mapped[str] = mapped_column(
        String(30),
        default="phone",
    )

    direction: Mapped[str] = mapped_column(
        String(20),
        default="outbound",
    )

    message_type: Mapped[str] = mapped_column(
        String(50),
        default="general",
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        index=True,
    )

    external_message_id: Mapped[str] = mapped_column(
        String(255),
        default="",
        index=True,
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    business = relationship(
        "Business",
        back_populates="messages",
    )

    customer = relationship(
        "Customer",
        back_populates="messages",
    )

    call = relationship(
        "Call",
        back_populates="messages",
    )


# ==========================================================
# AI Action
# ==========================================================

class AIAction(Base):
    __tablename__ = "ai_actions"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    business_id: Mapped[int] = mapped_column(
        ForeignKey(
            "businesses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    call_id: Mapped[int] = mapped_column(
        ForeignKey(
            "calls.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    action_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    input_data: Mapped[dict] = mapped_column(
        JSON_TYPE,
        default=dict,
    )

    output_data: Mapped[dict] = mapped_column(
        JSON_TYPE,
        default=dict,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        index=True,
    )

    error: Mapped[str] = mapped_column(
        Text,
        default="",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    business = relationship(
        "Business",
        back_populates="ai_actions",
    )

    call = relationship(
        "Call",
        back_populates="ai_actions",
    )