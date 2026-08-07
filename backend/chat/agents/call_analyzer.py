from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from google import genai
from google.genai import types

from .base import BaseAgent
from .schemas import CallReport

logger = logging.getLogger(__name__)

MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash",
)

CALL_ANALYSIS_PROMPT = """
You are an AI receptionist call analyzer.

Analyze the conversation and return ONLY valid JSON.

{
  "customer_name": "",
  "intent": "",
  "sentiment": "neutral",
  "summary": "",
  "key_points": [],
  "customer_requirements": [],
  "interested_service": "",
  "lead_created": false,
  "sales_stage": "new",
  "estimated_value": null,
  "appointment_booked": false,
  "appointment_details": {},
  "callback_required": false,
  "followup_reason": "",
  "escalated": false,
  "escalation_reason": ""
}

Rules:

- Never invent information.
- Use empty values if information is unavailable.
- Return JSON only.
"""


class CallAnalyzerAgent(BaseAgent):

    name = "call_analyzer"

    timeout_seconds = 15

    max_retries = 2

    def __init__(
        self,
        gemini_client: genai.Client | None = None,
    ):
        super().__init__()

        self.gemini = gemini_client or genai.Client(
            api_key=os.getenv("GEMINI_API_KEY")
        )

    async def _execute(
        self,
        transcript: list[dict[str, Any]],
    ) -> CallReport:

        if not transcript:
            return self._fallback(
                transcript=transcript
            )

        logger.info("Analyzing call transcript...")

        prompt = f"""
{CALL_ANALYSIS_PROMPT}

Conversation

{self.format_transcript(transcript)}
"""

        response = await self.gemini.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                max_output_tokens=2048,
            ),
        )

        data = self.parse_json(response.text)

        logger.info("Call analysis completed.")

        return CallReport(
            customer_name=data.get(
                "customer_name",
                "",
            ),
            intent=data.get(
                "intent",
                "",
            ),
            sentiment=data.get(
                "sentiment",
                "neutral",
            ),
            summary=data.get(
                "summary",
                "",
            ),
            key_points=data.get(
                "key_points",
                [],
            ),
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
            report_status="completed",
        )

    def _fallback(
        self,
        *,
        transcript: list[dict],
        **kwargs,
    ) -> CallReport:

        return CallReport(
            intent="unknown",
            summary="Call analysis failed.",
            report_status="fallback_used",
        )

    @staticmethod
    def format_transcript(
        transcript: list[dict[str, Any]],
    ) -> str:

        lines: list[str] = []

        for item in transcript:

            if isinstance(item, str):
                lines.append(item)
                continue

            role = item.get("role", "")
            content = item.get("content", "")

            if not content:
                continue

            if role == "user":
                speaker = "Customer"

            elif role == "assistant":
                speaker = "Receptionist"

            else:
                speaker = role.title()

            lines.append(f"{speaker}: {content}")

        return "\n".join(lines)

    @staticmethod
    def parse_json(
        text: str,
    ) -> dict[str, Any]:

        if not text:
            return {}

        text = re.sub(
            r"```json|```",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()

        start = text.find("{")
        end = text.rfind("}")

        if start != -1 and end != -1:
            text = text[start:end + 1]

        try:
            return json.loads(text)

        except json.JSONDecodeError:
            logger.exception(
                "Invalid JSON returned by Gemini"
            )
            return {}