from __future__ import annotations

import asyncio
import logging
import time

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Optional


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
    Common base class for all AI Receptionist agents.

    Features:
    - Timeout protection
    - Retry mechanism
    - Safe fallback
    - Health monitoring
    """

    name = "base-agent"
    timeout_seconds = 10
    max_retries = 1

    def __init__(self):

        self._status = AgentStatus.PENDING
        self._error:Optional[Exception]=None
        self._attempt=0
        self.execution_time=0

    @property
    def status(self):

        return self._status


    @property
    def is_healthy(self):

        return self._status in (
            AgentStatus.RUNNING,
            AgentStatus.COMPLETED,
            AgentStatus.FALLBACK_USED
        )

    async def run_with_guardrails(
        self,
        *args,
        **kwargs
    ):

        self._status=AgentStatus.RUNNING
        self._attempt=0
        start=time.time()

        for attempt in range(
            self.max_retries+1
        ):

            self._attempt=attempt+1


            try:

                result=await asyncio.wait_for(

                    self._execute(
                        *args,
                        **kwargs
                    ),

                    timeout=self.timeout_seconds

                )


                self.execution_time=time.time()-start


                self._status=AgentStatus.COMPLETED


                logger.info(

                    "[%s] completed in %.2fs",

                    self.name,

                    self.execution_time

                )


                return result



            except asyncio.TimeoutError as e:


                self._error=e


                logger.warning(

                    "%s timeout",

                    self.name

                )


            except Exception as e:


                self._error=e


                logger.exception(

                    "%s failed",

                    self.name

                )


            if attempt < self.max_retries:

                await asyncio.sleep(
                    2 ** attempt
                )



        self._status=AgentStatus.FALLBACK_USED


        logger.warning(

            "%s using fallback",

            self.name

        )


        return self._fallback(
            *args,
            **kwargs
        )


    def health_report(self):

        return {

            "agent":self.name,

            "status":self._status.value,

            "healthy":self.is_healthy,

            "attempts":self._attempt,

            "execution_time":self.execution_time,

            "error":
            str(self._error)
            if self._error
            else None

        }

    @abstractmethod
    async def _execute(
        self,
        *args,
        **kwargs
    ):

        pass



    @abstractmethod
    def _fallback(
        self,
        *args,
        **kwargs
    ):

        pass