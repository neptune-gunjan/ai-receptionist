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
    Base class for all AI Front Desk agents.

    Provides:
        - timeout protection
        - retry mechanism
        - exponential backoff
        - fallback handling
        - execution metrics
        - health monitoring
    """

    name = "base_agent"

    # Keep AI agents reasonably fast.
    timeout_seconds = 15

    # Number of retries AFTER the first attempt.
    max_retries = 1

    retry_base_delay = 1.0

    def __init__(self) -> None:
        self._status: AgentStatus = AgentStatus.PENDING
        self._error: Exception | None = None
        self._attempt: int = 0
        self.execution_time: float = 0.0

    # =========================================================
    # PROPERTIES
    # =========================================================

    @property
    def status(self) -> AgentStatus:
        return self._status

    @property
    def is_healthy(self) -> bool:
        return self._status in (
            AgentStatus.PENDING,
            AgentStatus.RUNNING,
            AgentStatus.COMPLETED,
            AgentStatus.FALLBACK_USED,
        )

    @property
    def last_error(self) -> Exception | None:
        return self._error

    @property
    def attempts(self) -> int:
        return self._attempt

    # =========================================================
    # MAIN EXECUTION
    # =========================================================

    async def run_with_guardrails(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute an agent safely.

        Flow:

            RUNNING
               ↓
            execute
               ↓
          ┌────┴────┐
          ↓         ↓
       success    failure
          ↓         ↓
      COMPLETED   retry
                    ↓
                 fallback
        """

        self._status = AgentStatus.RUNNING
        self._error = None
        self._attempt = 0
        self.execution_time = 0.0

        start_time = time.perf_counter()

        total_attempts = self.max_retries + 1

        for attempt in range(total_attempts):

            self._attempt = attempt + 1

            try:

                logger.info(
                    "[%s] Starting attempt %d/%d",
                    self.name,
                    self._attempt,
                    total_attempts,
                )

                result = await asyncio.wait_for(
                    self._execute(
                        *args,
                        **kwargs,
                    ),
                    timeout=self.timeout_seconds,
                )

                self.execution_time = (
                    time.perf_counter() - start_time
                )

                self._status = AgentStatus.COMPLETED

                logger.info(
                    "[%s] Completed successfully "
                    "in %.2fs",
                    self.name,
                    self.execution_time,
                )

                return result

            except asyncio.TimeoutError as exc:

                self._error = exc
                self._status = AgentStatus.TIMED_OUT

                logger.warning(
                    "[%s] Timeout on attempt %d/%d",
                    self.name,
                    self._attempt,
                    total_attempts,
                )

            except asyncio.CancelledError:

                logger.warning(
                    "[%s] Execution cancelled.",
                    self.name,
                )

                self._status = AgentStatus.FAILED

                raise

            except Exception as exc:

                self._error = exc
                self._status = AgentStatus.FAILED

                logger.exception(
                    "[%s] Failed on attempt %d/%d",
                    self.name,
                    self._attempt,
                    total_attempts,
                )

            # -------------------------------------------------
            # Retry
            # -------------------------------------------------

            if attempt < self.max_retries:

                delay = (
                    self.retry_base_delay
                    * (2 ** attempt)
                )

                logger.info(
                    "[%s] Retrying in %.1fs...",
                    self.name,
                    delay,
                )

                await asyncio.sleep(delay)

        # =====================================================
        # FALLBACK
        # =====================================================

        self.execution_time = (
            time.perf_counter() - start_time
        )

        self._status = AgentStatus.FALLBACK_USED

        logger.warning(
            "[%s] All attempts failed. "
            "Using fallback.",
            self.name,
        )

        try:

            result = self._fallback(
                *args,
                **kwargs,
            )

            return result

        except Exception as exc:

            self._error = exc
            self._status = AgentStatus.FAILED

            logger.exception(
                "[%s] Fallback itself failed.",
                self.name,
            )

            raise

    # =========================================================
    # HEALTH
    # =========================================================

    def health_report(self) -> dict[str, Any]:
        """
        Return agent execution health information.
        """

        return {
            "agent": self.name,
            "status": self.status.value,
            "healthy": self.is_healthy,
            "attempts": self._attempt,
            "execution_time": round(
                self.execution_time,
                3,
            ),
            "error": (
                str(self._error)
                if self._error
                else None
            ),
        }

    # =========================================================
    # ABSTRACT METHODS
    # =========================================================

    @abstractmethod
    async def _execute(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Actual agent implementation.
        """
        raise NotImplementedError

    @abstractmethod
    def _fallback(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Safe fallback when AI execution fails.
        """
        raise NotImplementedError