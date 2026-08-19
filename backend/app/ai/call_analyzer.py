from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

from google import genai
from google.genai import errors, types

from .base import BaseAgent
from .schemas import (
    BusinessContext,
    CallContext,
    CallReport,
)

logger = logging.getLogger(__name__)


MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash",
)


# ============================================================
# ALLOWED VALUES
# ============================================================

ALLOWED_INTENTS = {
    "service_enquiry",
    "pricing_question",
    "appointment_booking",
    "order_request",
    "complaint",
    "technical_support",
    "cancellation_request",
    "feedback",
    "general_information",
    "human_agent_request",
}

ALLOWED_SENTIMENTS = {
    "positive",
    "neutral",
    "negative",
}

ALLOWED_SALES_STAGES = {
    "new",
    "qualified",
    "interested",
    "appointment_booked",
    "converted",
    "lost",
}

ALLOWED_PRIORITIES = {
    "low",
    "medium",
    "high",
}


# ============================================================
# PROMPT
# ============================================================

CALL_ANALYSIS_PROMPT = """
You are the Call Analysis Agent for an AI Front Desk.

The customer call has already ended.

Your ONLY responsibility is to analyze the completed call.

You are NOT the receptionist.

You must NOT continue the conversation.

You must NOT generate customer messages.

You must NOT perform business actions.

You must NOT book appointments.

You must NOT create leads.

You must ONLY analyze the information available in:

1. The actual conversation transcript.
2. The live CallContext.
3. BusinessContext when provided.

IMPORTANT:

The transcript is the primary source of truth.

Never invent information.

Never assume information that is not present.

Never convert a customer request into a completed business action.

Return ONLY valid JSON.

Required JSON structure:

{
    "customer_name": "",
    "intent": "general_information",
    "intent_confidence": 0.0,

    "summary": "",
    "key_points": [],
    "customer_requirements": [],

    "sentiment": "neutral",
    "customer_satisfaction": null,

    "analysis_confidence": 0.0,
    "confidence_reason": "",

    "interested_service": "",

    "appointment_requested": false,
    "appointment_booked": false,
    "appointment_details": {},

    "lead_created": false,
    "sales_stage": "new",
    "estimated_value": null,

    "requires_followup": false,
    "callback_required": false,
    "followup_reason": "",
    "assigned_team": "",
    "priority": "low",

    "message_taken": false,

    "escalated": false,
    "requires_human_agent": false,
    "transfer_requested": false,
    "escalation_reason": ""
}


============================================================
INTENT RULES
============================================================

Allowed intents:

- service_enquiry
- pricing_question
- appointment_booking
- order_request
- complaint
- technical_support
- cancellation_request
- feedback
- general_information
- human_agent_request

If the intent cannot be confidently determined:

intent = "general_information"


============================================================
APPOINTMENT RULES
============================================================

appointment_requested = true when the customer asks for
an appointment, booking, consultation, meeting, etc.

appointment_booked = true ONLY when the conversation confirms
that the appointment was actually booked.

Examples:

Customer:
"I want an appointment tomorrow."

Result:

appointment_requested = true
appointment_booked = false

Customer:
"I want an appointment tomorrow."

Receptionist:
"Your appointment is confirmed for tomorrow at 2 PM."

Result:

appointment_requested = true
appointment_booked = true

Never assume availability.

Never treat a request as a booking.


============================================================
LEAD RULES
============================================================

lead_created = true only when there is enough genuine business
interest to represent a potential lead.

Do not create a lead simply because the customer called.

Do not invent lead information.


============================================================
MONEY RULES
============================================================

estimated_value must be null unless an actual monetary amount,
budget, price or value appears in the conversation or context.

Never estimate a price yourself.


============================================================
SENTIMENT
============================================================

Allowed values:

positive
neutral
negative


============================================================
SALES STAGE
============================================================

Allowed values:

new
qualified
interested
appointment_booked
converted
lost


============================================================
SATISFACTION
============================================================

customer_satisfaction must be:

1-10 when there is enough evidence.

Otherwise:

null

Do not guess satisfaction.


============================================================
FOLLOW-UP
============================================================

requires_followup = true when business action is required
after the call.

Examples:

- customer requested callback
- customer requested information to be sent
- human follow-up is required
- unresolved issue
- appointment request needs processing
- message needs to reach staff


============================================================
ESCALATION
============================================================

requires_human_agent = true when:

- customer explicitly asks for a human
- serious complaint requires staff
- issue cannot be handled by AI
- business rules require human intervention
- call was transferred/escalated


============================================================
MISSING INFORMATION
============================================================

If information is unavailable:

string -> ""
list -> []
object -> {}
number -> null
boolean -> false


============================================================
IMPORTANT
============================================================

Never invent:

- customer name
- phone
- email
- service
- appointment
- availability
- price
- order
- address
- complaint details

Return JSON only.
"""


