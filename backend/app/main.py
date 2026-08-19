from __future__ import annotations

import json
import logging
import os
import asyncio
from typing import Any
from sqlalchemy import select

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from twilio.rest import Client
from twilio.twiml.voice_response import Connect, VoiceResponse

from .config import settings
from .database import AsyncSessionLocal
from .models import Business
from .voice.gemini_bridge import GeminiLiveBridge


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ============================================================
# APP
# ============================================================

app = FastAPI(
    title="AI Receptionist",
    description="AI Voice Receptionist using Twilio and Gemini Live",
    version="1.0.0",
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# HELPERS
# ============================================================


async def get_business() -> Business:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Business)
            .where(Business.status == "active")
            .limit(1)
        )

        business = result.scalars().first()

        if not business:
            raise HTTPException(
                status_code=404,
                detail="Business not found.",
            )

        return business


def serialize_business(
        business: Business,
    ) -> dict[str, Any]:
    """
    Convert Business into JSON-safe data.
    """

    data: dict[str, Any] = {}

    return {
        column.name: getattr(
            business,
            column.name,
            None,
        )
        for column in business.__table__.columns
    }


# ============================================================
# TWILIO HELPERS
# ============================================================


def get_twilio_client() -> Client:
    """
    Create Twilio client.
    """

    account_sid = (
        getattr(
            settings,
            "TWILIO_ACCOUNT_SID",
            None,
        )
        or os.getenv(
            "TWILIO_ACCOUNT_SID",
            "",
        )
    )

    auth_token = (
        getattr(
            settings,
            "TWILIO_AUTH_TOKEN",
            None,
        )
        or os.getenv(
            "TWILIO_AUTH_TOKEN",
            "",
        )
    )

    if not account_sid or not auth_token:
        raise RuntimeError(
            "TWILIO_ACCOUNT_SID or "
            "TWILIO_AUTH_TOKEN is missing."
        )

    return Client(
        account_sid,
        auth_token,
    )


# ============================================================
# CALL STORAGE
# ============================================================

active_bridges: dict[
    str,
    GeminiLiveBridge,
] = {}


# ============================================================
# CALLBACKS
# ============================================================


async def handle_transcript(
    role: str,
    text: str,
) -> None:
    """
    Called whenever Gemini produces a transcript turn.
    """

    logger.info(
        "[Transcript] %s: %s",
        role,
        text,
    )


async def handle_interrupt() -> None:
    """
    Called when caller interrupts the receptionist.
    """

    logger.info(
        "[Receptionist] Caller interruption detected."
    )


async def handle_ready() -> None:
    """
    Called after Gemini receptionist is ready.
    """

    logger.info(
        "[Receptionist] Gemini bridge ready."
    )


async def handle_call_ended(
    **kwargs: Any,
) -> None:
    """
    Called when a call ends.

    Later this is the correct place to connect:
    - Call analyzer
    - Call summary
    - Call finalizer
    - CRM persistence
    """

    call_id = kwargs.get(
        "call_id",
        "",
    )

    transcript = kwargs.get(
        "transcript",
        [],
    )

    duration = kwargs.get(
        "duration",
        0,
    )

    caller_name = kwargs.get(
        "caller_name",
        "",
    )

    caller_phone = kwargs.get(
        "caller_phone",
        "",
    )

    forced = kwargs.get(
        "forced",
        False,
    )

    logger.info(
        "[CallEnded] "
        "call_id=%s "
        "duration=%.2f "
        "caller=%s "
        "phone=%s "
        "forced=%s "
        "transcript_items=%d",
        call_id,
        duration,
        caller_name,
        caller_phone,
        forced,
        len(transcript),
    )

    # --------------------------------------------------------
    # IMPORTANT
    # --------------------------------------------------------
    # Your call_finalizer.py can be called here.
    #
    # Example:
    #
    # await finalize_call(
    #     call_id=call_id,
    #     transcript=transcript,
    #     caller_name=caller_name,
    #     caller_phone=caller_phone,
    #     duration=duration,
    # )
    #
    # Do NOT duplicate call-analysis logic here.


# ============================================================
# HEALTH
# ============================================================


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "ai-receptionist",
    }


