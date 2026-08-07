from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


# ============================================================
# Business Configuration
# ============================================================


@dataclass(slots=True)
class BusinessContext:
    """
    Business information configured by the business owner.
    """

    # Basic Information
    business_name: str = ""
    business_type: str = ""
    description: str = ""

    # Contact
    phone_number: str = ""
    email: str = ""
    website: str = ""

    # Address
    address: str = ""
    city: str = ""
    state: str = ""

    # Services
    services: list[str] = field(default_factory=list)
    products: list[str] = field(default_factory=list)

    # Pricing
    pricing_information: str = ""

    # Business Hours
    working_hours: str = ""
    holidays: list[str] = field(default_factory=list)

    # Appointment
    appointment_required: bool = False
    available_slots: list[str] = field(default_factory=list)

    # FAQ
    faq: list[dict[str, Any]] = field(default_factory=list)

    # AI Behaviour
    call_handling_rules: list[str] = field(default_factory=list)
    escalation_rules: list[str] = field(default_factory=list)

    # Original business profile
    raw_business_info: str = ""

    receptionist_status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Live Call Context
# ============================================================


@dataclass(slots=True)
class CallContext:
    """
    Stores the live customer call state.
    """

    call_id: str = ""

    customer_name: str = ""
    customer_phone: str = ""
    customer_email: str = ""

    source: str = "phone"
    language: str = "en"

    intent: str = ""
    customer_message: str = ""

    conversation_history: list[dict[str, Any]] = field(
        default_factory=list
    )

    interested_service: str = ""

    requirement_details: list[str] = field(
        default_factory=list
    )

    appointment_date: str | None = None
    appointment_time: str | None = None

    needs_human_agent: bool = False
    transfer_reason: str = ""

    call_status: str = "active"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Call Report
# ============================================================


@dataclass(slots=True)
class CallReport:
    """
    Final AI generated report after the call.
    """

    call_id: str = ""

    customer_name: str = ""
    customer_phone: str = ""

    intent: str = ""

    summary: str = ""

    key_points: list[str] = field(default_factory=list)

    customer_requirements: list[str] = field(
        default_factory=list
    )

    interested_service: str = ""

    lead_created: bool = False
    sales_stage: str = "new"

    estimated_value: float | None = None

    appointment_booked: bool = False

    appointment_details: dict[str, Any] = field(
        default_factory=dict
    )

    sentiment: str = "neutral"

    callback_required: bool = False
    followup_reason: str = ""

    escalated: bool = False
    escalation_reason: str = ""

    call_duration_seconds: int = 0

    report_status: str = "completed"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Appointment
# ============================================================


@dataclass(slots=True)
class Appointment:
    """
    Appointment booked during the conversation.
    """

    customer_name: str = ""
    phone: str = ""

    service: str = ""

    date: str = ""
    time: str = ""

    status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)