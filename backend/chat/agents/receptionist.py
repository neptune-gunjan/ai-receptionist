from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from google import genai
from google.genai import types

from .base import BaseAgent
from .schemas import BusinessContext

logger = logging.getLogger(__name__)

_GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash",
)

_RECEPTIONIST_SYSTEM = """
You are an AI Receptionist Setup Assistant.

Extract ONLY the information explicitly provided by the business owner.

Return ONLY valid JSON.

{
    "business_name":"",
    "business_type":"",
    "description":"",
    "phone_number":"",
    "email":"",
    "website":"",
    "address":"",
    "city":"",
    "state":"",
    "services":[],
    "products":[],
    "pricing_information":"",
    "working_hours":"",
    "holidays":[],
    "appointment_required":false,
    "available_slots":[],
    "faq":[],
    "call_handling_rules":[],
    "escalation_rules":[]
}

Rules:

- Never invent information.
- Missing values must be empty.
- Return JSON only.
"""


class ReceptionistAgent(BaseAgent):

    name = "receptionist"

    timeout_seconds = 10

    max_retries = 2

    def __init__(
        self,
        gemini_client: genai.Client,
    ) -> None:

        super().__init__()

        self.gemini = gemini_client

    async def _execute(
        self,
        business_info: str,
    ) -> BusinessContext:

        if not business_info.strip():

            logger.warning(
                "Business information is empty."
            )

            return self._fallback(
                business_info,
            )

        prompt = f"""
{_RECEPTIONIST_SYSTEM}

Business Details

{business_info}

Return valid JSON only.
"""

        response = await self.gemini.aio.models.generate_content(
            model=_GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=2500,
                response_mime_type="application/json",
            ),
        )

        data = self._parse_json(
            response.text,
        )

        context = BusinessContext(
            business_name=data.get(
                "business_name",
                "",
            ),
            business_type=data.get(
                "business_type",
                "",
            ),
            description=data.get(
                "description",
                "",
            ),
            phone_number=data.get(
                "phone_number",
                "",
            ),
            email=data.get(
                "email",
                "",
            ),
            website=data.get(
                "website",
                "",
            ),
            address=data.get(
                "address",
                "",
            ),
            city=data.get(
                "city",
                "",
            ),
            state=data.get(
                "state",
                "",
            ),
            services=data.get(
                "services",
                [],
            ),
            products=data.get(
                "products",
                [],
            ),
            pricing_information=data.get(
                "pricing_information",
                "",
            ),
            working_hours=data.get(
                "working_hours",
                "",
            ),
            holidays=data.get(
                "holidays",
                [],
            ),
            appointment_required=data.get(
                "appointment_required",
                False,
            ),
            available_slots=data.get(
                "available_slots",
                [],
            ),
            faq=data.get(
                "faq",
                [],
            ),
            call_handling_rules=data.get(
                "call_handling_rules",
                [],
            ),
            escalation_rules=data.get(
                "escalation_rules",
                [],
            ),
            raw_business_info=business_info,
            receptionist_status="completed",
        )

        logger.info(
            "Business '%s' loaded successfully.",
            context.business_name,
        )

        return context

    def _fallback(
        self,
        business_info: str = "",
    ) -> BusinessContext:

        return BusinessContext(
            raw_business_info=business_info,
            receptionist_status="fallback_used",
        )

    @staticmethod
    def _parse_json(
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
            text = text[start : end + 1]

        try:
            return json.loads(text)

        except json.JSONDecodeError:

            logger.exception(
                "Invalid JSON returned by Gemini."
            )

            return {}