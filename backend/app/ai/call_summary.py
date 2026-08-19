from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from google import genai
from google.genai import types

from .base import BaseAgent
from .schemas import (
    BusinessContext,
    CallContext,
    CallReport,
)

logger = logging.getLogger(__name__)


_GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash",
)


# ============================================================
# SYSTEM PROMPT
# ============================================================

_SUMMARY_SYSTEM = """
You are the final analysis agent of an AI Front Desk.

Your job is to analyze a completed customer conversation handled
by an AI receptionist.

You are NOT the receptionist.

You must NOT continue the conversation.

You must NOT invent information.

You must extract only information that is explicitly available
in the business profile, call context, and conversation.

Return ONLY valid JSON.

Required JSON structure:

{
    "intent": "",
    "summary": "",
    "key_points": [],
    "customer_requirements": [],
    "interested_service": "",

    "lead_created": false,
    "sales_stage": "new",
    "estimated_value": null,

    "appointment_booked": false,
    "appointment_details": {},

    "sentiment": "neutral",

    "callback_required": false,
    "followup_reason": "",

    "escalated": false,
    "escalation_reason": ""
}


IMPORTANT RULES:

1. Never invent information.

2. If information is unavailable:
   - string -> ""
   - list -> []
   - boolean -> false
   - object -> {}
   - number -> null

3. Intent should describe the customer's primary reason for calling.

Examples:
- appointment
- inquiry
- pricing
- service_information
- complaint
- support
- cancellation
- rescheduling
- callback
- human_agent
- general_inquiry

4. sentiment must be one of:
   - positive
   - neutral
   - negative

5. sales_stage must be one of:
   - new
   - qualified
   - interested
   - appointment_booked
   - converted
   - lost

6. lead_created should be true only if the customer represents
   a genuine business opportunity or lead.

7. appointment_booked should be true ONLY when an appointment
   was actually confirmed.

8. appointment_details should contain only confirmed details.

Example:

{
    "service": "Dental consultation",
    "date": "2026-08-20",
    "time": "11:00 AM"
}

9. callback_required should be true only if:
   - customer explicitly requested a callback
   - receptionist promised a callback
   - required information could not be provided and callback
     is necessary

10. escalated should be true only when the call actually
    requires or received human escalation.

11. estimated_value must be null unless an actual value,
    price, budget, or explicitly stated monetary amount
    exists in the conversation.

12. Keep summary concise.

13. Do not include markdown.

14. Return JSON only.
"""


# ============================================================
# JSON HELPERS
# ============================================================

