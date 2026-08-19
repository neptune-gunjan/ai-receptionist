from __future__ import annotations

import logging
from typing import Any

from google import genai

from ..ai.call_analyzer import CallAnalyzerAgent
from ..ai.schemas import (
    BusinessContext,
    CallContext,
    CallReport,
)

logger = logging.getLogger(__name__)


# ============================================================
# CALL FINALIZER
# ============================================================

async def finalize_call(
    *,
    call_id: str,
    transcript: list[dict[str, Any]] | None,
    call_context: CallContext | None,
    business_context: BusinessContext | None,
    gemini_client: genai.Client,
) -> dict[str, Any]:
    """
    Finalize an AI Front Desk call.

    Responsibilities:

        Live Call
            ↓
        Transcript
            ↓
        Normalize transcript
            ↓
        CallAnalyzerAgent
            ↓
        CallReport
            ↓
        Dashboard / CRM

    This service does NOT:
        - talk to the caller
        - generate greetings
        - manage Gemini Live audio
        - handle Twilio media streams
        - create business configuration
        - book appointments directly

    It only performs post-call analysis.
    """

    logger.info(
        "[CallFinalizer] Starting finalization | call_id=%s",
        call_id,
    )

    # ============================================================
    # 1. VALIDATE CALL ID
    # ============================================================

    call_id = str(call_id or "").strip()

    if not call_id:
        logger.warning(
            "[CallFinalizer] Missing call_id."
        )

        call_id = "unknown"

    # ============================================================
    # 2. NORMALIZE TRANSCRIPT
    # ============================================================

    cleaned_transcript = _normalize_transcript(
        transcript or []
    )

    logger.info(
        "[CallFinalizer] Transcript normalized | "
        "call_id=%s turns=%d",
        call_id,
        len(cleaned_transcript),
    )

    # ============================================================
    # 3. HANDLE EMPTY TRANSCRIPT
    # ============================================================

    if not cleaned_transcript:

        logger.warning(
            "[CallFinalizer] No transcript available | "
            "call_id=%s",
            call_id,
        )

        result = {
            "call_id": call_id,
            "report_status": "no_transcript",
            "summary": (
                "No conversation transcript was captured."
            ),
            "intent": "",
            "analysis_confidence": 0.0,
            "manual_review_required": True,
            "transcript": [],
        }

        if business_context is not None:
            result["business_id"] = getattr(
                business_context,
                "business_id",
                None,
            )

        return result

    # ============================================================
    # 4. VALIDATE GEMINI CLIENT
    # ============================================================

    if gemini_client is None:
        raise ValueError(
            "gemini_client is required."
        )

    # ============================================================
    # 5. RUN CALL ANALYZER
    # ============================================================

    analyzer = CallAnalyzerAgent(
        gemini_client=gemini_client,
    )

    try:

        report = await analyzer.run_with_guardrails(
            transcript=cleaned_transcript,
            call_context=call_context,
            business_context=business_context,
        )

    except Exception as exc:

        logger.exception(
            "[CallFinalizer] Call analysis failed | "
            "call_id=%s error=%s",
            call_id,
            exc,
        )

        return {
            "call_id": call_id,
            "report_status": "analysis_failed",
            "summary": "Call analysis failed.",
            "intent": (
                getattr(
                    call_context,
                    "intent",
                    "",
                )
                if call_context
                else ""
            ),
            "analysis_confidence": 0.0,
            "manual_review_required": True,
            "transcript": cleaned_transcript,
        }

    # ============================================================
    # 6. CONVERT CALL REPORT TO DICT
    # ============================================================

    result = _report_to_dict(
        report
    )

    # ============================================================
    # 7. ADD CALL METADATA
    # ============================================================

    result["call_id"] = call_id

    result["transcript"] = (
        cleaned_transcript
    )

    # ============================================================
    # 8. ADD BUSINESS METADATA
    # ============================================================

    if business_context is not None:

        business_id = getattr(
            business_context,
            "business_id",
            None,
        )

        if business_id is not None:
            result["business_id"] = (
                business_id
            )

        business_name = getattr(
            business_context,
            "business_name",
            "",
        )

        if business_name:
            result["business_name"] = (
                business_name
            )

    # ============================================================
    # 9. ADD CALL METADATA
    # ============================================================

    if call_context is not None:

        customer_name = getattr(
            call_context,
            "customer_name",
            "",
        )

        customer_phone = getattr(
            call_context,
            "customer_phone",
            "",
        )

        intent = getattr(
            call_context,
            "intent",
            "",
        )

        call_status = getattr(
            call_context,
            "call_status",
            "",
        )

        if customer_name:
            result["customer_name"] = (
                customer_name
            )

        if customer_phone:
            result["customer_phone"] = (
                customer_phone
            )

        if intent and not result.get("intent"):
            result["intent"] = intent

        if call_status:
            result["call_status"] = (
                call_status
            )

    # ============================================================
    # 10. LOG FINAL RESULT
    # ============================================================

    logger.info(
        "[CallFinalizer] Call finalized | "
        "call_id=%s status=%s intent=%s",
        call_id,
        result.get("report_status"),
        result.get("intent"),
    )

    return result