# ============================================================
# ROOT
# ============================================================


@app.get("/")
async def root():
    return {
        "service": "AI Receptionist",
        "status": "running",
    }


# ============================================================
# BUSINESS PROFILE
# ============================================================


@app.get(
    "/api/receptionist/business-profile"
)
async def business_profile():

    business = await get_business()

    return {
        "success": True,
        "business": serialize_business(
            business
        ),
    }


# ============================================================
# TWILIO INCOMING CALL
# ============================================================


@app.post("/incoming-call")
async def incoming_call():
    """
    Twilio webhook for incoming phone calls.

    Twilio receives TwiML telling it to connect
    the call to our WebSocket Media Stream.
    """

    response = VoiceResponse()

    connect = Connect()

    stream_url = (
        getattr(
            settings,
            "TWILIO_STREAM_URL",
            None,
        )
        or os.getenv(
            "TWILIO_STREAM_URL",
            "",
        )
    )

    if not stream_url:
        raise HTTPException(
            status_code=500,
            detail="TWILIO_STREAM_URL is not configured.",
        )

    connect.stream(
        url=stream_url
    )

    response.append(connect)

    logger.info(
        "[Twilio] Incoming call connected "
        "to Media Stream."
    )

    return Response(
        content=str(response),
        media_type="application/xml",
    )


# ============================================================
# TWILIO MEDIA STREAM
# ============================================================


@app.websocket("/ws/twilio")
async def twilio_media_stream(
    websocket: WebSocket,
):
    """
    Main Twilio <-> Gemini bridge.

    Flow:

        Caller
           ↓
        Twilio
           ↓
        WebSocket
           ↓
        GeminiLiveBridge
           ↓
        Gemini Live
           ↓
        GeminiLiveBridge
           ↓
        WebSocket
           ↓
        Twilio
           ↓
        Caller
    """

    await websocket.accept()

    bridge: GeminiLiveBridge | None = None

    call_sid = ""
    caller_phone = ""

    try:

        logger.info(
            "[Twilio WS] WebSocket connected."
        )

        # ----------------------------------------------------
        # SEND AUDIO TO TWILIO
        # ----------------------------------------------------

        async def send_twilio_json(
            data: dict[str, Any],
        ) -> None:

            await websocket.send_text(
                json.dumps(data)
            )

        # ----------------------------------------------------
        # GET BUSINESS
        # ----------------------------------------------------

        profile = await get_business()

        # ----------------------------------------------------
        # CREATE BRIDGE
        # ----------------------------------------------------

        bridge = GeminiLiveBridge(
            mode="twilio",
            business_profile=profile,

            on_send_twilio_json=(
                send_twilio_json
            ),

            on_transcript=(
                handle_transcript
            ),

            on_interrupt=(
                handle_interrupt
            ),

            on_ready=(
                handle_ready
            ),

            on_call_ended=(
                handle_call_ended
            ),

            caller_name="",
            caller_phone="",
            call_sid="",
            call_channel="phone",
        )

        # ----------------------------------------------------
        # STORE TEMPORARILY
        # ----------------------------------------------------

        # Bridge run() starts Gemini Live.
        bridge_task = asyncio.create_task(
            bridge.run()
        )

        # ----------------------------------------------------
        # RECEIVE TWILIO EVENTS
        # ----------------------------------------------------

        while True:

            try:

                raw_message = (
                    await websocket.receive_text()
                )

            except WebSocketDisconnect:

                logger.info(
                    "[Twilio WS] "
                    "WebSocket disconnected."
                )

                break

            if not raw_message:
                continue

            try:

                event = json.loads(
                    raw_message
                )

            except json.JSONDecodeError:

                logger.warning(
                    "[Twilio WS] "
                    "Invalid JSON received."
                )

                continue

            event_type = event.get(
                "event"
            )

            logger.debug(
                "[Twilio WS] event=%s",
                event_type,
            )

            # ------------------------------------------------
            # CAPTURE CALL DATA
            # ------------------------------------------------

            if event_type == "start":

                start = (
                    event.get("start")
                    or {}
                )

                call_sid = (
                    start.get("callSid")
                    or ""
                )

                custom_parameters = (
                    start.get(
                        "customParameters"
                    )
                    or {}
                )

                caller_phone = (
                    custom_parameters.get(
                        "caller_phone",
                        "",
                    )
                )

                if call_sid:
                    active_bridges[
                        call_sid
                    ] = bridge

                logger.info(
                    "[Twilio WS] START "
                    "call_sid=%s",
                    call_sid,
                )

            # ------------------------------------------------
            # PASS EVENT TO BRIDGE
            # ------------------------------------------------

            await bridge.receive_twilio_event(
                event
            )

            # ------------------------------------------------
            # STOP
            # ------------------------------------------------

            if event_type == "stop":

                logger.info(
                    "[Twilio WS] STOP."
                )

                break

            if bridge.is_closed:
                break

        # ----------------------------------------------------
        # WAIT FOR BRIDGE
        # ----------------------------------------------------

        await bridge_task

    except WebSocketDisconnect:

        logger.info(
            "[Twilio WS] "
            "Client disconnected."
        )

    except Exception:

        logger.exception(
            "[Twilio WS] "
            "WebSocket failed."
        )

    finally:

        if bridge:

            try:
                await bridge.close()
            except Exception:
                logger.exception(
                    "[Twilio WS] "
                    "Bridge close failed."
                )

        if call_sid:
            active_bridges.pop(
                call_sid,
                None,
            )

        logger.info(
            "[Twilio WS] "
            "Connection cleanup completed."
        )