def parse_json(text: str) -> dict[str, Any]:
    """
    Safely parse Gemini JSON output.

    Handles:
        - normal JSON
        - markdown code blocks
        - accidental surrounding text
    """

    if not text:
        return {}

    cleaned = text.strip()

    # Remove markdown fences
    cleaned = re.sub(
        r"```(?:json)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    cleaned = cleaned.replace("```", "").strip()

    # Find JSON object
    start = cleaned.find("{")
    end = cleaned.rfind("}")

    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start:end + 1]

    try:
        data = json.loads(cleaned)

        if isinstance(data, dict):
            return data

        logger.warning(
            "Gemini returned JSON but it was not an object."
        )

        return {}

    except json.JSONDecodeError:
        logger.exception(
            "Unable to parse Gemini JSON response."
        )
        return {}


# ============================================================
# NORMALIZATION HELPERS
# ============================================================

def _string(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    return [
        str(item).strip()
        for item in value
        if str(item).strip()
    ]


def _dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    return {}


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.lower().strip() in {
            "true",
            "yes",
            "1",
        }

    return bool(value)


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None

    if isinstance(value, bool):
        return None

    try:
        return float(value)

    except (TypeError, ValueError):
        return None


def _normalize_sentiment(value: Any) -> str:
    value = _string(value).lower()

    if value in {
        "positive",
        "negative",
        "neutral",
    }:
        return value

    return "neutral"


def _normalize_sales_stage(value: Any) -> str:
    value = _string(value).lower()

    allowed = {
        "new",
        "qualified",
        "interested",
        "appointment_booked",
        "converted",
        "lost",
    }

    if value in allowed:
        return value

    return "new"


# ============================================================
# CONVERSATION FORMATTER
# ============================================================

def format_conversation(
    history: list[dict[str, Any]],
) -> str:
    """
    Convert live call history into readable conversation.
    """

    if not history:
        return "No conversation transcript available."

    lines: list[str] = []

    for item in history:

        if not isinstance(item, dict):
            continue

        role = str(
            item.get("role") or ""
        ).lower()

        content = str(
            item.get("content")
            or item.get("text")
            or ""
        ).strip()

        if not content:
            continue

        if role in {
            "user",
            "customer",
            "caller",
        }:
            speaker = "Customer"

        elif role in {
            "assistant",
            "ai",
            "receptionist",
        }:
            speaker = "AI Receptionist"

        elif role == "system":
            speaker = "System"

        else:
            speaker = role.title() or "Unknown"

        lines.append(
            f"{speaker}: {content}"
        )

    if not lines:
        return "No conversation transcript available."

    return "\n".join(lines)


# ============================================================
# BUSINESS CONTEXT FORMATTER
# ============================================================

def format_business_context(
    business: BusinessContext,
) -> str:

    services = (
        ", ".join(business.services)
        if business.services
        else "Not provided"
    )

    products = (
        ", ".join(business.products)
        if business.products
        else "Not provided"
    )

    return f"""
Business Name:
{business.business_name}

Business Type:
{business.business_type}

Description:
{business.description}

Services:
{services}

Products:
{products}

Pricing:
{business.pricing_information or "Not provided"}

Working Hours:
{business.working_hours or "Not provided"}

Appointment Required:
{business.appointment_required}

Address:
{business.address}

City:
{business.city}

State:
{business.state}
"""


# ============================================================
# CALL CONTEXT FORMATTER
# ============================================================

def format_call_context(
    call: CallContext,
) -> str:

    requirements = (
        "\n".join(
            f"- {item}"
            for item in call.requirement_details
        )
        if call.requirement_details
        else "None"
    )

    return f"""
Call ID:
{call.call_id}

Customer Name:
{call.customer_name}

Customer Phone:
{call.customer_phone}

Customer Email:
{call.customer_email}

Source:
{call.source}

Language:
{call.language}

Detected Intent:
{call.intent or "Not detected"}

Interested Service:
{call.interested_service or "Not detected"}

Customer Requirements:
{requirements}

Appointment Date:
{call.appointment_date or "Not provided"}

Appointment Time:
{call.appointment_time or "Not provided"}

Human Agent Required:
{call.needs_human_agent}

Transfer Reason:
{call.transfer_reason or "None"}

Call Status:
{call.call_status}
"""


# ============================================================
# PROMPT BUILDER
# ============================================================

def build_summary_prompt(
    business: BusinessContext,
    call: CallContext,
) -> str:

    return f"""
{_SUMMARY_SYSTEM}

============================================================
BUSINESS CONTEXT
============================================================

{format_business_context(business)}

============================================================
CALL CONTEXT
============================================================

{format_call_context(call)}

============================================================
CUSTOMER CONVERSATION
============================================================

{format_conversation(call.conversation_history)}

============================================================
FINAL ANALYSIS
============================================================

Analyze the completed call.

Return ONLY the required JSON object.
"""


# ============================================================
# CALL SUMMARY AGENT
# ============================================================

class CallSummaryAgent(BaseAgent):
    """
    Final analysis agent for the AI Front Desk.

    Responsibilities:

    - Understand why customer called
    - Summarize conversation
    - Extract requirements
    - Identify interested service
    - Identify lead
    - Identify appointment
    - Detect sentiment
    - Detect callback requirement
    - Detect escalation
    """

    name = "call_summary"

    timeout_seconds = 12

    max_retries = 1

    def __init__(
        self,
        gemini_client: genai.Client,
    ) -> None:

        super().__init__()

        self.gemini = gemini_client

    # --------------------------------------------------------
    # Execute
    # --------------------------------------------------------

    async def _execute(
        self,
        business_context: BusinessContext,
        call_context: CallContext,
    ) -> CallReport:

        prompt = build_summary_prompt(
            business=business_context,
            call=call_context,
        )

        response = await (
            self.gemini.aio.models.generate_content(
                model=_GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=2048,
                    response_mime_type="application/json",
                ),
            )
        )

        raw_text = getattr(
            response,
            "text",
            "",
        )

        data = parse_json(raw_text)

        if not data:
            raise ValueError(
                "Gemini returned invalid summary JSON."
            )

        report = self._build_report(
            data=data,
            call_context=call_context,
        )

        logger.info(
            "[CallSummary] completed | call_id=%s | intent=%s",
            report.call_id,
            report.intent,
        )

        return report

    # --------------------------------------------------------
    # Build Report
    # --------------------------------------------------------

    @staticmethod
    def _build_report(
        data: dict[str, Any],
        call_context: CallContext,
    ) -> CallReport:

        appointment_booked = _bool(
            data.get("appointment_booked")
        )

        appointment_details = _dict(
            data.get("appointment_details")
        )

        # Safety rule:
        # If appointment wasn't actually confirmed,
        # don't expose it as booked.
        if not appointment_booked:
            appointment_details = {}

        escalated = _bool(
            data.get("escalated")
        )

        callback_required = _bool(
            data.get("callback_required")
        )

        report = CallReport(

            call_id=call_context.call_id,

            customer_name=(
                call_context.customer_name
            ),

            customer_phone=(
                call_context.customer_phone
            ),

            intent=_string(
                data.get("intent")
            ),

            summary=_string(
                data.get("summary")
            ),

            key_points=_string_list(
                data.get("key_points")
            ),

            customer_requirements=_string_list(
                data.get(
                    "customer_requirements"
                )
            ),

            interested_service=_string(
                data.get(
                    "interested_service"
                )
            ),

            lead_created=_bool(
                data.get("lead_created")
            ),

            sales_stage=_normalize_sales_stage(
                data.get("sales_stage")
            ),

            estimated_value=_float_or_none(
                data.get("estimated_value")
            ),

            appointment_booked=(
                appointment_booked
            ),

            appointment_details=(
                appointment_details
            ),

            sentiment=_normalize_sentiment(
                data.get("sentiment")
            ),

            callback_required=(
                callback_required
            ),

            followup_reason=_string(
                data.get("followup_reason")
            ),

            escalated=escalated,

            escalation_reason=_string(
                data.get("escalation_reason")
            ),

            call_duration_seconds=0,

            report_status="completed",
        )

        # ----------------------------------------------------
        # Business logic safety
        # ----------------------------------------------------

        if report.appointment_booked:
            report.sales_stage = (
                "appointment_booked"
            )

        if report.escalated:
            logger.info(
                "[CallSummary] Escalation detected: %s",
                report.escalation_reason,
            )

        if report.callback_required:
            logger.info(
                "[CallSummary] Callback required: %s",
                report.followup_reason,
            )

        return report

    # --------------------------------------------------------
    # Fallback
    # --------------------------------------------------------

    def _fallback(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> CallReport:

        call_context = kwargs.get(
            "call_context"
        )

        if call_context is None and args:
            for arg in args:
                if isinstance(
                    arg,
                    CallContext,
                ):
                    call_context = arg
                    break

        if not isinstance(
            call_context,
            CallContext,
        ):
            call_context = CallContext()

        logger.warning(
            "[CallSummary] Using fallback report | call_id=%s",
            call_context.call_id,
        )

        return CallReport(

            call_id=call_context.call_id,

            customer_name=(
                call_context.customer_name
            ),

            customer_phone=(
                call_context.customer_phone
            ),

            intent=call_context.intent,

            summary=(
                "Call completed but automatic "
                "AI analysis was unavailable."
            ),

            key_points=[],

            customer_requirements=(
                list(
                    call_context.requirement_details
                )
            ),

            interested_service=(
                call_context.interested_service
            ),

            lead_created=False,

            sales_stage="new",

            estimated_value=None,

            appointment_booked=False,

            appointment_details={},

            sentiment="neutral",

            callback_required=(
                call_context.needs_human_agent
            ),

            followup_reason=(
                call_context.transfer_reason
            ),

            escalated=(
                call_context.needs_human_agent
            ),

            escalation_reason=(
                call_context.transfer_reason
            ),

            call_duration_seconds=0,

            report_status="fallback_used",
        )