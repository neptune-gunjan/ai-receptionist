"""
AI Front Desk Agent Package

This package contains the agents responsible for handling
AI Front Desk operations:

- Receptionist conversation
- Appointment booking
- FAQ answering
- Lead capture
- Message taking
- Call analysis
- Call summary
"""

from .base import BaseAgent, AgentStatus

from .schemas import (
    BusinessContext,
    CallContext,
    CallReport,
    # AppointmentRequest,
    # LeadRequest,
    # MessageRequest,
)

from .manager import AgentManager

from .receptionist import ReceptionistAgent

# from .appointment import AppointmentAgent
# from .lead import LeadAgent
# from .message import MessageAgent

from .call_analyzer import CallAnalyzerAgent
from .call_summary import CallSummaryAgent


__all__ = [
    # Base
    "BaseAgent",
    "AgentStatus",

    # Schemas
    "BusinessContext",
    "CallContext",
    "CallReport",
    "AppointmentRequest",
    "LeadRequest",
    "MessageRequest",

    # Manager
    "AgentManager",

    # Front Desk
    "ReceptionistAgent",

    # Task Agents
    "AppointmentAgent",
    "LeadAgent",
    "MessageAgent",

    # Post Call
    "CallAnalyzerAgent",
    "CallSummaryAgent",
]