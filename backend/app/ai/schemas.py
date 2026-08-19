from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


# ============================================================
# Business Context
# ============================================================

@dataclass(slots=True)
class BusinessContext:
    """
    Runtime context provided to the AI Front Desk.

    This is NOT the database Business model.
    It contains only the information required by the AI
    during a conversation.
    """

    # --------------------------------------------------------
    # Identity
    # --------------------------------------------------------

    business_id: int | None = None

    business_name: str = ""
    business_type: str = ""
    description: str = ""

    # --------------------------------------------------------
    # Contact
    # --------------------------------------------------------

    phone_number: str = ""
    email: str = ""
    website: str = ""

    # --------------------------------------------------------
    # Location
    # --------------------------------------------------------

    address: str = ""
    city: str = ""
    state: str = ""

    # --------------------------------------------------------
    # Business Hours
    # --------------------------------------------------------

    working_hours: dict[str, Any] = field(
        default_factory=dict
    )

    holidays: list[str] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Services
    # --------------------------------------------------------

    services: list[dict[str, Any]] = field(
        default_factory=list
    )

    # Example:
    #
    # [
    #     {
    #         "id": 1,
    #         "name": "Haircut",
    #         "description": "Professional haircut",
    #         "price": 500,
    #         "duration_minutes": 30
    #     }
    # ]

    # --------------------------------------------------------
    # Products
    # --------------------------------------------------------

    products: list[dict[str, Any]] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Staff
    # --------------------------------------------------------

    staff: list[dict[str, Any]] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # FAQs
    # --------------------------------------------------------

    faqs: list[dict[str, Any]] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Appointment Configuration
    # --------------------------------------------------------

    appointment_required: bool = False

    appointment_enabled: bool = True

    available_slots: list[dict[str, Any]] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # AI Behaviour
    # --------------------------------------------------------

    call_handling_rules: list[str] = field(
        default_factory=list
    )

    escalation_rules: list[str] = field(
        default_factory=list
    )

    greeting_message: str = ""

    # --------------------------------------------------------
    # AI Configuration
    # --------------------------------------------------------

    voice_id: str = "priya"

    language: str = "en"

    # --------------------------------------------------------
    # Raw configuration
    # --------------------------------------------------------

    raw_business_info: dict[str, Any] = field(
        default_factory=dict
    )

    receptionist_status: str = "active"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Conversation Message
# ============================================================

@dataclass(slots=True)
class ConversationMessage:
    """
    One message exchanged during a call.
    """

    role: str
    content: str

    timestamp: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Live Call Context
# ============================================================

