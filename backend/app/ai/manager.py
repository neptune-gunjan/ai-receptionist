from __future__ import annotations

import logging
import os
from typing import Any

from google import genai

from .base import BaseAgent
from .business_config import BusinessConfigAgent
from .call_analyzer import CallAnalyzerAgent
from .call_summary import CallSummaryAgent

from .schemas import (
    BusinessContext,
    CallContext,
    CallReport,
)

logger = logging.getLogger(__name__)


class AgentManager:
    """
    Central controller for the AI Front Desk.

    Architecture:

        Business Owner
              │
              ▼
        BusinessConfigAgent
              │
              ▼
        BusinessContext
              │
              ▼
        Incoming / Outgoing Call
              │
              ▼
          CallContext
              │
              ▼
       Gemini Live Voice
              │
        ┌─────┼─────┐
        ▼     ▼     ▼
       FAQ  Booking  Lead
              │
              ▼
        Human Escalation
              │
              ▼
           Call End
              │
              ▼
        CallAnalyzerAgent
              │
              ▼
          CallReport
              │
              ▼
        CallSummaryAgent
              │
              ▼
        Dashboard / CRM
    """

    def __init__(
        self,
        session_id: str = "default",
    ) -> None:

        self.session_id = session_id

        self.agents: dict[str, BaseAgent] = {}

        self.business_context: BusinessContext | None = None

        self.call_context: CallContext | None = None

        self.call_report: CallReport | None = None

        self.gemini_client = self.create_gemini_client()

    # ============================================================
    # BUSINESS CONFIGURATION
    # ============================================================

    async def prepare_business(
        self,
        business_info: str,
    ) -> BusinessContext:
        """
        Convert business-owner information into BusinessContext.

        This is used during AI Front Desk onboarding/configuration.
        """

        if not business_info or not business_info.strip():
            raise ValueError(
                "business_info cannot be empty."
            )

        logger.info(
            "[%s] Preparing business configuration.",
            self.session_id,
        )

        business_config = BusinessConfigAgent(
            gemini_client=self.gemini_client,
        )

        self.agents["business_config"] = business_config

        context = await business_config.run_with_guardrails(
            business_info.strip()
        )

        if not isinstance(
            context,
            BusinessContext,
        ):
            logger.error(
                "BusinessConfigAgent returned invalid context."
            )

            raise RuntimeError(
                "Unable to create BusinessContext."
            )

        self.business_context = context

        logger.info(
            "[%s] Business configuration ready: %s",
            self.session_id,
            context.business_name or "Unnamed Business",
        )

        return context

    # ============================================================
    # SET EXISTING BUSINESS CONTEXT
    # ============================================================

    def set_business_context(
        self,
        context: BusinessContext,
    ) -> None:

        if not isinstance(
            context,
            BusinessContext,
        ):
            raise TypeError(
                "context must be a BusinessContext."
            )

        self.business_context = context

        logger.info(
            "[%s] Business context loaded.",
            self.session_id,
        )

    # ============================================================
    # LIVE CALL
    # ============================================================

    def create_call_context(
        self,
        *,
        call_id: str = "",
        customer_name: str = "",
        customer_phone: str = "",
        customer_email: str = "",
        source: str = "phone",
        language: str = "en",
    ) -> CallContext:

        self.call_context = CallContext(
            call_id=call_id,
            customer_name=customer_name,
            customer_phone=customer_phone,
            customer_email=customer_email,
            source=source,
            language=language,
            call_status="active",
        )

        logger.info(
            "[%s] Call context created | call_id=%s",
            self.session_id,
            call_id,
        )

        return self.call_context

    # ============================================================
    # UPDATE CALL CONTEXT
    # ============================================================

    def update_call_context(
        self,
        **updates: Any,
    ) -> CallContext:

        if self.call_context is None:
            raise RuntimeError(
                "No active call context."
            )

        for key, value in updates.items():

            if not hasattr(
                self.call_context,
                key,
            ):
                logger.warning(
                    "Ignoring unknown CallContext field: %s",
                    key,
                )
                continue

            setattr(
                self.call_context,
                key,
                value,
            )

        return self.call_context

    # ============================================================
    # ADD MESSAGE
    # ============================================================

    def add_message(
        self,
        *,
        role: str,
        content: str,
    ) -> None:

        if self.call_context is None:
            raise RuntimeError(
                "No active call context."
            )

        if not content or not content.strip():
            return

        content = content.strip()

        self.call_context.conversation_history.append(
            {
                "role": role,
                "content": content,
            }
        )

        if role == "user":
            self.call_context.customer_message = content

    # ============================================================
    # SET INTENT
    # ============================================================

    def set_intent(
        self,
        intent: str,
    ) -> None:

        if self.call_context is None:
            raise RuntimeError(
                "No active call context."
            )

        self.call_context.intent = (
            intent.strip()
            if intent
            else ""
        )

    # ============================================================
    # HUMAN ESCALATION
    # ============================================================

    def escalate_call(
        self,
        reason: str,
    ) -> None:

        if self.call_context is None:
            raise RuntimeError(
                "No active call context."
            )

        self.call_context.needs_human_agent = True

        self.call_context.transfer_reason = (
            reason.strip()
            if reason
            else "Human assistance requested."
        )

        logger.info(
            "[%s] Human escalation requested: %s",
            self.session_id,
            self.call_context.transfer_reason,
        )

    # ============================================================
    # FINISH CALL
    # ============================================================

    def finish_call(self) -> None:

        if self.call_context is None:
            return

        self.call_context.call_status = "completed"

        logger.info(
            "[%s] Call completed.",
            self.session_id,
        )

    # ============================================================
    # CALL ANALYSIS
    # ============================================================

    async def analyze_call(
        self,
        transcript: list[dict[str, Any]],
        call_context: CallContext | None = None,
        business_context: BusinessContext | None = None,
    ) -> CallReport:

        context = (
            business_context
            or self.business_context
        )

        current_call = (
            call_context
            or self.call_context
        )

        if context is None:
            raise RuntimeError(
                "BusinessContext is not available."
            )

        if current_call is None:
            raise RuntimeError(
                "CallContext is not available."
            )

        analyzer = CallAnalyzerAgent(
            gemini_client=self.gemini_client,
        )

        self.agents["call_analyzer"] = analyzer

        report = await analyzer.run_with_guardrails(
            transcript=transcript,
            call_context=current_call,
            business_context=context,
        )

        self.call_report = report

        return report

    # ============================================================
    # CALL SUMMARY
    # ============================================================

    async def summarize_call(
        self,
        business_context: BusinessContext | None = None,
        report: CallReport | None = None,
    ) -> Any:

        context = (
            business_context
            or self.business_context
        )

        final_report = (
            report
            or self.call_report
        )

        if context is None:
            raise RuntimeError(
                "BusinessContext is not available."
            )

        if final_report is None:
            raise RuntimeError(
                "CallReport is not available."
            )

        logger.info(
            "[%s] Generating call summary.",
            self.session_id,
        )

        summarizer = CallSummaryAgent(
            gemini_client=self.gemini_client,
        )

        self.agents["call_summary"] = summarizer

        summary = await summarizer.run_with_guardrails(
            business_context=context,
            report=final_report,
        )

        logger.info(
            "[%s] Call summary generated.",
            self.session_id,
        )

        return summary

    # ============================================================
    # COMPLETE POST-CALL PIPELINE
    # ============================================================

    async def process_completed_call(
        self,
        transcript: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:

        if self.business_context is None:
            raise RuntimeError(
                "BusinessContext is not available."
            )

        if self.call_context is None:
            raise RuntimeError(
                "CallContext is not available."
            )

        transcript = (
            transcript
            if transcript is not None
            else self.call_context.conversation_history
        )

        self.finish_call()

        report = await self.analyze_call(
            transcript=transcript,
        )

        summary = await self.summarize_call(
            report=report,
        )

        return {
            "session_id": self.session_id,
            "call_context": self.call_context.to_dict(),
            "report": report.to_dict(),
            "summary": summary,
        }

    # ============================================================
    # HEALTH
    # ============================================================

    def health_report(self) -> dict[str, Any]:

        return {
            "session_id": self.session_id,

            "business_loaded": (
                self.business_context is not None
            ),

            "call_active": (
                self.call_context is not None
                and self.call_context.call_status == "active"
            ),

            "call_report_available": (
                self.call_report is not None
            ),

            "agents": {
                name: agent.health_report()
                for name, agent in self.agents.items()
            },
        }

    # ============================================================
    # RESET CALL
    # ============================================================

    def reset_call(self) -> None:

        self.call_context = None
        self.call_report = None

        self.agents.pop(
            "call_analyzer",
            None,
        )

        self.agents.pop(
            "call_summary",
            None,
        )

        logger.info(
            "[%s] Call state reset.",
            self.session_id,
        )

    # ============================================================
    # RESET EVERYTHING
    # ============================================================

    def reset(self) -> None:

        self.call_context = None
        self.business_context = None
        self.call_report = None

        self.agents.clear()

        logger.info(
            "[%s] Agent manager fully reset.",
            self.session_id,
        )

    # ============================================================
    # GEMINI CLIENT
    # ============================================================

    @staticmethod
    def create_gemini_client() -> genai.Client:

        api_key = (
            os.getenv(
                "GEMINI_API_KEY",
                "",
            )
            .strip()
            .strip('"')
            .strip("'")
        )

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing."
            )

        return genai.Client(
            api_key=api_key
        )