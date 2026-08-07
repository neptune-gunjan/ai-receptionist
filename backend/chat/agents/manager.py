from __future__ import annotations

import logging
import os
from typing import Any

from google import genai

from .base import BaseAgent
from .receptionist import ReceptionistAgent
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
    Central controller for the AI Voice Receptionist.

    Flow:

        Business Info
             │
             ▼
      ReceptionistAgent
             │
             ▼
      BusinessContext
             │
             ▼
      Live Voice Conversation
             │
             ▼
      CallAnalyzerAgent
             │
             ▼
        CallReport
             │
             ▼
      CallSummaryAgent
    """

    def __init__(self, session_id: str = "default"):
        self.session_id = session_id
        self.agents: dict[str, BaseAgent] = {}

        self.gemini_client = self.create_gemini_client()

    # =====================================================
    # Phase 1
    # =====================================================

    async def prepare_business(
        self,
        business_info: str,
    ) -> BusinessContext:
        """
        Build the BusinessContext from the owner's business
        information.
        """

        receptionist = ReceptionistAgent(
            gemini_client=self.gemini_client,
        )

        self.agents["receptionist"] = receptionist

        context: BusinessContext = (
            await receptionist.run_with_guardrails(
                business_info
            )
        )

        return context

    # =====================================================
    # Phase 2
    # =====================================================

    async def analyze_call(
        self,
        transcript: list[dict[str, Any]],
        call_context: CallContext,
        business_context: BusinessContext,
    ) -> CallReport:
        """
        Analyze a completed customer conversation.
        """

        analyzer = CallAnalyzerAgent(
            gemini_client=self.gemini_client,
            business_context=business_context,
        )

        self.agents["call_analyzer"] = analyzer

        report: CallReport = (
            await analyzer.run_with_guardrails(
                transcript=transcript,
                call_context=call_context,
                business_context=business_context,
            )
        )

        return report

    # =====================================================
    # Phase 3
    # =====================================================

    async def summarize_call(
        self,
        business_context: BusinessContext,
        report: CallReport,
    ) -> Any:
        """
        Generate a business-friendly call summary.
        """

        summarizer = CallSummaryAgent(
            gemini_client=self.gemini_client,
        )

        self.agents["summary"] = summarizer

        summary = await summarizer.run_with_guardrails(
            business_context=business_context,
            report=report,
        )

        return summary

    # =====================================================
    # Monitoring
    # =====================================================

    def health_report(self) -> dict[str, Any]:
        """
        Returns the health of every loaded agent.
        """

        return {
            "session_id": self.session_id,
            "agents": {
                name: agent.health_report()
                for name, agent in self.agents.items()
            },
        }

    # =====================================================
    # Gemini Client
    # =====================================================

    @staticmethod
    def create_gemini_client() -> genai.Client:
        """
        Creates a Gemini client from the environment.
        """

        api_key = (
            os.getenv("GEMINI_API_KEY", "")
            .strip()
            .strip('"')
            .strip("'")
        )

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing."
            )

        return genai.Client(api_key=api_key)