# ============================================================
# BROWSER / WEB SOCKET
# ============================================================


@app.websocket("/ws/receptionist")
async def receptionist_websocket(
    websocket: WebSocket,
):
    """
    Browser-based receptionist testing.

    Browser sends:
        PCM16 16kHz audio

    Bridge sends:
        Gemini PCM16 24kHz audio
    """

    await websocket.accept()

    bridge: GeminiLiveBridge | None = None

    try:

        logger.info(
            "[Web WS] Connected."
        )

        business = await get_business()

        # ----------------------------------------------------
        # SEND AUDIO TO BROWSER
        # ----------------------------------------------------

        async def send_web_audio(
            audio: bytes,
        ) -> None:

            await websocket.send_bytes(
                audio
            )

        # ----------------------------------------------------
        # CREATE BRIDGE
        # ----------------------------------------------------

        bridge = GeminiLiveBridge(
            mode="web",
            business_profile=business,

            on_send_web_audio=(
                send_web_audio
            ),

            on_transcript=(
                handle_transcript
            ),

            on_interrupt=(
                handle_interrupt
            ),

            on_ready=(
                handle_ready
            ),

            on_call_ended=(
                handle_call_ended
            ),

            caller_name="",
            caller_phone="",
            call_sid="web-session",
            call_channel="web",
        )

        # ----------------------------------------------------
        # START GEMINI
        # ----------------------------------------------------

        bridge_task = asyncio.create_task(
            bridge.run()
        )

        # ----------------------------------------------------
        # RECEIVE BROWSER AUDIO
        # ----------------------------------------------------

        while True:

            try:

                message = (
                    await websocket.receive()
                )

            except WebSocketDisconnect:

                logger.info(
                    "[Web WS] "
                    "Disconnected."
                )

                break

            # Browser sends raw PCM bytes.
            if message.get("bytes"):

                audio = message[
                    "bytes"
                ]

                await bridge.receive_web_audio(
                    audio
                )

            # Optional JSON messages.
            elif message.get("text"):

                try:

                    data = json.loads(
                        message["text"]
                    )

                except json.JSONDecodeError:

                    continue

                if data.get("type") == "close":

                    break

            if bridge.is_closed:
                break

        await bridge.close()

        await bridge_task

    except WebSocketDisconnect:

        logger.info(
            "[Web WS] "
            "Client disconnected."
        )

    except Exception:

        logger.exception(
            "[Web WS] "
            "WebSocket failed."
        )

    finally:

        if bridge:

            try:
                await bridge.close()
            except Exception:
                pass

        logger.info(
            "[Web WS] "
            "Cleanup completed."
        )


# ============================================================
# OUTGOING CALL
# ============================================================