# ============================================================
# TRANSCRIPT NORMALIZATION
# ============================================================

def _normalize_transcript(
    transcript: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """
    Normalize transcript entries into:

        {
            "role": "caller" | "assistant",
            "content": "..."
        }

    Supports transcript roles produced by
    Gemini Live / transcript aggregator.
    """

    cleaned: list[dict[str, str]] = []

    for item in transcript:

        if not isinstance(
            item,
            dict,
        ):
            continue

        # --------------------------------------------------------
        # ROLE
        # --------------------------------------------------------

        role = str(
            item.get("role", "")
        ).strip().lower()

        # --------------------------------------------------------
        # CONTENT
        # --------------------------------------------------------

        content = str(
            item.get("content")
            or item.get("text")
            or item.get("message")
            or ""
        ).strip()

        if not content:
            continue

        # --------------------------------------------------------
        # ASSISTANT / RECEPTIONIST
        # --------------------------------------------------------

        if role in {
            "assistant",
            "receptionist",
            "ai",
            "bot",
            "agent",
        }:

            normalized_role = "assistant"

        # --------------------------------------------------------
        # CALLER
        # --------------------------------------------------------

        elif role in {
            "caller",
            "customer",
            "user",
            "human",
        }:

            normalized_role = "caller"

        # --------------------------------------------------------
        # UNKNOWN ROLE
        # --------------------------------------------------------

        else:

            logger.warning(
                "[CallFinalizer] "
                "Ignoring unknown transcript role=%r",
                role,
            )

            continue

        cleaned.append(
            {
                "role": normalized_role,
                "content": content,
            }
        )

    return cleaned


# ============================================================
# REPORT CONVERTER
# ============================================================

def _report_to_dict(
    report: CallReport | dict[str, Any] | Any,
) -> dict[str, Any]:
    """
    Convert CallReport into a plain dictionary.

    Supports:
        - CallReport.to_dict()
        - Pydantic model_dump()
        - dictionary
    """

    # --------------------------------------------------------
    # Already a dictionary
    # --------------------------------------------------------

    if isinstance(
        report,
        dict,
    ):
        return dict(report)

    # --------------------------------------------------------
    # Custom to_dict()
    # --------------------------------------------------------

    if hasattr(
        report,
        "to_dict",
    ):

        try:

            result = report.to_dict()

            if isinstance(
                result,
                dict,
            ):
                return result

        except Exception:

            logger.exception(
                "[CallFinalizer] "
                "CallReport.to_dict() failed."
            )

    # --------------------------------------------------------
    # Pydantic model
    # --------------------------------------------------------

    if hasattr(
        report,
        "model_dump",
    ):

        try:

            result = report.model_dump()

            if isinstance(
                result,
                dict,
            ):
                return result

        except Exception:

            logger.exception(
                "[CallFinalizer] "
                "CallReport.model_dump() failed."
            )

    # --------------------------------------------------------
    # Dataclass
    # --------------------------------------------------------

    try:

        from dataclasses import asdict

        result = asdict(report)

        if isinstance(
            result,
            dict,
        ):
            return result

    except Exception:
        pass

    # --------------------------------------------------------
    # Invalid report
    # --------------------------------------------------------

    logger.error(
        "[CallFinalizer] Unsupported report type: %s",
        type(report).__name__,
    )

    return {
        "report_status": "invalid_report",
        "summary": (
            "Call analysis returned an "
            "unsupported report format."
        ),
        "analysis_confidence": 0.0,
        "manual_review_required": True,
    }