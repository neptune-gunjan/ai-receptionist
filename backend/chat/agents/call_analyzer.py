from __future__ import annotations

import json
import logging
import os
import re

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

Analyze the conversation.

Return ONLY valid JSON.

Never wrap JSON in markdown.

Schema:

{
  "caller_name":"",
  "intent":"",
  "sentiment":"",
  "customer_details":{
      "name":"",
      "phone":"",
      "email":""
  },
  "appointment_requested":false,
  "transfer_required":false,
  "summary":"",
  "action_required":"",
  "important_points":[]
}

Rules:

- Never invent information.
- Extract only from conversation.
- Missing values should be empty strings.
"""

class CallAnalyzerAgent(BaseAgent):

    name = "call-analyzer"

    timeout_seconds = 15

    max_retries = 2

    def __init__(self, gemini_client: genai.Client | None = None):

        super().__init__()

        self.gemini = gemini_client or genai.Client(
            api_key=os.getenv("GEMINI_API_KEY")
        )


    async def _execute(
        self,
        transcript: list,
    ) -> CallReport:

        if not transcript:
            return self._fallback()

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
                max_output_tokens=1200,
            ),
        )

        data = self.parse_json(response.text)

        logger.info("Call analysis completed.")

        return CallReport(
            caller_name=data.get("caller_name", ""),
            intent=data.get("intent", "unknown"),
            sentiment=data.get("sentiment", "neutral"),
            summary=data.get("summary", ""),
            action_required=data.get("action_required", ""),
            appointment_booked=data.get(
                "appointment_requested",
                False,
            ),
            transfer_required=data.get(
                "transfer_required",
                False,
            ),
            important_points=data.get(
                "important_points",
                [],
            ),
        )

    def _fallback(
        self,
        transcript=None,
        **kwargs,
    ) -> CallReport:

        return CallReport(
            caller_name="",
            intent="unknown",
            sentiment="neutral",
            summary="Call analysis failed.",
            action_required="Manual review required.",
            appointment_booked=False,
            transfer_required=False,
            important_points=[],
            status="fallback_used",
        )

    @staticmethod
    def format_transcript(transcript: list) -> str:

        lines = []

        for item in transcript:

            if isinstance(item, str):
                lines.append(item)
                continue

            role = item.get("role", "")
            content = item.get("content", "")

            if role == "user":
                lines.append(f"Customer: {content}")

            elif role == "assistant":
                lines.append(f"Receptionist: {content}")

        return "\n".join(lines)


    @staticmethod
    def parse_json(text: str) -> dict:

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

            logger.exception("Invalid JSON from Gemini")

            return {}