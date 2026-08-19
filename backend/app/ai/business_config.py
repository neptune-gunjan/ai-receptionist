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


GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash",
)


# ============================================================
# AI FRONT DESK — BUSINESS CONFIGURATION PROMPT
# ============================================================

BUSINESS_CONFIG_SYSTEM_PROMPT = """
You are the Business Configuration Agent for an AI Front Desk.

Your job is to convert information provided by a business owner
into a structured business configuration.

You are NOT the customer-facing receptionist.

You do NOT speak to callers.

You do NOT handle phone conversations.

You only prepare accurate business information that will later
be used by the live AI receptionist.

Extract ONLY information explicitly provided by the business owner.

Never invent:

- services
- products
- prices
- working hours
- appointment slots
- policies
- contact details
- FAQs
- escalation rules

If information is missing, return an empty value.

Return ONLY valid JSON.
"""

# ============================================================
# BUSINESS CONFIGURATION AGENT
# ============================================================


class BusinessConfigAgent(BaseAgent):
    """
    Converts business-owner information into a structured
    BusinessContext used by the AI Front Desk.
    """

    name = "business_config"

    timeout_seconds = 15

    max_retries = 2

    def __init__(
        self,
        gemini_client: genai.Client,
    ) -> None:
        super().__init__()

        self.gemini = gemini_client

    # ========================================================
    # MAIN EXECUTION
    # ========================================================

    async def _execute(
        self,
        business_info: str,
    ) -> BusinessContext:

        business_info = self._clean_text(
            business_info
        )

        if not business_info:

            logger.warning(
                "Business configuration is empty."
            )

            return self._fallback(
                business_info
            )

        prompt = self._build_prompt(
            business_info
        )

        try:

            response = (
                await self.gemini.aio.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        max_output_tokens=3000,
                        response_mime_type="application/json",
                    ),
                )
            )

        except Exception:

            logger.exception(
                "Gemini business configuration request failed."
            )

            raise

        raw_response = (
            response.text
            if response
            else ""
        )

        data = self._parse_json(
            raw_response
        )

        if not data:

            logger.warning(
                "Gemini returned invalid business configuration."
            )

            return self._fallback(
                business_info
            )

        context = self._build_context(
            data=data,
            raw_business_info=business_info,
        )

        logger.info(
            "AI Front Desk configuration loaded | business=%s",
            context.business_name or "unknown",
        )

        return context

    # ========================================================
    # PROMPT BUILDER
    # ========================================================

    @staticmethod
    def _build_prompt(
            business_info: str,
        ) -> str:

            return f"""
        {BUSINESS_CONFIG_SYSTEM_PROMPT}

        --------------------------------------------------
        BUSINESS OWNER INFORMATION
        --------------------------------------------------

        {business_info}

        --------------------------------------------------
        TASK
        --------------------------------------------------

        Extract the business configuration from the information above.

        Return ONLY JSON.

        Do not add explanations.
        Do not use markdown.
        Do not invent missing information.
        """

    # ========================================================
    # BUILD BUSINESS CONTEXT
    # ========================================================

    @classmethod
    def _build_context(
        cls,
        *,
        data: dict[str, Any],
        raw_business_info: str,
    ) -> BusinessContext:

        services = cls._string_list(
            data.get("services")
        )

        products = cls._string_list(
            data.get("products")
        )

        holidays = cls._string_list(
            data.get("holidays")
        )

        available_slots = cls._string_list(
            data.get("available_slots")
        )

        faq = cls._normalize_faq(
            data.get("faq")
        )

        call_handling_rules = cls._string_list(
            data.get("call_handling_rules")
        )

        escalation_rules = cls._string_list(
            data.get("escalation_rules")
        )

        appointment_required = (
            data.get("appointment_required")
            is True
        )

        return BusinessContext(

            # ------------------------------------------------
            # Business
            # ------------------------------------------------

            business_name=cls._clean_text(
                data.get("business_name")
            ),

            business_type=cls._clean_text(
                data.get("business_type")
            ),

            description=cls._clean_text(
                data.get("description")
            ),

            # ------------------------------------------------
            # Contact
            # ------------------------------------------------

            phone_number=cls._clean_text(
                data.get("phone_number")
            ),

            email=cls._clean_text(
                data.get("email")
            ),

            website=cls._clean_text(
                data.get("website")
            ),

            # ------------------------------------------------
            # Location
            # ------------------------------------------------

            address=cls._clean_text(
                data.get("address")
            ),

            city=cls._clean_text(
                data.get("city")
            ),

            state=cls._clean_text(
                data.get("state")
            ),

            # ------------------------------------------------
            # Services / Products
            # ------------------------------------------------

            services=services,

            products=products,

            # ------------------------------------------------
            # Pricing
            # ------------------------------------------------

            pricing_information=cls._clean_text(
                data.get("pricing_information")
            ),

            # ------------------------------------------------
            # Business Hours
            # ------------------------------------------------

            working_hours=cls._clean_text(
                data.get("working_hours")
            ),

            holidays=holidays,

            # ------------------------------------------------
            # Appointments
            # ------------------------------------------------

            appointment_required=appointment_required,

            available_slots=available_slots,

            # ------------------------------------------------
            # FAQ
            # ------------------------------------------------

            faq=faq,

            # ------------------------------------------------
            # AI Call Behaviour
            # ------------------------------------------------

            call_handling_rules=call_handling_rules,

            escalation_rules=escalation_rules,

            # ------------------------------------------------
            # Original configuration
            # ------------------------------------------------

            raw_business_info=raw_business_info,

            receptionist_status="completed",
        )

    # ========================================================
    # FALLBACK
    # ========================================================

    def _fallback(
        self,
        business_info: str = "",
    ) -> BusinessContext:

        logger.warning(
            "AI Front Desk using fallback business configuration."
        )

        return BusinessContext(
            raw_business_info=business_info,
            receptionist_status="fallback_used",
        )

    # ========================================================
    # JSON PARSER
    # ========================================================

    @staticmethod
    def _parse_json(
        text: str,
    ) -> dict[str, Any]:

        if not text:
            return {}

        text = text.strip()

        # Remove markdown fences if Gemini returns them.
        text = re.sub(
            r"```(?:json)?",
            "",
            text,
            flags=re.IGNORECASE,
        )

        text = text.replace(
            "```",
            "",
        ).strip()

        # Find JSON object if extra text exists.
        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end == -1:
            logger.error(
                "No JSON object found in Gemini response."
            )
            return {}

        text = text[start:end + 1]

        try:

            data = json.loads(text)

        except json.JSONDecodeError:

            logger.exception(
                "Invalid JSON returned by Gemini."
            )

            return {}

        if not isinstance(data, dict):

            logger.error(
                "Gemini response is not a JSON object."
            )

            return {}

        return data

    # ========================================================
    # STRING CLEANER
    # ========================================================

    @staticmethod
    def _clean_text(
        value: Any,
        max_length: int = 4000,
    ) -> str:

        if value is None:
            return ""

        if not isinstance(value, str):
            value = str(value)

        # Remove control characters.
        value = re.sub(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
            "",
            value,
        )

        return value.strip()[:max_length]

    # ========================================================
    # STRING LIST NORMALIZER
    # ========================================================

    @classmethod
    def _string_list(
        cls,
        value: Any,
        max_items: int = 100,
    ) -> list[str]:

        if not isinstance(value, list):
            return []

        result: list[str] = []

        for item in value:

            cleaned = cls._clean_text(
                item,
                max_length=500,
            )

            if cleaned:
                result.append(cleaned)

            if len(result) >= max_items:
                break

        return result

    # ========================================================
    # FAQ NORMALIZER
    # ========================================================

    @classmethod
    def _normalize_faq(
        cls,
        value: Any,
    ) -> list[dict[str, str]]:

        if not isinstance(value, list):
            return []

        result: list[dict[str, str]] = []

        for item in value:

            if not isinstance(item, dict):
                continue

            question = cls._clean_text(
                item.get("question"),
                max_length=500,
            )

            answer = cls._clean_text(
                item.get("answer"),
                max_length=2000,
            )

            if not question or not answer:
                continue

            result.append(
                {
                    "question": question,
                    "answer": answer,
                }
            )

        return result