from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# Phase 1
# Business Configuration Context
# Created by ReceptionistAgent
# ============================================================


@dataclass
class BusinessContext:
    """
    Stores business information used by AI receptionist.

    Created when business owner configures the AI receptionist.

    Example:

    Business:
        Shree Hanumant Traders

    Services:
        Cement
        Bricks
        Construction Material

    Working Hours:
        9 AM - 7 PM
    """

    # Basic information

    business_name: str = ""

    business_type: str = ""

    description: str = ""


    # Contact details

    phone_number: str = ""

    email: str = ""

    website: str = ""


    # Address

    address: str = ""

    city: str = ""

    state: str = ""



    # Services / Products

    services: list[str] = field(
        default_factory=list
    )


    products: list[str] = field(
        default_factory=list
    )



    # Pricing

    pricing_information: str = ""



    # Business timings

    working_hours: str = ""

    holidays: list[str] = field(
        default_factory=list
    )



    # Appointment support

    appointment_required: bool = False


    available_slots: list[str] = field(
        default_factory=list
    )



    # Frequently asked questions

    faq: list[dict] = field(
        default_factory=list
    )



    # AI behaviour rules

    call_handling_rules: list[str] = field(
        default_factory=list
    )


    escalation_rules: list[str] = field(
        default_factory=list
    )



    # Original business data

    raw_business_info: str = ""



    # Status

    receptionist_status: str = "pending"



    def to_dict(self) -> dict:

        return {

            "business_name": self.business_name,

            "business_type": self.business_type,

            "description": self.description,

            "phone_number": self.phone_number,

            "email": self.email,

            "website": self.website,

            "address": self.address,

            "city": self.city,

            "state": self.state,

            "services": self.services,

            "products": self.products,

            "pricing_information":
                self.pricing_information,

            "working_hours":
                self.working_hours,

            "holidays":
                self.holidays,

            "appointment_required":
                self.appointment_required,

            "available_slots":
                self.available_slots,

            "faq":
                self.faq,

            "call_handling_rules":
                self.call_handling_rules,

            "escalation_rules":
                self.escalation_rules,

            "receptionist_status":
                self.receptionist_status
        }



# ============================================================
# Phase 2
# Live Customer Call Context
# Used during AI voice conversation
# ============================================================


@dataclass
class CallContext:
    """
    Stores current customer conversation.

    Example:

    Customer:
        I want to know cement price

    AI:
        Collects requirement and customer details.
    """


    call_id: str = ""


    # Customer information

    customer_name: str = ""

    customer_phone: str = ""

    customer_email: str = ""



    # Call source

    source: str = "phone"
    # phone / whatsapp / website



    language: str = "en"



    # Customer intent

    intent: str = ""

    # enquiry
    # order
    # appointment
    # complaint
    # support
    # information



    customer_message: str = ""



    conversation_history: list[dict] = field(
        default_factory=list
    )



    # Product/service requirement

    interested_service: str = ""


    requirement_details: list[str] = field(
        default_factory=list
    )



    # Appointment details

    appointment_date: Optional[str] = None

    appointment_time: Optional[str] = None



    # Human transfer

    needs_human_agent: bool = False


    transfer_reason: str = ""



    # Call state

    call_status: str = "active"

    # active
    # completed
    # transferred
    # failed



    def to_dict(self) -> dict:

        return {

            "call_id": self.call_id,

            "customer_name":
                self.customer_name,

            "customer_phone":
                self.customer_phone,

            "customer_email":
                self.customer_email,

            "source":
                self.source,

            "language":
                self.language,

            "intent":
                self.intent,

            "conversation_history":
                self.conversation_history,

            "interested_service":
                self.interested_service,

            "requirement_details":
                self.requirement_details,

            "appointment_date":
                self.appointment_date,

            "appointment_time":
                self.appointment_time,

            "needs_human_agent":
                self.needs_human_agent,

            "transfer_reason":
                self.transfer_reason,

            "call_status":
                self.call_status
        }



# ============================================================
# Phase 3
# Call Analysis Report
# Created by CallAnalyzerAgent
# ============================================================


@dataclass
class CallReport:
    """
    Final analysis after customer call.

    Used for:
    - CRM
    - Follow-up
    - Sales tracking
    """


    call_id: str = ""


    customer_name: str = ""

    customer_phone: str = ""



    # Customer intent

    intent: str = ""



    # Conversation summary

    summary: str = ""


    key_points: list[str] = field(
        default_factory=list
    )



    customer_requirements: list[str] = field(
        default_factory=list
    )



    # Service interest

    interested_service: str = ""



    # Sales lead information

    lead_created: bool = False


    sales_stage: str = "new"

    # new
    # interested
    # follow_up
    # converted
    # lost



    estimated_value: Optional[float] = None



    # Appointment

    appointment_booked: bool = False


    appointment_details: dict = field(
        default_factory=dict
    )



    # Customer emotion

    sentiment: str = "neutral"

    # positive
    # neutral
    # negative



    # Follow up

    callback_required: bool = False


    followup_reason: str = ""



    # Human escalation

    escalated: bool = False


    escalation_reason: str = ""



    call_duration_seconds: int = 0



    report_status: str = "completed"



    def to_dict(self) -> dict:

        return {

            "call_id":
                self.call_id,

            "customer_name":
                self.customer_name,

            "customer_phone":
                self.customer_phone,

            "intent":
                self.intent,

            "summary":
                self.summary,

            "key_points":
                self.key_points,

            "customer_requirements":
                self.customer_requirements,

            "interested_service":
                self.interested_service,

            "lead_created":
                self.lead_created,

            "sales_stage":
                self.sales_stage,

            "estimated_value":
                self.estimated_value,

            "appointment_booked":
                self.appointment_booked,

            "appointment_details":
                self.appointment_details,

            "sentiment":
                self.sentiment,

            "callback_required":
                self.callback_required,

            "followup_reason":
                self.followup_reason,

            "escalated":
                self.escalated,

            "escalation_reason":
                self.escalation_reason,

            "call_duration_seconds":
                self.call_duration_seconds,

            "report_status":
                self.report_status
        }



# ============================================================
# Appointment Model
# ============================================================


@dataclass
class Appointment:

    customer_name: str = ""

    phone: str = ""

    service: str = ""

    date: str = ""

    time: str = ""

    status: str = "pending"

    # pending
    # confirmed
    # cancelled