class CallAnalyzerAgent(BaseAgent):

    name = "call_analyzer"

    timeout_seconds = 15

    max_retries = 2

    def __init__(
        self,
        gemini_client: genai.Client | None = None,
    ) -> None:

        super().__init__()

        if gemini_client is not None:

            self.gemini = gemini_client

        else:

            api_key = os.getenv(
                "GEMINI_API_KEY",
                "",
            ).strip()

            if not api_key:
                raise RuntimeError(
                    "GEMINI_API_KEY is missing."
                )

            self.gemini = genai.Client(
                api_key=api_key
            )

    # ========================================================
    # EXECUTE
    # ========================================================

    async def _execute(
        self,
        transcript: list[dict[str, Any]],
        call_context: CallContext | None = None,
        business_context: BusinessContext | None = None,
    ) -> CallReport:

        # ----------------------------------------------------
        # EMPTY TRANSCRIPT
        # ----------------------------------------------------

        if not transcript:

            logger.warning(
                "[CallAnalyzer] Empty transcript."
            )

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason="No transcript available.",
            )

        # ----------------------------------------------------
        # FORMAT TRANSCRIPT
        # ----------------------------------------------------

        formatted_transcript = (
            self.format_transcript(transcript)
        )

        if not formatted_transcript:

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason=(
                    "Transcript could not be formatted."
                ),
            )

        logger.info(
            "[CallAnalyzer] Analyzing %d turns.",
            len(transcript),
        )

        # ----------------------------------------------------
        # BUSINESS CONTEXT
        # ----------------------------------------------------

        business_text = (
            self.format_business_context(
                business_context
            )
        )

        # ----------------------------------------------------
        # CALL CONTEXT
        # ----------------------------------------------------

        call_context_text = (
            self.format_call_context(
                call_context
            )
        )

        # ----------------------------------------------------
        # PROMPT
        # ----------------------------------------------------

        prompt = f"""
{CALL_ANALYSIS_PROMPT}

============================================================
BUSINESS CONTEXT
============================================================

{business_text}

============================================================
LIVE CALL CONTEXT
============================================================

{call_context_text}

============================================================
ACTUAL CONVERSATION
============================================================

{formatted_transcript}

============================================================
FINAL ANALYSIS
============================================================

Analyze only the information above.

Return ONLY JSON.
"""

        logger.debug(
            "[CallAnalyzer] Analysis prompt:\n%s",
            prompt,
        )

        # ----------------------------------------------------
        # GEMINI
        # ----------------------------------------------------

        try:

            response = (
                await self.gemini.aio.models.generate_content(
                    model=MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0,
                        response_mime_type="application/json",
                        max_output_tokens=2048,
                    ),
                )
            )

        except errors.ClientError as exc:

            status_code = getattr(
                exc,
                "code",
                None,
            )

            logger.error(
                "[CallAnalyzer] Gemini ClientError "
                "status=%s error=%s",
                status_code,
                exc,
            )

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason=(
                    f"Gemini API error: {status_code}"
                ),
            )

        except Exception as exc:

            logger.exception(
                "[CallAnalyzer] Gemini request failed."
            )

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason="Gemini analysis failed.",
            )

        # ----------------------------------------------------
        # RESPONSE
        # ----------------------------------------------------

        response_text = getattr(
            response,
            "text",
            "",
        )

        if not response_text:

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason=(
                    "Gemini returned empty response."
                ),
            )

        # ----------------------------------------------------
        # PARSE
        # ----------------------------------------------------

        data = self.parse_json(
            response_text
        )

        if not data:

            return self._fallback(
                transcript=transcript,
                call_context=call_context,
                reason=(
                    "Gemini returned invalid JSON."
                ),
            )

        # ----------------------------------------------------
        # NORMALIZE
        # ----------------------------------------------------

        data = self._normalize_report_data(
            data
        )

        # ----------------------------------------------------
        # SAFETY
        # ----------------------------------------------------

        data = self._apply_safety_rules(
            data=data,
            call_context=call_context,
            transcript=transcript,
        )

        # ----------------------------------------------------
        # REPORT
        # ----------------------------------------------------

        report = CallReport(
            call_id=(
                call_context.call_id
                if call_context
                else None
            ),

            twilio_call_sid=(
                call_context.twilio_call_sid
                if call_context
                else ""
            ),

            customer_id=(
                call_context.customer_id
                if call_context
                else None
            ),

            customer_name=data["customer_name"],

            customer_phone=(
                call_context.customer_phone
                if call_context
                else ""
            ),

            customer_email=(
                call_context.customer_email
                if call_context
                else ""
            ),

            intent=data["intent"],

            intent_confidence=(
                data["intent_confidence"]
            ),

            summary=data["summary"],

            key_points=data["key_points"],

            customer_requirements=(
                data["customer_requirements"]
            ),

            sentiment=data["sentiment"],

            customer_satisfaction=(
                data["customer_satisfaction"]
            ),

            analysis_confidence=(
                data["analysis_confidence"]
            ),

            confidence_reason=(
                data["confidence_reason"]
            ),

            interested_service=(
                data["interested_service"]
            ),

            appointment_requested=(
                data["appointment_requested"]
            ),

            appointment_booked=(
                data["appointment_booked"]
            ),

            appointment_details=(
                data["appointment_details"]
            ),

            lead_created=data["lead_created"],

            sales_stage=data["sales_stage"],

            estimated_value=data["estimated_value"],

            requires_followup=(
                data["requires_followup"]
            ),

            callback_required=(
                data["callback_required"]
            ),

            followup_reason=(
                data["followup_reason"]
            ),

            assigned_team=data["assigned_team"],

            priority=data["priority"],

            message_taken=data["message_taken"],

            escalated=data["escalated"],

            requires_human_agent=(
                data["requires_human_agent"]
            ),

            transfer_requested=(
                data["transfer_requested"]
            ),

            escalation_reason=(
                data["escalation_reason"]
            ),

            transcript=transcript,

            analyzed_at=datetime.now(
                timezone.utc
            ).isoformat(),

            model_used=MODEL,

            manual_review_required=False,

            report_status="completed",
        )

        logger.info(
            "[CallAnalyzer] Completed | "
            "call_id=%s intent=%s "
            "appointment=%s lead=%s "
            "confidence=%.2f",
            report.call_id,
            report.intent,
            report.appointment_booked,
            report.lead_created,
            report.analysis_confidence,
        )

        return report

    # ========================================================
    # BUSINESS CONTEXT
    # ========================================================

    @staticmethod
    def format_business_context(
        business: BusinessContext | None,
    ) -> str:

        if business is None:

            return "Business context unavailable."

        services = "\n".join(
            (
                f"- {item.get('name', '')}: "
                f"{item.get('description', '')}"
                for item in business.services
                if isinstance(item, dict)
            )
        )

        faqs = "\n".join(
            (
                f"Q: {item.get('question', '')}\n"
                f"A: {item.get('answer', '')}"
                for item in business.faqs
                if isinstance(item, dict)
            )
        )

        return f"""
Business:
{business.business_name}

Business Type:
{business.business_type}

Description:
{business.description}

Phone:
{business.phone_number}

Email:
{business.email}

Address:
{business.address}

City:
{business.city}

State:
{business.state}

Working Hours:
{business.working_hours}

Services:
{services or "None provided"}

Products:
{business.products}

FAQs:
{faqs or "None provided"}

Appointment Enabled:
{business.appointment_enabled}

Appointment Required:
{business.appointment_required}

Call Handling Rules:
{business.call_handling_rules}

Escalation Rules:
{business.escalation_rules}
""".strip()

    # ========================================================
    # CALL CONTEXT
    # ========================================================

    @staticmethod
    def format_call_context(
        context: CallContext | None,
    ) -> str:

        if context is None:

            return "Call context unavailable."

        return f"""
Call ID:
{context.call_id}

Twilio Call SID:
{context.twilio_call_sid}

Customer ID:
{context.customer_id}

Customer Name:
{context.customer_name}

Customer Phone:
{context.customer_phone}

Customer Email:
{context.customer_email}

Language:
{context.language}

Current Intent:
{context.intent}

Intent Confidence:
{context.intent_confidence}

Interested Service:
{context.interested_service}

Requirements:
{context.requirement_details}

Appointment Requested:
{context.appointment_requested}

Appointment Booked:
{context.appointment_booked}

Appointment ID:
{context.appointment_id}

Appointment Date:
{context.appointment_date}

Appointment Time:
{context.appointment_time}

Appointment Service:
{context.appointment_service}

Appointment Staff:
{context.appointment_staff}

Lead Created:
{context.lead_created}

Lead Priority:
{context.lead_priority}

Sales Stage:
{context.sales_stage}

Estimated Value:
{context.estimated_value}

Message Requested:
{context.message_requested}

Message Taken:
{context.message_taken}

Message Recipient:
{context.message_recipient}

Message:
{context.message_text}

Message Urgency:
{context.message_urgency}

Human Agent Required:
{context.needs_human_agent}

Transfer Requested:
{context.transfer_requested}

Transfer Reason:
{context.transfer_reason}

Escalation Reason:
{context.escalation_reason}
""".strip()

    # ========================================================
    # TRANSCRIPT FORMATTER
    # ========================================================

    @staticmethod
    def format_transcript(
        transcript: list[dict[str, Any]],
    ) -> str:

        lines: list[str] = []

        for item in transcript:

            if isinstance(item, str):

                text = item.strip()

                if text:

                    lines.append(
                        f"Customer: {text}"
                    )

                continue

            if not isinstance(item, dict):
                continue

            role = str(
                item.get("role") or ""
            ).strip().lower()

            content = str(
                item.get("content")
                or item.get("text")
                or ""
            ).strip()

            if not content:
                continue

            if role in {
                "user",
                "caller",
                "customer",
            }:

                speaker = "Customer"

            elif role in {
                "assistant",
                "ai",
                "receptionist",
            }:

                speaker = "AI Receptionist"

            else:

                # Do not allow unknown/system content
                # to become customer statements.
                logger.warning(
                    "[CallAnalyzer] Ignoring role=%s",
                    role,
                )

                continue

            lines.append(
                f"{speaker}: {content}"
            )

        return "\n".join(lines)

    # ========================================================
    # JSON PARSER
    # ========================================================

    @staticmethod
    def parse_json(
        text: str,
    ) -> dict[str, Any]:

        if not text:
            return {}

        cleaned = text.strip()

        cleaned = re.sub(
            r"```(?:json)?",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        cleaned = cleaned.replace(
            "```",
            "",
        ).strip()

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end == -1:

            logger.error(
                "[CallAnalyzer] No JSON object found."
            )

            return {}

        json_text = cleaned[
            start:end + 1
        ]

        try:

            data = json.loads(
                json_text
            )

        except json.JSONDecodeError:

            logger.exception(
                "[CallAnalyzer] Invalid Gemini JSON."
            )

            return {}

        if not isinstance(data, dict):

            return {}

        return data

    # ========================================================
    # NORMALIZATION
    # ========================================================

    @staticmethod
    def _normalize_report_data(
        data: dict[str, Any],
    ) -> dict[str, Any]:

        def string_value(
            key: str,
            default: str = "",
        ) -> str:

            value = data.get(
                key,
                default,
            )

            if value is None:
                return default

            return str(value).strip()

        def bool_value(
            key: str,
            default: bool = False,
        ) -> bool:

            value = data.get(
                key,
                default,
            )

            if isinstance(value, bool):
                return value

            if isinstance(value, str):

                return (
                    value.strip().lower()
                    in {
                        "true",
                        "yes",
                        "1",
                    }
                )

            if isinstance(value, (int, float)):
                return bool(value)

            return default

        def list_value(
            key: str,
        ) -> list[str]:

            value = data.get(
                key,
                [],
            )

            if not isinstance(value, list):
                return []

            return [
                str(item).strip()
                for item in value
                if str(item).strip()
            ]

        def dict_value(
            key: str,
        ) -> dict[str, Any]:

            value = data.get(
                key,
                {},
            )

            if not isinstance(value, dict):
                return {}

            return value

        # ----------------------------------------------------
        # INTENT
        # ----------------------------------------------------

        intent = string_value(
            "intent",
            "general_information",
        ).lower()

        if intent not in ALLOWED_INTENTS:

            intent = "general_information"

        # ----------------------------------------------------
        # SENTIMENT
        # ----------------------------------------------------

        sentiment = string_value(
            "sentiment",
            "neutral",
        ).lower()

        if sentiment not in ALLOWED_SENTIMENTS:

            sentiment = "neutral"

        # ----------------------------------------------------
        # SALES STAGE
        # ----------------------------------------------------

        sales_stage = string_value(
            "sales_stage",
            "new",
        ).lower()

        if sales_stage not in ALLOWED_SALES_STAGES:

            sales_stage = "new"

        # ----------------------------------------------------
        # PRIORITY
        # ----------------------------------------------------

        priority = string_value(
            "priority",
            "low",
        ).lower()

        if priority not in ALLOWED_PRIORITIES:

            priority = "low"

        # ----------------------------------------------------
        # CONFIDENCE
        # ----------------------------------------------------

        try:

            intent_confidence = float(
                data.get(
                    "intent_confidence",
                    0.0,
                )
            )

        except (
            TypeError,
            ValueError,
        ):

            intent_confidence = 0.0

        intent_confidence = max(
            0.0,
            min(
                1.0,
                intent_confidence,
            ),
        )

        try:

            analysis_confidence = float(
                data.get(
                    "analysis_confidence",
                    0.0,
                )
            )

        except (
            TypeError,
            ValueError,
        ):

            analysis_confidence = 0.0

        analysis_confidence = max(
            0.0,
            min(
                1.0,
                analysis_confidence,
            ),
        )

        # ----------------------------------------------------
        # SATISFACTION
        # ----------------------------------------------------

        satisfaction = data.get(
            "customer_satisfaction"
        )

        if satisfaction is not None:

            try:

                satisfaction = int(
                    satisfaction
                )

                satisfaction = max(
                    1,
                    min(
                        10,
                        satisfaction,
                    ),
                )

            except (
                TypeError,
                ValueError,
            ):

                satisfaction = None

        # ----------------------------------------------------
        # ESTIMATED VALUE
        # ----------------------------------------------------

        estimated_value = data.get(
            "estimated_value"
        )

        if estimated_value in {
            "",
            "null",
            "None",
        }:

            estimated_value = None

        elif estimated_value is not None:

            try:

                estimated_value = float(
                    estimated_value
                )

            except (
                TypeError,
                ValueError,
            ):

                estimated_value = None

        # ----------------------------------------------------
        # APPOINTMENT
        # ----------------------------------------------------

        appointment_booked = bool_value(
            "appointment_booked"
        )

        appointment_requested = bool_value(
            "appointment_requested"
        )

        appointment_details = (
            dict_value(
                "appointment_details"
            )
            if appointment_booked
            else {}
        )

        return {

            "customer_name": string_value(
                "customer_name"
            ),

            "intent": intent,

            "intent_confidence": (
                intent_confidence
            ),

            "summary": string_value(
                "summary"
            ),

            "key_points": list_value(
                "key_points"
            ),

            "customer_requirements": (
                list_value(
                    "customer_requirements"
                )
            ),

            "sentiment": sentiment,

            "customer_satisfaction": (
                satisfaction
            ),

            "analysis_confidence": (
                analysis_confidence
            ),

            "confidence_reason": string_value(
                "confidence_reason"
            ),

            "interested_service": (
                string_value(
                    "interested_service"
                )
            ),

            "appointment_requested": (
                appointment_requested
            ),

            "appointment_booked": (
                appointment_booked
            ),

            "appointment_details": (
                appointment_details
            ),

            "lead_created": bool_value(
                "lead_created"
            ),

            "sales_stage": sales_stage,

            "estimated_value": (
                estimated_value
            ),

            "requires_followup": bool_value(
                "requires_followup"
            ),

            "callback_required": bool_value(
                "callback_required"
            ),

            "followup_reason": string_value(
                "followup_reason"
            ),

            "assigned_team": string_value(
                "assigned_team"
            ),

            "priority": priority,

            "message_taken": bool_value(
                "message_taken"
            ),

            "escalated": bool_value(
                "escalated"
            ),

            "requires_human_agent": (
                bool_value(
                    "requires_human_agent"
                )
            ),

            "transfer_requested": (
                bool_value(
                    "transfer_requested"
                )
            ),

            "escalation_reason": (
                string_value(
                    "escalation_reason"
                )
            ),
        }

    # ========================================================
    # SAFETY RULES
    # ========================================================

    @staticmethod
    def _apply_safety_rules(
        *,
        data: dict[str, Any],
        call_context: CallContext | None,
        transcript: list[dict[str, Any]],
    ) -> dict[str, Any]:

        # ----------------------------------------------------
        # UNKNOWN INTENT
        # ----------------------------------------------------

        if not data["intent"]:

            data["intent"] = (
                "general_information"
            )

        # ----------------------------------------------------
        # SHORT CALL
        # ----------------------------------------------------

        if len(transcript) <= 2:

            data["analysis_confidence"] = min(
                data["analysis_confidence"],
                0.5,
            )

            if data["confidence_reason"]:

                data["confidence_reason"] += (
                    " Short conversation."
                )

            else:

                data["confidence_reason"] = (
                    "Short conversation."
                )

        # ----------------------------------------------------
        # LIVE CONTEXT OVERRIDES
        # ----------------------------------------------------

        if call_context:

            # If live system confirmed booking,
            # preserve it.
            if call_context.appointment_booked:

                data["appointment_booked"] = True

                data["appointment_requested"] = True

                data["sales_stage"] = (
                    "appointment_booked"
                )

            # Appointment was requested during call.
            elif call_context.appointment_requested:

                data["appointment_requested"] = True

            # Human escalation from live call.
            if call_context.needs_human_agent:

                data["requires_human_agent"] = True

                data["escalated"] = True

                if not data["escalation_reason"]:

                    data["escalation_reason"] = (
                        call_context.transfer_reason
                        or call_context.escalation_reason
                    )

            # Transfer explicitly requested.
            if call_context.transfer_requested:

                data["transfer_requested"] = True

            # Preserve service collected by receptionist.
            if (
                not data["interested_service"]
                and call_context.interested_service
            ):

                data["interested_service"] = (
                    call_context.interested_service
                )

            # Preserve requirements.
            if not data["customer_requirements"]:

                data["customer_requirements"] = list(
                    call_context.requirement_details
                )

            # Preserve customer name if known.
            if (
                not data["customer_name"]
                and call_context.customer_name
            ):

                data["customer_name"] = (
                    call_context.customer_name
                )

            # Preserve lead state.
            if call_context.lead_created:

                data["lead_created"] = True

            if call_context.sales_stage:

                if (
                    call_context.sales_stage
                    in ALLOWED_SALES_STAGES
                ):

                    data["sales_stage"] = (
                        call_context.sales_stage
                    )

        # ----------------------------------------------------
        # APPOINTMENT SAFETY
        # ----------------------------------------------------

        if not data["appointment_booked"]:

            data["appointment_details"] = {}

            if data["sales_stage"] == (
                "appointment_booked"
            ):

                data["sales_stage"] = "interested"

        # ----------------------------------------------------
        # ESCALATION -> FOLLOW-UP
        # ----------------------------------------------------

        if data["requires_human_agent"]:

            data["escalated"] = True

            data["requires_followup"] = True

            if not data["assigned_team"]:

                data["assigned_team"] = "support"

            if data["priority"] == "low":

                data["priority"] = "high"

        # ----------------------------------------------------
        # CALLBACK
        # ----------------------------------------------------

        if data["callback_required"]:

            data["requires_followup"] = True

        return data

    # ========================================================
    # FALLBACK
    # ========================================================

    def _fallback(
        self,
        *,
        transcript: list[dict[str, Any]] | None = None,
        call_context: CallContext | None = None,
        reason: str = "Call analysis failed.",
        **kwargs: Any,
    ) -> CallReport:

        logger.warning(
            "[CallAnalyzer] Fallback used: %s",
            reason,
        )

        transcript = transcript or []

        customer_name = ""

        customer_phone = ""

        customer_email = ""

        call_id = None

        twilio_call_sid = ""

        intent = "general_information"

        interested_service = ""

        requirements: list[str] = []

        escalated = False

        escalation_reason = ""

        callback_required = False

        appointment_requested = False

        appointment_booked = False

        lead_created = False

        sales_stage = "new"

        # ----------------------------------------------------
        # Preserve CallContext
        # ----------------------------------------------------

        if call_context:

            call_id = call_context.call_id

            twilio_call_sid = (
                call_context.twilio_call_sid
            )

            customer_name = (
                call_context.customer_name
            )

            customer_phone = (
                call_context.customer_phone
            )

            customer_email = (
                call_context.customer_email
            )

            if call_context.intent:

                if (
                    call_context.intent
                    in ALLOWED_INTENTS
                ):

                    intent = (
                        call_context.intent
                    )

            interested_service = (
                call_context.interested_service
            )

            requirements = list(
                call_context.requirement_details
            )

            appointment_requested = (
                call_context.appointment_requested
            )

            appointment_booked = (
                call_context.appointment_booked
            )

            lead_created = (
                call_context.lead_created
            )

            if (
                call_context.sales_stage
                in ALLOWED_SALES_STAGES
            ):

                sales_stage = (
                    call_context.sales_stage
                )

            escalated = (
                call_context.needs_human_agent
            )

            callback_required = (
                call_context.needs_human_agent
            )

            escalation_reason = (
                call_context.transfer_reason
                or call_context.escalation_reason
            )

        # ----------------------------------------------------
        # Fallback report
        # ----------------------------------------------------

        return CallReport(

            call_id=call_id,

            twilio_call_sid=twilio_call_sid,

            call_duration_seconds=0,

            call_status="completed",

            analyzed_at=datetime.now(
                timezone.utc
            ).isoformat(),

            model_used=MODEL,

            customer_name=customer_name,

            customer_phone=customer_phone,

            customer_email=customer_email,

            intent=intent,

            intent_confidence=0.0,

            summary=reason,

            key_points=[],

            customer_requirements=requirements,

            sentiment="neutral",

            customer_satisfaction=None,

            analysis_confidence=0.0,

            confidence_reason=reason,

            interested_service=(
                interested_service
            ),

            appointment_requested=(
                appointment_requested
            ),

            appointment_booked=(
                appointment_booked
            ),

            appointment_details=(
                {}
            ),

            lead_created=lead_created,

            sales_stage=sales_stage,

            estimated_value=None,

            requires_followup=(
                escalated
                or callback_required
            ),

            callback_required=(
                callback_required
            ),

            followup_reason=(
                escalation_reason
            ),

            assigned_team=(
                "support"
                if escalated
                else ""
            ),

            priority=(
                "high"
                if escalated
                else "low"
            ),

            message_taken=(
                call_context.message_taken
                if call_context
                else False
            ),

            escalated=escalated,

            requires_human_agent=(
                escalated
            ),

            transfer_requested=(
                call_context.transfer_requested
                if call_context
                else False
            ),

            escalation_reason=(
                escalation_reason
            ),

            transcript=transcript,

            manual_review_required=True,

            report_status="fallback_used",
        )