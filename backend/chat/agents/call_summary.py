from __future__ import annotations

import logging
import os
from typing import Any

from google import genai
from google.genai import types

from .base import BaseAgent
from .call_analyzer import CallAnalyzerAgent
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

_SUMMARY_SYSTEM = """
You are an AI receptionist call analyst.

Analyze the completed customer call.

Return ONLY valid JSON.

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

Rules:

- Never invent information.
- Extract only from the conversation.
- Use empty values if unavailable.
- Keep responses concise.
"""


def format_conversation(
    history: list[dict[str, Any]],
) -> str:
    """
    Convert transcript history into readable text.
    """

    lines: list[str] = []

    for item in history:
        role = item.get("role", "")
        text = item.get("content", "")

        if not text:
            continue

        if role == "user":
            speaker = "Customer"

        elif role == "assistant":
            speaker = "AI Receptionist"

        else:
            speaker = role.title()

        lines.append(f"{speaker}: {text}")

    return "\n".join(lines)


def build_summary_prompt(
    business: BusinessContext,
    call: CallContext,
) -> str:
    """
    Build Gemini prompt.
    """

    services = (
        ", ".join(business.services)
        if business.services
        else "Not provided"
    )

    return f"""
{_SUMMARY_SYSTEM}

BUSINESS INFORMATION

Business:
{business.business_name}

Services:
{services}

Working Hours:
{business.working_hours}

CUSTOMER

Name:
{call.customer_name}

Phone:
{call.customer_phone}

Intent:
{call.intent}

Conversation:

{format_conversation(call.conversation_history)}

Generate the final JSON report only.
"""


class CallSummaryAgent(BaseAgent):
    """
    Generates the final CallReport.
    """

    name = "call_summary"

    timeout_seconds = 10

    max_retries = 1

    def __init__(
        self,
        gemini_client: genai.Client,
    ):
        super().__init__()
        self.gemini = gemini_client

    async def _execute(
        self,
        business_context: BusinessContext,
        call_context: CallContext,
    ) -> CallReport:

        prompt = build_summary_prompt(
            business_context,
            call_context,
        )

        response = await self.gemini.aio.models.generate_content(
            model=_GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=2048,
                response_mime_type="application/json",
            ),
        )

        data = CallAnalyzerAgent.parse_json(response.text)

        report = CallReport(
            call_id=call_context.call_id,
            customer_name=call_context.customer_name,
            customer_phone=call_context.customer_phone,
            intent=data.get("intent", ""),
            summary=data.get("summary", ""),
            key_points=data.get("key_points", []),
            customer_requirements=data.get(
                "customer_requirements",
                [],
            ),
            interested_service=data.get(
                "interested_service",
                "",
            ),
            lead_created=data.get(
                "lead_created",
                False,
            ),
            sales_stage=data.get(
                "sales_stage",
                "new",
            ),
            estimated_value=data.get(
                "estimated_value",
            ),
            appointment_booked=data.get(
                "appointment_booked",
                False,
            ),
            appointment_details=data.get(
                "appointment_details",
                {},
            ),
            sentiment=data.get(
                "sentiment",
                "neutral",
            ),
            callback_required=data.get(
                "callback_required",
                False,
            ),
            followup_reason=data.get(
                "followup_reason",
                "",
            ),
            escalated=data.get(
                "escalated",
                False,
            ),
            escalation_reason=data.get(
                "escalation_reason",
                "",
            ),
            call_duration_seconds=0,
            report_status="completed",
        )

        logger.info(
            "[CallSummary] %s (%s)",
            report.customer_name,
            report.intent,
        )

        return report

    def _fallback(
        self,
        *args,
        **kwargs,
    ) -> CallReport:

        call_context: CallContext | None = kwargs.get(
            "call_context"
        )

        return CallReport(
            call_id=getattr(
                call_context,
                "call_id",
                "",
            ),
            customer_name=getattr(
                call_context,
                "customer_name",
                "",
            ),
            customer_phone=getattr(
                call_context,
                "customer_phone",
                "",
            ),
            summary="Automatic call summary failed.",
            report_status="fallback_used",
        )