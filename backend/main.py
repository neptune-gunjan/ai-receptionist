"""
Vox AI Backend
FastAPI + SQLAlchemy Async + Redis + Twilio + Gemini Live
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import sys
import time
import uuid

from contextlib import asynccontextmanager
from datetime import datetime, timezone as _tz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    UploadFile,
    File,
    Form,
    WebSocket,
    WebSocketDisconnect,
)

from fastapi.responses import (
    JSONResponse,
    FileResponse,
    Response,
    StreamingResponse,
)

from fastapi.staticfiles import StaticFiles

from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import (
    select,
    update,
)

from twilio.rest import Client

from cache import cache
from config import settings
from database import (
    AsyncSessionLocal,
    Base,
    engine,
)

from models import (
    Appointment,
    BusinessProfile,
    CallMessage,
    CallSession,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------

_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")

_SANITIZE_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)

_ALLOWED_RESUME_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

_MAX_RESUME_BYTES = 5 * 1024 * 1024

_MAX_NAME_LENGTH = 100
_MAX_JD_LENGTH = 4000
_MAX_RESUME_LENGTH = 8000

_BACKGROUND_TASKS: set[asyncio.Task] = set()

_CAMPAIGN_TASKS: dict[int, asyncio.Task] = {}

_UTC = _tz.utc


def _now() -> datetime:
    return datetime.now(_UTC)


# ---------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s %(message)s",
    )

    if settings.SENTRY_DSN:

        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            traces_sample_rate=0.1,
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


    yield


app = FastAPI(
    title="Vox AI",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------

origins = settings.allowed_origins_list()

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=(origins != ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------

BACKEND_DIR = os.path.dirname(__file__)

FRONTEND_DIST = os.path.join(
    os.path.dirname(BACKEND_DIR),
    "frontend",
    "dist",
)

if os.path.exists(FRONTEND_DIST):

    assets = os.path.join(
        FRONTEND_DIST,
        "assets",
    )

    if os.path.exists(assets):
        app.mount(
            "/assets",
            StaticFiles(directory=assets),
            name="assets",
        )

    app.mount(
        "/static",
        StaticFiles(directory=FRONTEND_DIST),
        name="static",
    )


@app.get("/")
@app.get("/dashboard/")
async def dashboard():

    index = os.path.join(
        FRONTEND_DIST,
        "index.html",
    )

    if os.path.exists(index):
        return FileResponse(index)

    return {
        "status": "ok",
        "message": "Vox AI API running",
    }

# ============================================================
# Helper Functions
# ============================================================

def _validate_e164(number: str) -> bool:
    """
    Validate international phone number.
    Example:
        +919876543210
        +14155552671
    """
    if not number:
        return False

    return bool(_E164_RE.match(number.strip()))


def _sanitize(text: str, max_length: int = 4000) -> str:
    """
    Remove control characters and limit length.
    """

    if not text:
        return ""

    text = _SANITIZE_RE.sub("", text)
    return text.strip()[:max_length]


def _clean_host(host_url: str) -> str:
    """
    Converts:
        https://abcd.ngrok-free.app
    to
        abcd.ngrok-free.app
    """

    if not host_url:
        return ""

    return (
        host_url.strip()
        .replace("https://", "")
        .replace("http://", "")
        .replace("wss://", "")
        .replace("ws://", "")
        .rstrip("/")
    )


def _build_twiml(stream_url: str) -> str:
    """
    Generate Twilio TwiML which connects the call
    to the websocket media stream.
    """

    stream_url = stream_url.replace("&", "&amp;")

    return f"""<?xml version="1.0" encoding="UTF-8"?><Response>
        <Connect>
            <Stream url="{stream_url}" />
        </Connect>
    </Response>"""


async def _rate_limit(
    key: str,
    max_calls: int,
    window_seconds: int,
) -> bool:
    """
    Redis based rate limiter.

    Returns:
        True  -> limit exceeded
        False -> request allowed
    """

    slot = int(time.time() // window_seconds)

    cache_key = f"vox:rl:{key}:{slot}"

    current = await cache.get(cache_key)

    if current is None:
        await cache.set(
            cache_key,
            1,
            timeout=window_seconds * 2,
        )
        return False

    count = await cache.incr(cache_key)

    return count > max_calls


def _get_client_ip(request: Request) -> str:
    """
    Get real client IP.
    """

    forwarded = request.headers.get(
        "x-forwarded-for",
        "",
    )

    if forwarded:
        ips = [
            ip.strip()
            for ip in forwarded.split(",")
            if ip.strip()
        ]

        if ips:
            return ips[0]

    if request.client:
        return request.client.host

    return "unknown"


def _check_api_key(request: Request) -> bool:
    """
    Verify X-VOX-API-KEY header.
    """

    required = settings.VOX_API_KEY.strip()

    if not required:
        return True

    provided = (
        request.headers.get("x-vox-api-key", "")
        or request.query_params.get("api_key", "")
    ).strip()

    return provided == required


async def _is_call_already_active(phone: str) -> bool:
    """
    Prevent duplicate calls.
    """

    return bool(
        await cache.get(
            f"vox:active_call:{phone}"
        )
    )


async def _mark_call_active(phone: str) -> None:
    """
    Mark number as currently active.
    """

    await cache.set(
        f"vox:active_call:{phone}",
        1,
        timeout=60,
    )

    
def _verify_twilio_signature(
    url: str,
    params: dict,
    signature: str,
) -> bool:
    """
    Validate incoming Twilio webhook.
    """

    auth_token = settings.TWILIO_AUTH_TOKEN.strip()

    if not auth_token:

        if settings.DEBUG:
            logger.warning(
                "Skipping Twilio signature validation "
                "(development mode)"
            )
            return True

        logger.error(
            "TWILIO_AUTH_TOKEN missing."
        )
        return False

    try:
        from twilio.request_validator import RequestValidator

        validator = RequestValidator(auth_token)

        return validator.validate(
            url,
            params,
            signature,
        )

    except Exception as exc:

        logger.exception(
            "Twilio signature validation failed: %s",
            exc,
        )

        return False


# ============================================================
# Place Outgoing Call
# ============================================================

async def _place_call(
    *,
    to_number: str,
    from_number: str,
    host_url: str,
    caller_name: str = "Customer",
    business_context: dict | None = None,
    voice_id: str = "priya",
) -> dict:
    """
    Create an outgoing Twilio call for AI Receptionist.

    This function:
        • Creates Twilio Media Stream
        • Stores session in Redis
        • Stores CallSession in PostgreSQL
        • Returns call details
    """

    from chat.agent import (
        DEFAULT_VOICE,
        VOICE_PROFILES,
    )

    if voice_id not in VOICE_PROFILES:
        voice_id = DEFAULT_VOICE

    clean_host = _clean_host(host_url)

    token = str(uuid.uuid4())

    websocket_url = (
        f"wss://{clean_host}/media-stream/{token}"
    )

    twiml = _build_twiml(websocket_url)

    account_sid = settings.TWILIO_ACCOUNT_SID.strip()
    auth_token = settings.TWILIO_AUTH_TOKEN.strip()

    if not account_sid or not auth_token:
        raise RuntimeError(
            "Twilio credentials are missing."
        )

    client = Client(
        account_sid,
        auth_token,
    )

    loop = asyncio.get_running_loop()

    if await _is_call_already_active(to_number):
        raise HTTPException(
            409,
            "Call already active"
        )

    callback_url = (
        f"https://{clean_host}/api/call-status/"
    )

    logger.info(
        "Creating Twilio call -> %s",
        to_number,
    )
    try:
        call = await loop.run_in_executor(
            None,
            lambda: client.calls.create(
                twiml=twiml,
                to=to_number,
                from_=from_number,
                status_callback=callback_url,
                status_callback_method="POST",
            ),
        )
    except Exception as exc:
        logger.exception("Twilio call creation failed: %s", exc)
        raise

    session = {
        "call_type": "receptionist",
        "caller_name": caller_name,
        "phone": to_number,
        "voice_id": voice_id,
        "business_context": business_context or {},
        "call_sid": call.sid,
    }

    await cache.set(
        f"vox:{token}",
        session,
        timeout=3600,
    )

    await cache.set(
        f"vox:call:{call.sid}",
        session,
        timeout=3600,
    )

    await _mark_call_active(to_number)

    try:

        async with AsyncSessionLocal() as db:

            db.add(
                CallSession(
                    call_sid=call.sid,
                    caller_name=caller_name,
                    caller_phone=to_number,
                    call_channel="twilio",
                    call_type="receptionist",
                    session_token=token,
                    session_data=session,
                )
            )

            await db.commit()

    except Exception as exc:

        logger.exception(
            "Unable to save CallSession: %s",
            exc,
        )

    logger.info(
        "Outgoing call created %s",
        call.sid,
    )

    return {
        "status": "success",
        "call_sid": call.sid,
        "session_token": token,
        "stream_url": websocket_url,
    }


# ---------------------------------------------------------------------------
# HTTP routes
# ---------------------------------------------------------------------------

@app.get("/health/")
async def healthcheck():
    print(settings.TWILIO_PHONE_NUMBER)
    print(settings.PUBLIC_URL)
    print(settings.GEMINI_API_KEY[:10])
    return {
    "status": "ok",
    "timestamp": _now().isoformat(),
    "version": "1.0",
}


# ---------------------------------------------------------------------------
# AI Receptionist API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/receptionist/business-profile/")
async def get_business_profile():
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(BusinessProfile).order_by(BusinessProfile.id.asc()))
        profile = res.scalars().first()
        if not profile:
            return {
                "id": None,
                "company_name": "",
                "business_hours": "",
                "address": "",
                "phone_number": "",
                "voice_id": "priya",
                "greeting_message": "",
                "services_and_faqs": {"services": [], "faqs": []},
            }
        return {
            "id": profile.id,
            "company_name": profile.company_name,
            "business_hours": profile.business_hours,
            "address": profile.address,
            "phone_number": profile.phone_number,
            "voice_id": profile.voice_id,
            "greeting_message": profile.greeting_message,
            "services": profile.services or [],
            "faqs":profile.faq or []
        }


@app.post("/api/receptionist/business-profile/")
async def update_business_profile(request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(BusinessProfile).order_by(BusinessProfile.id.asc()))
        profile = res.scalars().first()

        company_name = str(data.get("company_name") or "").strip()
        business_hours = str(data.get("business_hours") or "").strip()
        address = str(data.get("address") or "").strip()
        phone_number = str(data.get("phone_number") or "").strip()
        voice_id = str(data.get("voice_id") or "priya").strip()
        greeting_message = str(data.get("greeting_message") or "").strip()
        services = data.get("services", [])
        faq = data.get("faq", [])

        # if not isinstance(services_and_faqs, dict):
        #     services_and_faqs = {
        #         "services": [],
        #         "faqs": [],
        #     }

        if not profile:
            profile = BusinessProfile(
                company_name=company_name,
                business_hours=business_hours,
                address=address,
                phone_number=phone_number,
                voice_id=voice_id,
                greeting_message=greeting_message,
                services=services,
                faq= faq
            )
            db.add(profile)
        else:
            profile.company_name = company_name
            profile.business_hours = business_hours
            profile.address = address
            profile.phone_number = phone_number
            profile.voice_id = voice_id
            profile.greeting_message = greeting_message
            profile.services = services
            profile.faq = faq

        await db.commit()
        await db.refresh(profile)

        return {
            "status": "success",
            "profile": {
                "id": profile.id,
                "company_name": profile.company_name,
                "business_hours": profile.business_hours,
                "address": profile.address,
                "phone_number": profile.phone_number,
                "voice_id": profile.voice_id,
                "greeting_message": profile.greeting_message,
                "services": profile.services or [],
                "faqs": profile.faq or []
            }
        }


@app.get("/api/receptionist/appointments/")
async def list_appointments(status_filter: str | None = None):
    async with AsyncSessionLocal() as db:
        query = select(Appointment).order_by(Appointment.appointment_time.asc())
        if status_filter:
            query = query.where(Appointment.status == status_filter)
        res = await db.execute(query)
        appointments = res.scalars().all()
        return {
            "total": len(appointments),
            "appointments": [
                {
                    "id": a.id,
                    "call_session_id": a.call_session_id,
                    "customer_name": a.customer_name,
                    "customer_phone": a.customer_phone,
                    "service_type": a.service_type,
                    "appointment_time": a.appointment_time.isoformat() if a.appointment_time else None,
                    "notes": a.notes,
                    "status": a.status,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in appointments
            ]
        }


@app.post("/api/receptionist/appointments/", status_code=201)
async def create_appointment(request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    customer_name = str(data.get("customer_name") or "").strip()
    customer_phone = str(data.get("customer_phone") or "").strip()
    if not customer_name or not customer_phone:
        raise HTTPException(status_code=400, detail="customer_name and customer_phone are required")

    service_type = str(data.get("service_type") or "General Consultation").strip()
    notes = str(data.get("notes") or "").strip()
    raw_time = data.get("appointment_time")
    
    try:
        if isinstance(raw_time, str):
            appt_time = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        else:
            appt_time = _now()
    except Exception:
        appt_time = _now()

    async with AsyncSessionLocal() as db:
        appt = Appointment(
            call_session_id=data.get("call_session_id"),
            customer_name=customer_name,
            customer_phone=customer_phone,
            service_type=service_type,
            appointment_time=appt_time,
            notes=notes,
            status="scheduled",
        )
        db.add(appt)
        await db.commit()
        await db.refresh(appt)

        return {
            "id": appt.id,
            "customer_name": appt.customer_name,
            "customer_phone": appt.customer_phone,
            "service_type": appt.service_type,
            "appointment_time": appt.appointment_time.isoformat() if appt.appointment_time else None,
            "status": appt.status,
        }


@app.put("/api/receptionist/appointments/{appointment_id}/")
async def update_appointment(appointment_id: int, request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(Appointment).where(Appointment.id == appointment_id))
        appt = res.scalars().first()
        if not appt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        if "status" in data:
            appt.status = str(data["status"]).strip()
        if "notes" in data:
            appt.notes = str(data["notes"]).strip()

        await db.commit()
        await db.refresh(appt)

        return {
            "id": appt.id,
            "status": appt.status,
            "notes": appt.notes,
        }


@app.get("/api/receptionist/messages/")
async def list_call_messages(urgency: str | None = None, status_filter: str | None = None):
    async with AsyncSessionLocal() as db:
        query = select(CallMessage).order_by(CallMessage.created_at.desc())
        if urgency:
            query = query.where(CallMessage.urgency == urgency)
        if status_filter:
            query = query.where(CallMessage.status == status_filter)
        res = await db.execute(query)
        messages = res.scalars().all()

        return {
            "total": len(messages),
            "messages": [
                {
                    "id": m.id,
                    "call_session_id": m.call_session_id,
                    "caller_name": m.caller_name,
                    "caller_phone": m.caller_phone,
                    "recipient": m.recipient,
                    "message": m.message,
                    "urgency": m.urgency,
                    "status": m.status,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]
        }


@app.post("/api/receptionist/messages/", status_code=201)
async def create_call_message(request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    caller_name = str(data.get("caller_name") or "").strip()
    message_text = str(data.get("message") or "").strip()
    if not caller_name or not message_text:
        raise HTTPException(status_code=400, detail="caller_name and message are required")

    async with AsyncSessionLocal() as db:
        msg = CallMessage(
            call_session_id=data.get("call_session_id"),
            caller_name=caller_name,
            caller_phone=str(data.get("caller_phone") or "").strip(),
            recipient=str(data.get("recipient") or "Front Desk").strip(),
            message=message_text,
            urgency=str(data.get("urgency") or "normal").strip(),
            status="unread",
        )
        db.add(msg)
        await db.commit()
        await db.refresh(msg)

        return {
            "id": msg.id,
            "caller_name": msg.caller_name,
            "recipient": msg.recipient,
            "message": msg.message,
            "urgency": msg.urgency,
            "status": msg.status,
        }


@app.put("/api/receptionist/messages/{message_id}/")
async def update_call_message(message_id: int, request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(CallMessage).where(CallMessage.id == message_id))
        msg = res.scalars().first()
        if not msg:
            raise HTTPException(status_code=404, detail="Message not found")

        if "status" in data:
            msg.status = str(data["status"]).strip()

        await db.commit()
        await db.refresh(msg)

        return {
            "id": msg.id,
            "status": msg.status,
        }


@app.post("/api/receptionist/call/")
async def initiate_receptionist_call(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}

    caller_name = str(data.get("name") or "Valued Caller").strip()
    caller_phone = str(data.get("phone") or "").strip()
    session_token = str(uuid.uuid4())

    async with AsyncSessionLocal() as db:
        session_row = CallSession(
            caller_name=caller_name,
            caller_phone=caller_phone,
            call_channel="web",
            call_type="receptionist",
            session_token=session_token,
            session_data={"name": caller_name, "phone": caller_phone, "call_type": "receptionist"},
        )
        db.add(session_row)
        await db.commit()
        await db.refresh(session_row)

    await cache.set(
        f"vox:{session_token}",
        {"name": caller_name, "phone": caller_phone, "call_type": "receptionist"},
        timeout=3600,
    )

    host = request.headers.get("host") or "localhost:8000"
    ws_protocol = "wss" if request.url.scheme == "https" else "ws"
    ws_url = f"{ws_protocol}://{host}/ws?token={session_token}"

    return {
        "status": "initiated",
        "session_token": session_token,
        "ws_url": ws_url,
        "caller_name": caller_name,
        "caller_phone": caller_phone,
    }



# ---------------------------------------------------------------------------
# Legacy Candidate Endpoint Forwarder → AI Receptionist Call
# ---------------------------------------------------------------------------
# @app.post("/api/call/")
# async def initiate_call(request: Request):
#     return await initiate_receptionist_call(request)


@app.post("/outgoing-call/")
async def outgoing_call(request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    if await _rate_limit(f"call:{_get_client_ip(request)}", max_calls=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many requests")

    try:
        body = await request.json()
    except Exception:
        body = {}

    to_number = str(request.query_params.get("to_number") or body.get("to_number") or body.get("phone") or "").strip()
    from_number = str(request.query_params.get("from_number") or body.get("from_number") or settings.TWILIO_PHONE_NUMBER).strip()
    host_url = str(request.query_params.get("host_url") or body.get("host_url") or settings.PUBLIC_URL).strip()

    if not to_number or not _validate_e164(to_number):
        raise HTTPException(status_code=400, detail="to_number must be E.164")
    if not from_number:
        raise HTTPException(status_code=400, detail="from_number is required")
    if not host_url or "ngrok_url_here" in host_url:
        raise HTTPException(status_code=400, detail="host_url / PUBLIC_URL not configured")

    try:
        result = await _place_call(
            to_number=to_number,
            from_number=from_number,
            host_url=host_url,
            caller_name=body.get("caller_name", "Customer"),
            business_context=body.get("business_context", {}),
            voice_id=body.get("voice_id", "priya"),
        )
        return result
    except Exception as e:
        logger.error("[Call-Error] %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/call-status/")
async def call_status_webhook(request: Request):
    form = await request.form()
    params = dict(form)

    call_sid = params.get("CallSid", "")
    call_status = params.get("CallStatus", "")

    logger.info(
        "[CallStatus] sid=%s status=%s",
        call_sid,
        call_status,
    )

    signature = request.headers.get("X-Twilio-Signature", "")

    if not _verify_twilio_signature(
        str(request.url),
        dict(await request.form()),
        signature,
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid Twilio Signature",
        )

    if call_sid and call_status == "completed":
        try:
            async with AsyncSessionLocal() as db:
                try:
                    await db.execute(
                        update(CallSession)
                        .where(CallSession.call_sid == call_sid)
                        .values(
                            ended_at=_now(),
                            call_outcome="COMPLETED",
                        )
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    raise
        except Exception:
            logger.exception("Unable to update CallSession")

    return Response(status_code=204)

@app.get("/api/voices/")
async def list_voices():
    from chat.agent import VOICE_PROFILES

    return {
        "voices": [
            {
                "id": voice_id,
                "display_name": voice.get("display_name", voice_id),
                "accent": voice.get("accent", ""),
                "description": voice.get("description", ""),
            }
            for voice_id, voice in VOICE_PROFILES.items()
        ]
    }


import json
from datetime import datetime

from fastapi import HTTPException, Request
from sqlalchemy import text


@app.get("/api/sessions/")
async def list_sessions(
    request: Request,
    limit: int = 50,
    offset: int = 0,
):
    if not _check_api_key(request):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
        )

    limit = min(limit, 200)
    offset = max(offset, 0)

    try:
        async with AsyncSessionLocal() as db:

            # Total sessions
            total = (
                await db.execute(
                    text(
                        "SELECT COUNT(*) FROM call_session"
                    )
                )
            ).scalar_one()

            # Fetch sessions
            result = await db.execute(
                text(
                    """
                    SELECT
                        id,
                        call_sid,
                        caller_name,
                        caller_phone,
                        call_channel,
                        call_type,
                        summary,
                        notes,
                        transcript,
                        session_data,
                        call_outcome,
                        intent_score,
                        created_at,
                        ended_at
                    FROM call_session
                    ORDER BY created_at DESC
                    LIMIT :limit
                    OFFSET :offset
                    """
                ),
                {
                    "limit": limit,
                    "offset": offset,
                },
            )

            rows = result.mappings().all()

        def parse_json(value, default):
            if value is None:
                return default

            if isinstance(value, (dict, list)):
                return value

            if isinstance(value, bytes):
                value = value.decode()

            if not value:
                return default

            try:
                return json.loads(value)
            except Exception:
                return default

        def serialize_datetime(value):
            if value is None:
                return None

            if isinstance(value, datetime):
                return value.isoformat()

            return str(value)

        outcome_counts = {}
        compatibility_counts = {}

        total_score = 0
        score_count = 0

        total_confidence = 0.0
        confidence_count = 0

        sessions = []

        for row in rows:

            summary = parse_json(row["summary"], {})
            notes = parse_json(row["notes"], {})
            transcript = parse_json(row["transcript"], [])
            session_data = parse_json(
                row["session_data"],
                {},
            )

            outcome = (
                row["call_outcome"] or "unknown"
            )

            outcome_counts[outcome] = (
                outcome_counts.get(outcome, 0) + 1
            )

            compatibility = (
                summary.get("compatibility_level")
                if isinstance(summary, dict)
                else None
            ) or "unknown"

            compatibility_counts[compatibility] = (
                compatibility_counts.get(
                    compatibility,
                    0,
                )
                + 1
            )

            if row["intent_score"] is not None:
                total_score += row["intent_score"]
                score_count += 1

            if (
                isinstance(summary, dict)
                and summary.get("confidence")
                is not None
            ):
                total_confidence += float(
                    summary["confidence"]
                )
                confidence_count += 1

            sessions.append(
                {
                    "id": row["id"],
                    "call_sid": row["call_sid"],
                    "caller_name": row["caller_name"],
                    "caller_phone": row["caller_phone"],
                    "call_channel": row["call_channel"],
                    "call_type": row["call_type"],
                    "summary": summary,
                    "notes": notes,
                    "transcript": transcript,
                    "session_data": session_data,
                    "call_outcome": outcome,
                    "intent_score": row["intent_score"],
                    "created_at": serialize_datetime(
                        row["created_at"]
                    ),
                    "ended_at": serialize_datetime(
                        row["ended_at"]
                    ),
                }
            )

        return {
            "status": "success",
            "total_sessions": total,
            "limit": limit,
            "offset": offset,
            "outcome_counts": outcome_counts,
            "compatibility_counts": compatibility_counts,
            "average_score": (
                round(
                    total_score / score_count,
                    1,
                )
                if score_count
                else None
            ),
            "average_confidence": (
                round(
                    total_confidence
                    / confidence_count,
                    2,
                )
                if confidence_count
                else None
            ),
            "sessions": sessions,
        }

    except Exception:
        logger.exception(
            "Failed to fetch sessions"
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch sessions",
        )
    
@app.get("/api/session/{call_sid}/")
async def session_status(call_sid: str, request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(CallSession).where(CallSession.call_sid == call_sid)
                .order_by(CallSession.created_at.desc())
            )
            session = res.scalars().first()
    except Exception:
        raise HTTPException(status_code=500, detail="DB unavailable")

    if not session:
        raise HTTPException(status_code=404, detail="Not found")

    if not session.ended_at:
        if await cache.get(f"vox:ended:{call_sid}"):
            return {"status": "evaluating"}
        return JSONResponse({"status": "pending"}, status_code=202)

    return {
        "status": "complete",
        "call_outcome": session.call_outcome,
        "notes": session.notes,
        "call_summary": session.call_summary
    }


@app.post("/api/call/{call_sid}/end/")
async def end_call(call_sid: str):
    account_sid = settings.TWILIO_ACCOUNT_SID.strip()
    auth_token = settings.TWILIO_AUTH_TOKEN.strip()
    if not (account_sid and auth_token):
        raise HTTPException(status_code=500, detail="Twilio not configured")
    try:
        loop = asyncio.get_running_loop()
        client = Client(account_sid, auth_token)
        await loop.run_in_executor(None, lambda: client.calls(call_sid).update(status="completed"))
        return {"status": "ok"}
    except Exception as e:
        err = str(e)
        if "20404" in err or "not found" in err.lower():
            raise HTTPException(status_code=404, detail="Call not found")
        raise HTTPException(status_code=500, detail="Failed to end call")



# ---------------------------------------------------------------------------
# WebSocket — Twilio Media Stream
# ---------------------------------------------------------------------------

class _FinalizeConsumer:
    async def send_recap(self):
        logger.info("Receptionist session finished")


async def _twilio_websocket_handler(
    websocket: WebSocket,
    token: str = "",
):
    """
    Twilio Media Stream WebSocket handler
    Connects Twilio audio stream with Gemini Live AI receptionist.
    """

    CONTROL_RE = re.compile(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
    )

    if not token:
        token = websocket.query_params.get("token", "")

    session = {}

    # --------------------------------------------------
    # Restore Session
    # --------------------------------------------------

    if token:

        session = await cache.get(
            f"vox:{token}"
        ) or {}

        if not session:

            try:
                async with AsyncSessionLocal() as db:

                    result = await db.execute(
                        select(CallSession)
                        .where(
                            CallSession.session_token == token
                        )
                    )

                    row = result.scalars().first()

                    if row and row.session_data:
                        session = dict(
                            row.session_data
                        )

            except Exception:
                logger.exception(
                    "Session restore failed"
                )


    if not session:

        await websocket.accept()

        await websocket.close(
            code=4401,
            reason="Invalid session"
        )

        return


    await websocket.accept()


    # --------------------------------------------------
    # Helpers
    # --------------------------------------------------

    def clean(
        value: str,
        limit: int = 200
    ) -> str:

        return CONTROL_RE.sub(
            "",
            str(value or "").strip()
        )[:limit]


    # --------------------------------------------------
    # Imports
    # --------------------------------------------------

    from chat.agent import (
        DEFAULT_VOICE,
        VOICE_PROFILES,
    )

    from chat.gemini_bridge import (
        GeminiLiveBridge
    )


    # --------------------------------------------------
    # Session Data
    # --------------------------------------------------

    caller_name = clean(
        session.get("caller_name")
        or session.get("name")
        or "Customer"
    )

    caller_phone = clean(
        session.get("phone")
        or ""
    )


    call_sid = clean(
        session.get("call_sid")
        or ""
    )


    voice_id = clean(
        session.get("voice_id")
        or DEFAULT_VOICE
    )


    if voice_id not in VOICE_PROFILES:

        voice_id = DEFAULT_VOICE


    logger.info(
        "Twilio websocket started | SID=%s | Caller=%s",
        call_sid,
        caller_name
    )


    # --------------------------------------------------
    # Load Business Profile
    # --------------------------------------------------

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            select(BusinessProfile)
            .order_by(
                BusinessProfile.id.asc()
            )
        )

        business_profile = result.scalars().first()



    if not business_profile:

        logger.error(
            "Business profile missing"
        )

        await websocket.close(
            code=4500,
            reason="Business profile missing"
        )

        return



    # --------------------------------------------------
    # Twilio Send Callback
    # --------------------------------------------------

    async def send_twilio(payload: dict):

        try:

            await websocket.send_json(
                payload
            )

        except Exception as exc:

            logger.error(
                "Twilio send failed: %s",
                exc
            )



    # --------------------------------------------------
    # Call End Callback
    # --------------------------------------------------

    async def on_call_ended(summary=None, transcript=None):
        logger.info("Call ended: %s", call_sid)

        if call_sid:
            await cache.set(
                f"vox:ended:{call_sid}",
                True,
                timeout=3600,
            )

        try:
            async with AsyncSessionLocal() as db:

                result = await db.execute(
                    select(CallSession).where(
                        CallSession.call_sid == call_sid
                    )
                )

                session = result.scalars().first()

                if not session:
                    logger.warning(
                        "CallSession not found for %s",
                        call_sid,
                    )
                    return

                session.ended_at = _now()

                session.call_outcome = (
                    summary.get("call_outcome", "COMPLETED")
                    if isinstance(summary, dict)
                    else "COMPLETED"
                )

                import json

                safe_summary = json.loads(
                    json.dumps(
                        summary if isinstance(summary, dict) else {},
                        default=str,
                    )
                )

                session.summary = safe_summary

                session.call_summary = (
                    summary.get("summary", "")
                    if isinstance(summary, dict)
                    else ""
                )

                session.notes = {
                    "transcript": transcript or []
                }

                if (
                    isinstance(summary, dict)
                    and "score" in summary
                ):
                    session.intent_score = summary["score"]

                await db.commit()

                logger.info(
                    "CallSession updated successfully."
                )

        except Exception:
            logger.exception(
                "Unable to save finalized session"
            )
    # --------------------------------------------------
    # Gemini Bridge
    # --------------------------------------------------

    bridge = GeminiLiveBridge(

        mode="twilio",

        business_profile=business_profile,

        on_send_twilio_json=send_twilio,

        on_call_ended=on_call_ended,

        finalize_consumer=_FinalizeConsumer(),

        caller_name=caller_name,

        caller_phone=caller_phone,

        call_sid=call_sid,

        call_channel="twilio",

    )


    bridge_task = asyncio.create_task(
        bridge.run()
    )


    # --------------------------------------------------
    # Receive Twilio Events
    # --------------------------------------------------
    try:
        async for message in websocket.iter_text():

            logger.info("Raw WebSocket message: %s", message)

            try:
                event = json.loads(message)

                event_type = event.get("event")

                logger.info("Received Twilio event: %s", event_type)

                if event_type == "start":
                    logger.info("Start event: %s", event)

                elif event_type == "media":
                    logger.debug("Received media packet")

                elif event_type == "stop":
                    logger.info("Stop event received")

                await bridge.receive_twilio_event(event)

            except json.JSONDecodeError:
                logger.warning("Invalid JSON received: %s", message)

    except WebSocketDisconnect:
        logger.info("Twilio websocket disconnected")

    except Exception as exc:
        logger.exception("WebSocket error: %s", exc)


    finally:
        # Close Gemini bridge

        try:

            await bridge.close()

        except Exception:

            logger.exception(
                "Bridge close failed"
            )


        if call_sid:

            await cache.set(
                f"vox:ended:{call_sid}",
                True,
                timeout=3600,
            )


        if not bridge_task.done():

            try:

                await asyncio.wait_for(
                    bridge_task,
                    timeout=30
                )

            except asyncio.TimeoutError:

                logger.warning(
                    "Bridge timeout, cancelling"
                )

                bridge_task.cancel()


            except asyncio.CancelledError:

                pass

                          
app.add_api_websocket_route("/ws", _twilio_websocket_handler)
app.add_api_websocket_route("/ws/", _twilio_websocket_handler)
app.add_api_websocket_route("/media-stream/{token}", _twilio_websocket_handler)
app.add_api_websocket_route("/ws/media-stream/{token}", _twilio_websocket_handler)


_E164_NORM_RE = re.compile(r"[\s\-\(\)\.\+]")


def _normalize_phone(raw: str) -> str:
    phone = _E164_NORM_RE.sub("", str(raw or "").strip())
    if not phone:
        return raw
    if re.match(r"^\+?91[6-9]\d{9}$", phone):
        return f"+91{phone[-10:]}"
    if re.match(r"^[6-9]\d{9}$", phone):
        return f"+91{phone}"
    if re.match(r"^\d{10}$", phone):
        return f"+1{phone}"
    if re.match(r"^\+?1\d{10}$", phone):
        return f"+1{phone[-10:]}"
    if raw.strip().startswith("+") and re.match(r"^\d{7,14}$", phone):
        return f"+{phone}"
    return raw


def _validate_candidates(rows: list[dict]) -> dict:
    valid, invalid, duplicates = [], [], []
    seen: set[str] = set()
    for row in rows:
        name = str(row.get("name") or "").strip()
        raw_phone = str(row.get("phone") or "").strip()
        if not name and not raw_phone:
            continue
        phone = _normalize_phone(raw_phone)
        error = None
        if not name:
            error = "Missing name"
        elif not raw_phone:
            error = "Missing phone number"
        elif not _E164_RE.match(phone):
            error = f"Invalid phone: {raw_phone}"
        entry = {"name": name, "phone": phone, "raw_phone": raw_phone}
        if error:
            invalid.append({**entry, "error": error})
        elif phone in seen:
            duplicates.append({**entry, "error": "Duplicate phone number"})
        else:
            seen.add(phone)
            valid.append(entry)
    return {"valid": valid, "invalid": invalid, "duplicates": duplicates}

