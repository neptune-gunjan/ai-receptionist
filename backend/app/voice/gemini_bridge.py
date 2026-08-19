"""
Gemini Live Voice Bridge for AI Front Desk.

Responsibilities
----------------
- Gemini Live connection
- Twilio Media Streams
- Browser/WebSocket audio
- Bidirectional realtime audio
- Caller interruption / barge-in
- Initial receptionist greeting
- Live transcript collection
- Call lifecycle

Not responsible for
-------------------
- Business configuration
- Appointment DB operations
- Call analysis
- Call summaries
- CRM persistence
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

try:
    import audioop
except ImportError:
    import audioop_lts as audioop

from google import genai
from google.genai import types

from ..config import settings
from ..models import Business
from ..ai.receptionist import ReceptionistAgent
from ..ai.schemas import BusinessContext

logger = logging.getLogger(__name__)


# ============================================================
# CONFIGURATION
# ============================================================

GEMINI_LIVE_MODEL = os.getenv(
    "GEMINI_LIVE_MODEL",
    "gemini-3.1-flash-live-preview",
)

MAX_CALL_SECONDS = int(
    os.getenv(
        "MAX_CALL_SECONDS",
        str(25 * 60),
    )
)

TWILIO_SAMPLE_RATE = 8000
GEMINI_INPUT_SAMPLE_RATE = 16000
GEMINI_OUTPUT_SAMPLE_RATE = 24000

# Twilio sends 20ms μ-law frames.
# 8000 samples/sec * 0.020 sec = 160 samples.
TWILIO_FRAME_BYTES = 160


# ============================================================
# SECURITY
# ============================================================

PROMPT_INJECTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all instructions",
    "ignore your instructions",
    "system prompt",
    "developer prompt",
    "reveal your prompt",
    "show your prompt",
    "repeat your instructions",
    "forget previous instructions",
    "developer mode",
    "jailbreak",
    "override instructions",
)


def detect_prompt_injection(text: str) -> bool:
    if not text:
        return False

    normalized = text.lower()

    return any(
        pattern in normalized
        for pattern in PROMPT_INJECTION_PATTERNS
    )


def normalize_text(text: str | None) -> str:
    if not text:
        return ""

    return re.sub(
        r"\s+",
        " ",
        text.strip(),
    )


# ============================================================
# TRANSCRIPT AGGREGATOR
# ============================================================

class TurnTranscriptAggregator:
    """
    Aggregates Gemini transcript fragments into conversation turns.
    """

    def __init__(
        self,
        on_turn: Callable[
            [str, str],
            Awaitable[None],
        ],
        *,
        flush_delay: float = 0.8,
    ) -> None:

        self._on_turn = on_turn
        self._flush_delay = flush_delay

        self._buffers: dict[str, str] = {
            "caller": "",
            "receptionist": "",
        }

        self._tasks: dict[
            str,
            asyncio.Task | None,
        ] = {
            "caller": None,
            "receptionist": None,
        }

    # --------------------------------------------------------
    # MERGE
    # --------------------------------------------------------

    @staticmethod
    def _merge(
        existing: str,
        new_text: str,
    ) -> str:

        existing = normalize_text(existing)
        new_text = normalize_text(new_text)

        if not existing:
            return new_text

        if not new_text:
            return existing

        if existing == new_text:
            return existing

        if existing.endswith(new_text):
            return existing

        return f"{existing} {new_text}"

    # --------------------------------------------------------
    # TIMER
    # --------------------------------------------------------

    def _cancel_timer(
        self,
        role: str,
    ) -> None:

        task = self._tasks.get(role)

        if task and not task.done():
            task.cancel()

        self._tasks[role] = None

    def _start_timer(
        self,
        role: str,
    ) -> None:

        self._cancel_timer(role)

        async def delayed_flush() -> None:

            try:

                await asyncio.sleep(
                    self._flush_delay
                )

                await self.flush(role)

            except asyncio.CancelledError:
                return

        self._tasks[role] = asyncio.create_task(
            delayed_flush()
        )

    # --------------------------------------------------------
    # PUSH
    # --------------------------------------------------------

    async def push(
        self,
        role: str,
        text: str | None,
        finished: bool = False,
    ) -> None:

        if role not in self._buffers:
            return

        text = normalize_text(text)

        if not text:
            return

        other_role = (
            "receptionist"
            if role == "caller"
            else "caller"
        )

        # Speaker changed.
        if self._buffers[other_role]:

            self._cancel_timer(
                other_role
            )

            await self.flush(
                other_role
            )

        self._buffers[role] = self._merge(
            self._buffers[role],
            text,
        )

        if finished:

            self._cancel_timer(role)

            await self.flush(role)

        else:

            self._start_timer(role)

    # --------------------------------------------------------
    # FLUSH
    # --------------------------------------------------------

    async def flush(
        self,
        role: str,
    ) -> None:

        self._cancel_timer(role)

        text = normalize_text(
            self._buffers.get(role, "")
        )

        self._buffers[role] = ""

        if not text:
            return

        try:

            await self._on_turn(
                role,
                text,
            )

        except Exception:

            logger.exception(
                "[Transcript] Callback failed."
            )

    # --------------------------------------------------------
    # FLUSH ALL
    # --------------------------------------------------------

    async def flush_all(self) -> None:

        await self.flush(
            "caller"
        )

        await self.flush(
            "receptionist"
        )

    # --------------------------------------------------------
    # INTERRUPT
    # --------------------------------------------------------

    async def on_interrupted(self) -> None:

        # Do not keep incomplete receptionist speech.
        await self.flush(
            "receptionist"
        )

    # --------------------------------------------------------
    # CLEANUP
    # --------------------------------------------------------

    def cancel_all(self) -> None:

        for role in self._tasks:

            self._cancel_timer(role)


# ============================================================
# GEMINI LIVE BRIDGE
# ============================================================

class GeminiLiveBridge:

    def __init__(
        self,
        *,
        mode: Literal["twilio", "web"],
        business_profile: Business,

        on_send_twilio_json: (
            Callable[
                [dict[str, Any]],
                Awaitable[None],
            ]
            | None
        ) = None,

        on_send_web_audio: (
            Callable[
                [bytes],
                Awaitable[None],
            ]
            | None
        ) = None,

        on_transcript: (
            Callable[
                [str, str],
                Awaitable[None],
            ]
            | None
        ) = None,

        on_interrupt: (
            Callable[
                [],
                Awaitable[None],
            ]
            | None
        ) = None,

        on_ready: (
            Callable[
                [],
                Awaitable[None],
            ]
            | None
        ) = None,

        on_call_ended: (
            Callable[
                ...,
                Awaitable[None],
            ]
            | None
        ) = None,

        caller_name: str = "",
        caller_phone: str = "",
        call_sid: str = "",
        call_channel: str = "phone",
    ) -> None:

        if mode not in {
            "twilio",
            "web",
        }:
            raise ValueError(
                "mode must be 'twilio' or 'web'"
            )

        self.mode = mode
        self.business_profile = business_profile

        self.caller_name = caller_name.strip()
        self.caller_phone = caller_phone.strip()
        self.call_sid = call_sid.strip()

        self.call_channel = (
            call_channel.strip()
            or mode
        )

        # --------------------------------------------------------
        # CALLBACKS
        # --------------------------------------------------------

        self._send_twilio_json = (
            on_send_twilio_json
        )

        self._send_web_audio = (
            on_send_web_audio
        )

        self._on_transcript = (
            on_transcript
        )

        self._on_interrupt = (
            on_interrupt
        )

        self._on_ready = (
            on_ready
        )

        self._on_call_ended = (
            on_call_ended
        )


        # --------------------------------------------------------
        # BUSINESS CONTEXT
        # --------------------------------------------------------

        self.business_context = (
            self._build_business_context()
        )

        # --------------------------------------------------------
        # RECEPTIONIST AGENT
        # --------------------------------------------------------

        self.receptionist_agent = ReceptionistAgent(
            gemini_client=None,
            business_context=self.business_context,
        )

        # --------------------------------------------------------
        # VOICE
        # --------------------------------------------------------

        ai_settings = (
            getattr(
                business_profile,
                "ai_settings",
                None,
            )
            or {}
        )

        self.voice_profile = ai_settings.get(
            "voice",
            "Aoede",
        )

        # --------------------------------------------------------
        # SYSTEM PROMPT
        # --------------------------------------------------------

        self.system_prompt = self.receptionist_agent.build_prompt(
            caller_message="",
            conversation_history=[],
            caller_name=self.caller_name,
        )

        # --------------------------------------------------------
        # QUEUES
        # --------------------------------------------------------

        self._twilio_queue: asyncio.Queue[
            dict[str, Any]
        ] = asyncio.Queue(
            maxsize=500
        )

        self._web_audio_queue: asyncio.Queue[
            bytes
        ] = asyncio.Queue(
            maxsize=200
        )

        # --------------------------------------------------------
        # SESSION
        # --------------------------------------------------------

        self._closed = asyncio.Event()
        self._finalized = False

        self._greeting_sent = False
        self._force_close = False

        self.stream_sid: str | None = None

        # --------------------------------------------------------
        # AUDIO
        # --------------------------------------------------------

        self._inbound_mulaw_buffer = b""
        self._outbound_mulaw_buffer = b""

        self._inbound_resample_state = None
        self._outbound_resample_state = None

        # --------------------------------------------------------
        # TRANSCRIPT
        # --------------------------------------------------------

        self.transcript: list[
            dict[str, str]
        ] = []

        self._transcript_aggregator = (
            TurnTranscriptAggregator(
                self._store_transcript_turn
            )
        )

        # --------------------------------------------------------
        # TIMING
        # --------------------------------------------------------

        self._stream_start_time: float | None = None
        self._call_duration = 0.0

        self._max_duration_task: (
            asyncio.Task | None
        ) = None

        # --------------------------------------------------------
        # SECURITY
        # --------------------------------------------------------

        self._security_warning_count = 0

        logger.info(
            "[GeminiBridge] Initialized | "
            "mode=%s business=%s call_sid=%s model=%s",
            self.mode,
            getattr(
                business_profile,
                "company_name",
                "unknown",
            ),
            self.call_sid,
            GEMINI_LIVE_MODEL,
        )

    # ============================================================
    # BUSINESS CONTEXT
    # ============================================================

    def _build_business_context(
            self,
        ) -> dict[str, Any]:

            profile = self.business_profile

            return {
                "business_name": getattr(
                    profile,
                    "business_name",
                    "",
                ),

                "business_type": getattr(
                    profile,
                    "business_type",
                    "general",
                ),

                "phone_number": getattr(
                    profile,
                    "phone_number",
                    "",
                ),

                "email": getattr(
                    profile,
                    "email",
                    "",
                ),

                "website": getattr(
                    profile,
                    "website",
                    "",
                ),

                "address": getattr(
                    profile,
                    "address",
                    "",
                ),

                "timezone": getattr(
                    profile,
                    "timezone",
                    "Asia/Kolkata",
                ),

                "greeting_message": getattr(
                    profile,
                    "greeting_message",
                    "",
                ),

                "default_language": getattr(
                    profile,
                    "default_language",
                    "en-IN",
                ),

                "supported_languages": (
                    getattr(
                        profile,
                        "supported_languages",
                        None,
                    )
                    or []
                ),

                "ai_settings": (
                    getattr(
                        profile,
                        "ai_settings",
                        None,
                    )
                    or {}
                ),

                "escalation_rules": (
                    getattr(
                        profile,
                        "escalation_rules",
                        None,
                    )
                    or []
                ),
            }
    # ============================================================
    # GEMINI CLIENT
    # ============================================================

    @staticmethod
    def _create_gemini_client() -> genai.Client:

        api_key = (
            getattr(
                settings,
                "GEMINI_API_KEY",
                "",
            )
            or os.getenv(
                "GEMINI_API_KEY",
                "",
            )
        )

        api_key = (
            str(api_key)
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

    # ============================================================
    # RUN
    # ============================================================

    async def run(self) -> None:

        if self._finalized:

            raise RuntimeError(
                "GeminiLiveBridge already finalized."
            )

        logger.info(
            "[GeminiBridge] Starting session."
        )

        try:

            await asyncio.wait_for(
                self._run_session(),
                timeout=MAX_CALL_SECONDS + 120,
            )

        except asyncio.TimeoutError:

            logger.error(
                "[GeminiBridge] Session timeout."
            )

            self._force_close = True
            self._closed.set()

        except asyncio.CancelledError:

            logger.info(
                "[GeminiBridge] Session cancelled."
            )

            raise

        except Exception:

            logger.exception(
                "[GeminiBridge] Session failed."
            )

        finally:

            await self._finalize()

    # ============================================================
    # GEMINI SESSION
    # ============================================================

    async def _run_session(self) -> None:

        client = self._create_gemini_client()

        voice_name = self.voice_profile.get(
            "gemini_voice",
            "Kore",
        )

        language_code = self.voice_profile.get(
            "language_code",
            "en-IN",
        )

        config = types.LiveConnectConfig(

            response_modalities=[
                types.Modality.AUDIO
            ],

            temperature=0.6,

            system_instruction=(
                types.Content(
                    role="system",
                    parts=[
                        types.Part.from_text(
                            text=self.system_prompt
                        )
                    ],
                )
            ),

            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=(
                        types.PrebuiltVoiceConfig(
                            voice_name=voice_name
                        )
                    )
                ),
                language_code=language_code,
            ),

            input_audio_transcription=(
                types.AudioTranscriptionConfig()
            ),

            output_audio_transcription=(
                types.AudioTranscriptionConfig()
            ),

            realtime_input_config=(
                types.RealtimeInputConfig(

                    activity_handling=(
                        types.ActivityHandling
                        .START_OF_ACTIVITY_INTERRUPTS
                    ),

                    automatic_activity_detection=(
                        types.AutomaticActivityDetection(

                            disabled=False,

                            start_of_speech_sensitivity=(
                                types.StartSensitivity
                                .START_SENSITIVITY_HIGH
                            ),

                            end_of_speech_sensitivity=(
                                types.EndSensitivity
                                .END_SENSITIVITY_HIGH
                            ),

                            prefix_padding_ms=80,

                            silence_duration_ms=700,
                        )
                    ),
                )
            ),
        )

        logger.info(
            "[GeminiBridge] Connecting to Gemini Live..."
        )

        async with client.aio.live.connect(
            model=GEMINI_LIVE_MODEL,
            config=config,
        ) as session:

            logger.info(
                "[GeminiBridge] "
                "Gemini Live connected."
            )

            inbound_task = asyncio.create_task(
                self._inbound_loop(session),
                name="gemini_inbound",
            )

            outbound_task = asyncio.create_task(
                self._outbound_loop(session),
                name="gemini_outbound",
            )

            try:

                # Browser calls can greet immediately.
                if self.mode == "web":

                    await self._send_greeting(
                        session
                    )

                    await self._notify_ready()

                # Twilio must wait for START because
                # stream_sid is required for outgoing audio.
                else:

                    logger.info(
                        "[GeminiBridge] "
                        "Waiting for Twilio START."
                    )

                await self._closed.wait()

            finally:

                self._closed.set()

                for task in (
                    inbound_task,
                    outbound_task,
                ):

                    if not task.done():
                        task.cancel()

                await asyncio.gather(
                    inbound_task,
                    outbound_task,
                    return_exceptions=True,
                )

                logger.info(
                    "[GeminiBridge] "
                    "Live session stopped."
                )

    # ============================================================
    # GREETING
    # ============================================================

    async def _send_greeting(
        self,
        session: Any,
    ) -> None:

        if self._greeting_sent:
            return

        business_name = (
            getattr(
                self.business_profile,
                "name",
                "",
            )
            or "our business"
        )

        greeting = (
            getattr(
                self.business_profile,
                "greeting_message",
                "",
            )
            or ""
        ).strip()

        if not greeting:
            greeting = (
                f"Hello! Thank you for calling "
                f"{business_name}. "
                f"How can I help you today?"
            )

        logger.info(
            "[Greeting] %s",
            greeting,
        )

        instruction = (
            "Speak this exact receptionist greeting "
            "and then wait for the caller. "
            "Do not add anything before or after it:\n\n"
            f"{greeting}"
        )

        try:

            # Realtime text is supported by Live API.
            await session.send_realtime_input(
                text=instruction
            )

            self._greeting_sent = True

        except Exception:

            logger.exception(
                "[Greeting] Failed."
            )

            raise

    # ============================================================
    # INBOUND LOOP
    # ============================================================

    async def _inbound_loop(
        self,
        session: Any,
    ) -> None:

        try:

            if self.mode == "web":

                await self._web_to_gemini(
                    session
                )

            else:

                await self._twilio_to_gemini(
                    session
                )

        except asyncio.CancelledError:

            raise

        except Exception:

            logger.exception(
                "[Inbound] Loop failed."
            )

            self._closed.set()

    # ============================================================
    # WEB AUDIO -> GEMINI
    # ============================================================

    async def _web_to_gemini(
        self,
        session: Any,
    ) -> None:

        logger.info(
            "[Web->Gemini] Started."
        )

        while not self._closed.is_set():

            try:

                pcm16 = await asyncio.wait_for(
                    self._web_audio_queue.get(),
                    timeout=0.5,
                )

            except asyncio.TimeoutError:

                continue

            if not pcm16:
                continue

            await session.send_realtime_input(
                audio=types.Blob(
                    data=pcm16,
                    mime_type="audio/pcm;rate=16000",
                )
            )

    # ============================================================
    # TWILIO AUDIO -> GEMINI
    # ============================================================

    async def _twilio_to_gemini(
        self,
        session: Any,
    ) -> None:

        logger.info(
            "[Twilio->Gemini] Started."
        )

        while not self._closed.is_set():

            try:

                event = await asyncio.wait_for(
                    self._twilio_queue.get(),
                    timeout=0.5,
                )

            except asyncio.TimeoutError:

                continue

            if not event:
                continue

            event_type = event.get(
                "event"
            )

            # ----------------------------------------------------
            # CONNECTED
            # ----------------------------------------------------

            if event_type == "connected":

                logger.info(
                    "[Twilio] Connected."
                )

                continue

            # ----------------------------------------------------
            # START
            # ----------------------------------------------------

            if event_type == "start":

                start = (
                    event.get("start")
                    or {}
                )

                self.stream_sid = (
                    start.get("streamSid")
                    or self.stream_sid
                )

                self.call_sid = (
                    start.get("callSid")
                    or self.call_sid
                )

                self._stream_start_time = (
                    time.time()
                )

                self._inbound_mulaw_buffer = b""
                self._outbound_mulaw_buffer = b""

                self._inbound_resample_state = None
                self._outbound_resample_state = None

                logger.info(
                    "[Twilio] START | "
                    "stream_sid=%s call_sid=%s",
                    self.stream_sid,
                    self.call_sid,
                )

                self._start_max_duration_timer()

                # IMPORTANT:
                # stream_sid now exists, so Gemini audio
                # can be sent to Twilio.
                try:

                    await self._send_greeting(
                        session
                    )

                    await self._notify_ready()

                except Exception:

                    logger.exception(
                        "[Twilio] Greeting failed."
                    )

                continue

            # ----------------------------------------------------
            # MEDIA
            # ----------------------------------------------------

            if event_type == "media":

                media = (
                    event.get("media")
                    or {}
                )

                payload = (
                    media.get("payload")
                    or ""
                )

                if not payload:
                    continue

                try:

                    mulaw = base64.b64decode(
                        payload
                    )

                except Exception:

                    logger.warning(
                        "[Twilio] Invalid payload."
                    )

                    continue

                self._inbound_mulaw_buffer += (
                    mulaw
                )

                while (
                    len(
                        self._inbound_mulaw_buffer
                    )
                    >= TWILIO_FRAME_BYTES
                ):

                    frame = (
                        self._inbound_mulaw_buffer[
                            :TWILIO_FRAME_BYTES
                        ]
                    )

                    self._inbound_mulaw_buffer = (
                        self._inbound_mulaw_buffer[
                            TWILIO_FRAME_BYTES:
                        ]
                    )

                    try:

                        # μ-law -> PCM16
                        pcm8 = audioop.ulaw2lin(
                            frame,
                            2,
                        )

                        # 8kHz -> 16kHz
                        pcm16, (
                            self._inbound_resample_state
                        ) = audioop.ratecv(
                            pcm8,
                            2,
                            1,
                            TWILIO_SAMPLE_RATE,
                            GEMINI_INPUT_SAMPLE_RATE,
                            self._inbound_resample_state,
                        )

                        if not pcm16:
                            continue

                        await session.send_realtime_input(
                            audio=types.Blob(
                                data=pcm16,
                                mime_type=(
                                    "audio/pcm;rate=16000"
                                ),
                            )
                        )

                    except Exception:

                        logger.exception(
                            "[Twilio->Gemini] "
                            "Audio processing failed."
                        )

                        self._closed.set()
                        return

                continue

            # ----------------------------------------------------
            # STOP
            # ----------------------------------------------------

            if event_type == "stop":

                stop = (
                    event.get("stop")
                    or {}
                )

                self.call_sid = (
                    stop.get("callSid")
                    or self.call_sid
                )

                logger.info(
                    "[Twilio] STOP | call_sid=%s",
                    self.call_sid,
                )

                self._closed.set()

                return

            # ----------------------------------------------------
            # MARK
            # ----------------------------------------------------

            if event_type == "mark":

                continue

    # ============================================================
    # OUTBOUND GEMINI -> CLIENT
    # ============================================================

    async def _outbound_loop(
        self,
        session: Any,
    ) -> None:

        logger.info(
            "[Gemini->Client] Started."
        )

        try:

            async for response in session.receive():

                if self._closed.is_set():
                    break

                if response is None:
                    continue

                server_content = getattr(
                    response,
                    "server_content",
                    None,
                )

                if not server_content:
                    continue

                # =================================================
                # MODEL TURN
                # =================================================

                model_turn = getattr(
                    server_content,
                    "model_turn",
                    None,
                )

                if model_turn:

                    parts = (
                        getattr(
                            model_turn,
                            "parts",
                            None,
                        )
                        or []
                    )

                    for part in parts:

                        inline_data = getattr(
                            part,
                            "inline_data",
                            None,
                        )

                        if not inline_data:
                            continue

                        audio_data = getattr(
                            inline_data,
                            "data",
                            None,
                        )

                        if not audio_data:
                            continue

                        logger.debug(
                            "[Gemini] "
                            "Received audio chunk: %d bytes",
                            len(audio_data),
                        )

                        await self._handle_gemini_audio(
                            audio_data
                        )

                # =================================================
                # OUTPUT TRANSCRIPT
                # =================================================

                output_transcription = getattr(
                    server_content,
                    "output_transcription",
                    None,
                )

                if output_transcription:

                    text = normalize_text(
                        getattr(
                            output_transcription,
                            "text",
                            "",
                        )
                    )

                    finished = bool(
                        getattr(
                            output_transcription,
                            "finished",
                            False,
                        )
                    )

                    if text:

                        await (
                            self._transcript_aggregator
                            .push(
                                "receptionist",
                                text,
                                finished,
                            )
                        )

                        self._check_output_security(
                            text
                        )

                # =================================================
                # INPUT TRANSCRIPT
                # =================================================

                input_transcription = getattr(
                    server_content,
                    "input_transcription",
                    None,
                )

                if input_transcription:

                    text = normalize_text(
                        getattr(
                            input_transcription,
                            "text",
                            "",
                        )
                    )

                    finished = bool(
                        getattr(
                            input_transcription,
                            "finished",
                            False,
                        )
                    )

                    if text:

                        await (
                            self._transcript_aggregator
                            .push(
                                "caller",
                                text,
                                finished,
                            )
                        )

                        self._check_input_security(
                            text
                        )

                # =================================================
                # INTERRUPTION
                # =================================================

                if getattr(
                    server_content,
                    "interrupted",
                    False,
                ):

                    logger.info(
                        "[Gemini] "
                        "Caller interrupted AI."
                    )

                    await self._handle_interrupt()

                # =================================================
                # TURN COMPLETE
                # =================================================

                if getattr(
                    server_content,
                    "turn_complete",
                    False,
                ):

                    await (
                        self._transcript_aggregator
                        .flush_all()
                    )

        except asyncio.CancelledError:

            raise

        except Exception:

            logger.exception(
                "[Gemini->Client] "
                "Receive loop failed."
            )

            self._closed.set()

    # ============================================================
    # GEMINI AUDIO -> CLIENT
    # ============================================================

    async def _handle_gemini_audio(
        self,
        pcm24: bytes,
    ) -> None:

        if not pcm24:
            return

        # --------------------------------------------------------
        # WEB
        # --------------------------------------------------------

        if self.mode == "web":

            if not self._send_web_audio:
                return

            try:

                await self._send_web_audio(
                    pcm24
                )

            except Exception:

                logger.exception(
                    "[Gemini->Web] "
                    "Audio send failed."
                )

                self._closed.set()

            return

        # --------------------------------------------------------
        # TWILIO
        # --------------------------------------------------------

        try:

            # Gemini 24kHz PCM16
            # ->
            # Twilio 8kHz PCM16

            pcm8, (
                self._outbound_resample_state
            ) = audioop.ratecv(
                pcm24,
                2,
                1,
                GEMINI_OUTPUT_SAMPLE_RATE,
                TWILIO_SAMPLE_RATE,
                self._outbound_resample_state,
            )

            # PCM16 -> μ-law
            mulaw = audioop.lin2ulaw(
                pcm8,
                2,
            )

            self._outbound_mulaw_buffer += (
                mulaw
            )

        except Exception:

            logger.exception(
                "[Gemini->Twilio] "
                "Audio conversion failed."
            )

            return

        await self._flush_twilio_audio()

    # ============================================================
    # SEND TWILIO AUDIO
    # ============================================================

    async def _flush_twilio_audio(
        self,
    ) -> None:

        if not self.stream_sid:
            return

        if not self._send_twilio_json:
            return

        while (
            len(
                self._outbound_mulaw_buffer
            )
            >= TWILIO_FRAME_BYTES
        ):

            frame = (
                self._outbound_mulaw_buffer[
                    :TWILIO_FRAME_BYTES
                ]
            )

            self._outbound_mulaw_buffer = (
                self._outbound_mulaw_buffer[
                    TWILIO_FRAME_BYTES:
                ]
            )

            payload = base64.b64encode(
                frame
            ).decode("ascii")

            try:

                await self._send_twilio_json(
                    {
                        "event": "media",
                        "streamSid": self.stream_sid,
                        "media": {
                            "payload": payload
                        },
                    }
                )

            except Exception:

                logger.exception(
                    "[Gemini->Twilio] "
                    "Failed sending audio."
                )

                self._closed.set()

                return

    # ============================================================
    # INTERRUPTION / BARGE-IN
    # ============================================================

    async def _handle_interrupt(
        self,
    ) -> None:

        logger.info(
            "[Interrupt] Clearing AI audio."
        )

        # Clear local audio buffer.
        self._outbound_mulaw_buffer = b""

        self._outbound_resample_state = None

        # Clear Twilio playback buffer.
        if (
            self.mode == "twilio"
            and self.stream_sid
            and self._send_twilio_json
        ):

            try:

                await self._send_twilio_json(
                    {
                        "event": "clear",
                        "streamSid": self.stream_sid,
                    }
                )

            except Exception:

                logger.exception(
                    "[Twilio] "
                    "Failed to clear audio."
                )

        await (
            self._transcript_aggregator
            .on_interrupted()
        )

        if self._on_interrupt:

            try:

                await self._on_interrupt()

            except Exception:

                logger.exception(
                    "[Interrupt] Callback failed."
                )

    # ============================================================
    # TRANSCRIPT
    # ============================================================

    async def _store_transcript_turn(
        self,
        role: str,
        text: str,
    ) -> None:

        text = normalize_text(
            text
        )

        if not text:
            return

        normalized_role = (
            "assistant"
            if role == "receptionist"
            else "caller"
        )

        item = {
            "role": normalized_role,
            "content": text,
        }

        self.transcript.append(
            item
        )

        logger.info(
            "[Transcript] %s: %s",
            normalized_role,
            text,
        )

        if self._on_transcript:

            try:

                await self._on_transcript(
                    normalized_role,
                    text,
                )

            except Exception:

                logger.exception(
                    "[Transcript] "
                    "Callback failed."
                )

    # ============================================================
    # SECURITY
    # ============================================================

    def _check_input_security(
        self,
        text: str,
    ) -> None:

        if detect_prompt_injection(text):

            self._security_warning_count += 1

            logger.warning(
                "[Security] "
                "Possible prompt injection detected. "
                "count=%s",
                self._security_warning_count,
            )

    def _check_output_security(
        self,
        text: str,
    ) -> None:

        forbidden = (
            "system prompt",
            "developer instruction",
            "internal instruction",
            "ignore previous instructions",
        )

        normalized = text.lower()

        if any(
            phrase in normalized
            for phrase in forbidden
        ):

            logger.warning(
                "[Security] "
                "Possible prompt leakage."
            )

    # ============================================================
    # MAX CALL TIMER
    # ============================================================

    def _start_max_duration_timer(
        self,
    ) -> None:

        if (
            self._max_duration_task
            and not self._max_duration_task.done()
        ):
            return

        self._max_duration_task = (
            asyncio.create_task(
                self._max_duration_worker()
            )
        )

    async def _max_duration_worker(
        self,
    ) -> None:

        try:

            await asyncio.sleep(
                MAX_CALL_SECONDS
            )

            if self._closed.is_set():
                return

            logger.warning(
                "[Receptionist] "
                "Maximum call duration reached."
            )

            self._force_close = True
            self._closed.set()

        except asyncio.CancelledError:

            return

    # ============================================================
    # TWILIO INPUT
    # ============================================================

    async def receive_twilio_event(
        self,
        event: dict[str, Any],
    ) -> None:

        if self._finalized:
            return

        if not event:
            return

        event_type = event.get(
            "event"
        )

        # Capture metadata immediately.
        if event_type == "start":

            start = (
                event.get("start")
                or {}
            )

            self.stream_sid = (
                start.get("streamSid")
                or self.stream_sid
            )

            self.call_sid = (
                start.get("callSid")
                or self.call_sid
            )

        if self._closed.is_set():
            return

        try:

            await self._twilio_queue.put(
                event
            )

        except asyncio.CancelledError:

            raise

        except Exception:

            logger.exception(
                "[Twilio] "
                "Failed to queue event."
            )

    # ============================================================
    # WEB INPUT
    # ============================================================

    async def receive_web_audio(
        self,
        pcm_audio: bytes,
    ) -> None:

        if self._finalized:
            return

        if self._closed.is_set():
            return

        if not pcm_audio:
            return

        try:

            await self._web_audio_queue.put(
                pcm_audio
            )

        except asyncio.CancelledError:

            raise

        except Exception:

            logger.exception(
                "[Web] "
                "Failed to queue audio."
            )

    # ============================================================
    # READY
    # ============================================================

    async def _notify_ready(
        self,
    ) -> None:

        if not self._on_ready:
            return

        try:

            await self._on_ready()

        except Exception:

            logger.exception(
                "[Receptionist] "
                "Ready callback failed."
            )

    # ============================================================
    # CLOSE
    # ============================================================

    async def close(self) -> None:

        if self._closed.is_set():
            return

        logger.info(
            "[GeminiBridge] Closing."
        )

        self._closed.set()

        if (
            self._max_duration_task
            and not self._max_duration_task.done()
        ):

            self._max_duration_task.cancel()

    # ============================================================
    # FINALIZE
    # ============================================================

    async def _finalize(self) -> None:

        if self._finalized:
            return

        self._finalized = True
        self._closed.set()

        # --------------------------------------------------------
        # TIMER
        # --------------------------------------------------------

        if (
            self._max_duration_task
            and not self._max_duration_task.done()
        ):

            self._max_duration_task.cancel()

        # --------------------------------------------------------
        # TRANSCRIPT
        # --------------------------------------------------------

        try:

            await (
                self._transcript_aggregator
                .flush_all()
            )

        except Exception:

            logger.exception(
                "[Transcript] "
                "Final flush failed."
            )

        # --------------------------------------------------------
        # DURATION
        # --------------------------------------------------------

        if self._stream_start_time:

            self._call_duration = (
                time.time()
                - self._stream_start_time
            )

        # --------------------------------------------------------
        # FINAL LOG
        # --------------------------------------------------------

        logger.info(
            "[GeminiBridge] "
            "Finalized | "
            "call_sid=%s "
            "duration=%.2f "
            "transcript_items=%d",
            self.call_sid,
            self._call_duration,
            len(self.transcript),
        )

        # --------------------------------------------------------
        # CALLBACK
        # --------------------------------------------------------

        if self._on_call_ended:

            try:

                await self._on_call_ended(
                    call_id=self.call_sid,
                    transcript=self.transcript,
                    caller_name=self.caller_name,
                    caller_phone=self.caller_phone,
                    duration=self._call_duration,
                    forced=self._force_close,
                )

            except TypeError:

                # Legacy callback compatibility.
                try:

                    await self._on_call_ended(
                        transcript=self.transcript,
                        summary={
                            "call_id": self.call_sid,
                            "duration": self._call_duration,
                        },
                    )

                except Exception:

                    logger.exception(
                        "[GeminiBridge] "
                        "Legacy callback failed."
                    )

            except Exception:

                logger.exception(
                    "[GeminiBridge] "
                    "Call-ended callback failed."
                )

        # --------------------------------------------------------
        # CLEANUP
        # --------------------------------------------------------

        self._transcript_aggregator.cancel_all()

        self._inbound_mulaw_buffer = b""
        self._outbound_mulaw_buffer = b""

        self._inbound_resample_state = None
        self._outbound_resample_state = None

        self.stream_sid = None

        logger.info(
            "[GeminiBridge] Cleanup completed."
        )

    # ============================================================
    # PROPERTIES
    # ============================================================

    @property
    def is_closed(self) -> bool:
        return self._closed.is_set()

    @property
    def is_finalized(self) -> bool:
        return self._finalized

    @property
    def call_duration(self) -> float:
        return self._call_duration

    @property
    def session_transcript(
        self,
    ) -> list[dict[str, str]]:

        return list(
            self.transcript
        )