@dataclass(slots=True)
class CallContext:
    """
    Runtime state of one customer conversation.

    This object lives during the call and is passed between
    AI Front Desk agents.
    """

    # --------------------------------------------------------
    # Call Identity
    # --------------------------------------------------------

    call_id: int | None = None

    twilio_call_sid: str = ""

    session_token: str = ""

    # --------------------------------------------------------
    # Business
    # --------------------------------------------------------

    business_id: int | None = None

    # --------------------------------------------------------
    # Customer
    # --------------------------------------------------------

    customer_id: int | None = None

    customer_name: str = ""

    customer_phone: str = ""

    customer_email: str = ""

    # --------------------------------------------------------
    # Call Source
    # --------------------------------------------------------

    source: str = "phone"

    language: str = "en"

    # --------------------------------------------------------
    # Conversation
    # --------------------------------------------------------

    current_message: str = ""

    conversation_history: list[dict[str, Any]] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Intent
    # --------------------------------------------------------

    intent: str = "unknown"

    intent_confidence: float = 0.0

    # Examples:
    #
    # faq
    # appointment
    # service_inquiry
    # pricing
    # location
    # business_hours
    # complaint
    # lead
    # message
    # human_transfer
    # unknown

    # --------------------------------------------------------
    # Customer Requirement
    # --------------------------------------------------------

    interested_service: str = ""

    interested_service_id: int | None = None

    requirement_details: list[str] = field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Appointment
    # --------------------------------------------------------

    appointment_requested: bool = False

    appointment_booked: bool = False

    appointment_id: int | None = None

    appointment_date: str | None = None

    appointment_time: str | None = None

    appointment_service: str = ""

    appointment_staff: str = ""

    appointment_notes: str = ""

    # --------------------------------------------------------
    # Lead
    # --------------------------------------------------------

    lead_created: bool = False

    lead_id: int | None = None

    lead_priority: str = "normal"

    sales_stage: str = "new"

    estimated_value: float | None = None

    # --------------------------------------------------------
    # Message Taking
    # --------------------------------------------------------

    message_requested: bool = False

    message_taken: bool = False

    message_recipient: str = ""

    message_text: str = ""

    message_urgency: str = "normal"

    # --------------------------------------------------------
    # Human Escalation
    # --------------------------------------------------------

    needs_human_agent: bool = False

    transfer_requested: bool = False

    transfer_reason: str = ""

    escalation_reason: str = ""

    # --------------------------------------------------------
    # Call State
    # --------------------------------------------------------

    call_status: str = "active"

    call_started_at: str | None = None

    call_ended_at: str | None = None

    # --------------------------------------------------------
    # Metadata
    # --------------------------------------------------------

    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    def add_message(
        self,
        role: str,
        content: str,
        timestamp: str | None = None,
    ) -> None:

        self.conversation_history.append(
            {
                "role": role,
                "content": content,
                "timestamp": timestamp,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# AI Action
# ============================================================

@dataclass(slots=True)
class AIAction:
    """
    Action decided/executed by the AI Front Desk.

    Examples:
        answer_faq
        create_customer
        book_appointment
        create_lead
        take_message
        transfer_call
    """

    action_type: str

    status: str = "pending"

    call_id: int | None = None

    business_id: int | None = None

    customer_id: int | None = None

    appointment_id: int | None = None

    lead_id: int | None = None

    message_id: int | None = None

    input_data: dict[str, Any] = field(
        default_factory=dict
    )

    output_data: dict[str, Any] = field(
        default_factory=dict
    )

    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Appointment
# ============================================================

@dataclass(slots=True)
class Appointment:
    """
    Appointment requested or booked by the AI Front Desk.
    """

    customer_name: str = ""

    customer_phone: str = ""

    customer_email: str = ""

    service_id: int | None = None

    service: str = ""

    staff_id: int | None = None

    staff: str = ""

    date: str = ""

    time: str = ""

    duration_minutes: int | None = None

    notes: str = ""

    status: str = "pending"

    call_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Lead
# ============================================================

@dataclass(slots=True)
class Lead:
    """
    Sales lead identified during a call.
    """

    customer_name: str = ""

    customer_phone: str = ""

    customer_email: str = ""

    intent: str = ""

    interested_service: str = ""

    requirement: str = ""

    priority: str = "normal"

    sales_stage: str = "new"

    estimated_value: float | None = None

    notes: str = ""

    call_id: int | None = None

    customer_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Message
# ============================================================

@dataclass(slots=True)
class Message:
    """
    Message taken by AI Front Desk when the requested person
    is unavailable.
    """

    caller_name: str = ""

    caller_phone: str = ""

    recipient: str = "Front Desk"

    message: str = ""

    urgency: str = "normal"

    call_id: int | None = None

    customer_id: int | None = None

    status: str = "unread"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ============================================================
# Call Report
# ============================================================

@dataclass(slots=True)
class CallReport:
    """
    Final structured report generated after a call.

    This report is generated AFTER the call ends.
    It is analysis only. It does not perform business actions.
    """

    # ========================================================
    # CALL
    # ========================================================

    call_id: int | None = None

    twilio_call_sid: str = ""

    call_duration_seconds: int = 0

    call_status: str = "completed"

    analyzed_at: str | None = None

    model_used: str = ""

    # ========================================================
    # CUSTOMER
    # ========================================================

    customer_id: int | None = None

    customer_name: str = ""

    customer_phone: str = ""

    customer_email: str = ""

    # ========================================================
    # INTENT
    # ========================================================

    intent: str = "general_information"

    intent_confidence: float = 0.0

    # ========================================================
    # CONVERSATION QUALITY
    # ========================================================

    summary: str = ""

    key_points: list[str] = field(
        default_factory=list
    )

    customer_requirements: list[str] = field(
        default_factory=list
    )

    sentiment: str = "neutral"

    customer_satisfaction: int | None = None

    # ========================================================
    # ANALYSIS CONFIDENCE
    # ========================================================

    analysis_confidence: float = 0.0

    confidence_reason: str = ""

    # ========================================================
    # SERVICE
    # ========================================================

    interested_service: str = ""

    interested_service_id: int | None = None

    # ========================================================
    # APPOINTMENT
    # ========================================================

    appointment_requested: bool = False

    appointment_booked: bool = False

    appointment_id: int | None = None

    appointment_details: dict[str, Any] = field(
        default_factory=dict
    )

    # ========================================================
    # LEAD
    # ========================================================

    lead_created: bool = False

    lead_id: int | None = None

    sales_stage: str = "new"

    estimated_value: float | None = None

    # ========================================================
    # FOLLOW-UP
    # ========================================================

    requires_followup: bool = False

    callback_required: bool = False

    followup_reason: str = ""

    assigned_team: str = ""

    priority: str = "low"

    # ========================================================
    # MESSAGE
    # ========================================================

    message_taken: bool = False

    message_id: int | None = None

    # ========================================================
    # ESCALATION
    # ========================================================

    escalated: bool = False

    requires_human_agent: bool = False

    transfer_requested: bool = False

    escalation_reason: str = ""

    # ========================================================
    # ACTIONS
    # ========================================================

    actions: list[dict[str, Any]] = field(
        default_factory=list
    )

    # ========================================================
    # TRANSCRIPT
    # ========================================================

    transcript: list[dict[str, Any]] = field(
        default_factory=list
    )

    # ========================================================
    # QUALITY / FALLBACK
    # ========================================================

    manual_review_required: bool = False

    report_status: str = "completed"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)