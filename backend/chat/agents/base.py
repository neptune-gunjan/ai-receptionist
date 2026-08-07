from __future__ import annotations

import asyncio
import logging
import time

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    FALLBACK_USED = "fallback_used"


class BaseAgent(ABC):
    """
    Base class for all AI Receptionist agents.

    Features:
        • Timeout protection
        • Retry mechanism
        • Automatic fallback
        • Health monitoring
    """

    name = "base_agent"

    timeout_seconds = 10

    max_retries = 1

    def __init__(self) -> None:
        self._status: AgentStatus = AgentStatus.PENDING
        self._error: Exception | None = None
        self._attempt: int = 0
        self.execution_time: float = 0.0

    # ---------------------------------------------------------
    # Properties
    # ---------------------------------------------------------

    @property
    def status(self) -> AgentStatus:
        return self._status

    @property
    def is_healthy(self) -> bool:
        return self._status in (
            AgentStatus.RUNNING,
            AgentStatus.COMPLETED,
            AgentStatus.FALLBACK_USED,
        )

    # ---------------------------------------------------------
    # Main execution wrapper
    # ---------------------------------------------------------

    async def run_with_guardrails(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute the agent with retry, timeout and fallback.
        """

        self._status = AgentStatus.RUNNING
        self._attempt = 0
        self._error = None

        start = time.perf_counter()

        for attempt in range(self.max_retries + 1):

            self._attempt = attempt + 1

            try:

                result = await asyncio.wait_for(
                    self._execute(
                        *args,
                        **kwargs,
                    ),
                    timeout=self.timeout_seconds,
                )

                self.execution_time = (
                    time.perf_counter() - start
                )

                self._status = AgentStatus.COMPLETED

                logger.info(
                    "[%s] completed in %.2f seconds",
                    self.name,
                    self.execution_time,
                )

                return result

            except asyncio.TimeoutError as exc:

                self._error = exc
                self._status = AgentStatus.TIMED_OUT

                logger.warning(
                    "[%s] timed out (attempt %d/%d)",
                    self.name,
                    self._attempt,
                    self.max_retries + 1,
                )

            except Exception as exc:

                self._error = exc
                self._status = AgentStatus.FAILED

                logger.exception(
                    "[%s] failed (attempt %d/%d)",
                    self.name,
                    self._attempt,
                    self.max_retries + 1,
                )

            if attempt < self.max_retries:
                await asyncio.sleep(2 ** attempt)

        self.execution_time = (
            time.perf_counter() - start
        )

        self._status = AgentStatus.FALLBACK_USED

        logger.warning(
            "[%s] using fallback",
            self.name,
        )

        return self._fallback(
            *args,
            **kwargs,
        )

    # ---------------------------------------------------------
    # Monitoring
    # ---------------------------------------------------------

    def health_report(self) -> dict[str, Any]:
        return {
            "agent": self.name,
            "status": self.status.value,
            "healthy": self.is_healthy,
            "attempts": self._attempt,
            "execution_time": round(
                self.execution_time,
                2,
            ),
            "error": (
                str(self._error)
                if self._error
                else None
            ),
        }

    # ---------------------------------------------------------
    # Methods to implement
    # ---------------------------------------------------------

    @abstractmethod
    async def _execute(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Agent implementation.
        """
        raise NotImplementedError

    @abstractmethod
    def _fallback(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Fallback implementation.
        """
        raise NotImplementedError