@app.post("/outgoing-call")
async def outgoing_call(
    to_number: str,
):
    """
    Start an outgoing Twilio call.

    Example:

        POST /outgoing-call?to_number=+919876543210
    """

    to_number = to_number.strip()

    if not to_number:
        raise HTTPException(
            status_code=400,
            detail="to_number is required.",
        )

    if not to_number.startswith("+"):
        raise HTTPException(
            status_code=400,
            detail=(
                "to_number must be in E.164 format."
            ),
        )

    twilio_phone_number = (
        getattr(
            settings,
            "TWILIO_PHONE_NUMBER",
            None,
        )
        or os.getenv(
            "TWILIO_PHONE_NUMBER",
            "",
        )
    )

    voice_webhook_url = (
        getattr(
            settings,
            "TWILIO_VOICE_WEBHOOK_URL",
            None,
        )
        or os.getenv(
            "TWILIO_VOICE_WEBHOOK_URL",
            "",
        )
    )

    if not twilio_phone_number:
        raise HTTPException(
            status_code=500,
            detail=(
                "TWILIO_PHONE_NUMBER "
                "is not configured."
            ),
        )

    if not voice_webhook_url:
        raise HTTPException(
            status_code=500,
            detail=(
                "TWILIO_VOICE_WEBHOOK_URL "
                "is not configured."
            ),
        )

    try:

        client = get_twilio_client()

        call = client.calls.create(
            to=to_number,
            from_=twilio_phone_number,
            url=voice_webhook_url,
        )

        logger.info(
            "[Twilio] Outgoing call created "
            "sid=%s to=%s",
            call.sid,
            to_number,
        )

        return {
            "success": True,
            "call_sid": call.sid,
            "to": to_number,
            "status": call.status,
        }

    except Exception as exc:

        logger.exception(
            "[Twilio] "
            "Failed to create outgoing call."
        )

        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )


# ============================================================
# CALL STATUS
# ============================================================


@app.post("/api/call-status")
async def call_status(
    call_sid: str,
    call_status: str,
):
    """
    Twilio status callback.
    """

    logger.info(
        "[CallStatus] "
        "call_sid=%s status=%s",
        call_sid,
        call_status,
    )

    return {
        "success": True,
        "call_sid": call_sid,
        "status": call_status,
    }


# ============================================================
# ACTIVE CALL
# ============================================================


@app.get(
    "/api/session/{call_sid}"
)
async def get_session(
    call_sid: str,
):
    """
    Get currently active bridge information.
    """

    bridge = active_bridges.get(
        call_sid
    )

    if not bridge:

        raise HTTPException(
            status_code=404,
            detail="Active call not found.",
        )

    return {
        "call_sid": call_sid,
        "closed": bridge.is_closed,
        "finalized": bridge.is_finalized,
        "duration": bridge.call_duration,
        "transcript": bridge.session_transcript,
    }


# ============================================================
# END CALL
# ============================================================


@app.post(
    "/api/call/{call_sid}/end"
)
async def end_call(
    call_sid: str,
):
    """
    Manually terminate an active receptionist call.
    """

    bridge = active_bridges.get(
        call_sid
    )

    if not bridge:

        raise HTTPException(
            status_code=404,
            detail="Active call not found.",
        )

    await bridge.close()

    return {
        "success": True,
        "call_sid": call_sid,
        "message": "Call termination requested.",
    }


# ============================================================
# STARTUP
# ============================================================


@app.on_event("startup")
async def startup_event():

    logger.info(
        "=========================================="
    )

    logger.info(
        "AI Receptionist starting..."
    )

    logger.info(
        "=========================================="
    )


# ============================================================
# SHUTDOWN
# ============================================================


@app.on_event("shutdown")
async def shutdown_event():

    logger.info(
        "AI Receptionist shutting down..."
    )

    bridges = list(
        active_bridges.values()
    )

    for bridge in bridges:

        try:
            await bridge.close()
        except Exception:
            logger.exception(
                "Failed to close bridge."
            )

    active_bridges.clear()


# ============================================================
# LOCAL DEVELOPMENT
# ============================================================


if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(
            os.getenv(
                "PORT",
                "8000",
            )
        ),
        reload=True,
    )