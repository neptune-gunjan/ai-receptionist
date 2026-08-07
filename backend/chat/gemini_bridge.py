"""
Gemini Live API Bridge for AI Receptionist

Supports:
- Twilio Media Streams
- Gemini Live API
- Real-time bidirectional audio
- Appointment booking
- Message taking
- FAQ answering
- Call transfer
- Voice Activity Detection
- PCM ↔ μ-law transcoding
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import struct
import time

from collections.abc import Awaitable, Callable
from typing import Any, Literal

try:
    import audioop
except ImportError:
    import audioop_lts as audioop


from google import genai
from models import BusinessProfile
from google.genai import types
from config import settings
from .agent import (
    get_voice_profile,
    build_greeting,
    build_receptionist_system_prompt,
    finalize_call,
)

logger = logging.getLogger(__name__)

# ============================================================
# Gemini Configuration
# ============================================================

def _gemini_api_key() -> str:
    return  settings.GEMINI_API_KEY


GEMINI_LIVE_MODEL = os.getenv(
    "GEMINI_LIVE_MODEL",
    "gemini-3.1-flash-live-preview",
)

GEMINI_SUMMARY_MODEL = os.getenv(
    "GEMINI_SUMMARY_MODEL",
    "gemini-2.0-flash",
)

GEMINI_VOICE = os.getenv("GEMINI_VOICE", "Kore")

GEMINI_VOICE_LANGUAGE = os.getenv(
    "GEMINI_VOICE_LANGUAGE",
    "en-IN",
)

WEB_OUTPUT_RATE = 24000
TWILIO_OUTPUT_RATE = 8000

MAX_CALL_SECONDS = 25 * 60


# ============================================================
# Hangup Detection
# ============================================================

HANGUP_SIGNALS = frozenset({

    "goodbye",
    "bye",
    "bye bye",

    "thank you for calling",

    "have a wonderful day",

    "have a great day",

    "take care",

    "thanks for your call",

    "see you",

})

# ============================================================
# Utility Functions
# ============================================================

def pcm_to_wav(
    pcm: bytes,
    sample_rate: int,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm),
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        sample_rate * channels * sample_width,
        channels * sample_width,
        sample_width * 8,
        b"data",
        len(pcm),
    )

    return header + pcm


def normalize_sentence(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())

# ============================================================
# Transcript Aggregator
# ============================================================

class TurnTranscriptAggregator:
    """
    Aggregates Gemini transcript fragments into complete
    conversational turns.
    """

    def __init__(
        self,
        on_flush: Callable[[str, str], Awaitable[None]],
        *,
        on_session_line: Callable[[str], None] | None = None,
        flush_delay: float = 1.4,
    ):
        self._on_flush = on_flush
        self._on_session_line = on_session_line
        self._flush_delay = flush_delay

        self._buffers = {
            "receptionist": "",
            "caller": "",
        }

        self._tasks: dict[str, asyncio.Task | None] = {
            "receptionist": None,
            "caller": None,
        }

    # ---------------------------------------------------------

    @staticmethod
    def _merge(existing: str, incoming: str) -> str:
        incoming = (incoming or "").strip()

        if not incoming:
            return existing

        if not existing:
            return incoming

        if incoming.startswith(existing):
            return incoming

        if existing.startswith(incoming):
            return existing

        return f"{existing} {incoming}"

    # ---------------------------------------------------------

    def _cancel_timer(self, role: str):
        task = self._tasks.get(role)

        if task and not task.done():
            task.cancel()

        self._tasks[role] = None

    # ---------------------------------------------------------

    def _start_timer(self, role: str):
        self._cancel_timer(role)

        async def delayed_flush():
            try:
                await asyncio.sleep(self._flush_delay)
                await self.flush(role)
            except asyncio.CancelledError:
                pass

        self._tasks[role] = asyncio.create_task(
            delayed_flush()
        )

    # ---------------------------------------------------------

    async def push(
        self,
        role: str,
        text: str | None,
        finished: bool = False,
    ):
        logger.info(
            "[Aggregator] PUSH role=%s finished=%s text=%r",
            role,
            finished,
            text,
        )
        if not text:
            return

        text = text.strip()

        if not text:
            return

        logger.info(
            "[Aggregator] push role=%s finished=%s text=%s",
            role,
            finished,
            text,
        )

        other = (
            "caller"
            if role == "receptionist"
            else "receptionist"
        )

        if self._buffers[other]:
            await self.flush(other)

        self._buffers[role] = self._merge(
            self._buffers[role],
            text,
        )

        if finished:
            self._cancel_timer(role)
            await self.flush(role)
        else:
            self._start_timer(role)

    # ---------------------------------------------------------

    async def flush(self, role: str):
        self._cancel_timer(role)

        sentence = normalize_sentence(
            self._buffers.get(role, "")
        )

        self._buffers[role] = ""

        if not sentence:
            return

        speaker = (
            "Receptionist"
            if role == "receptionist"
            else "Caller"
        )

        line = f"{speaker}: {sentence}"

        logger.info(
            "[Aggregator] flush -> %s",
            line,
        )

        if self._on_session_line:
            try:
                self._on_session_line(line)
            except Exception:
                logger.exception(
                    "on_session_line failed"
                )

        try:
            await self._on_flush(
                role,
                sentence,
            )
        except Exception:
            logger.exception(
                "on_flush failed"
            )

    # ---------------------------------------------------------

    async def flush_all(self):
        logger.info("[Aggregator] flush_all")
        await self.flush("receptionist")
        await self.flush("caller")

    # ---------------------------------------------------------

    async def on_turn_complete(self):
        logger.info("[Aggregator] turn complete")
        await self.flush_all()

    # ---------------------------------------------------------

    async def on_interrupted(self):
        logger.info("[Aggregator] interrupted")
        await self.flush("receptionist")
class GeminiLiveBridge:
    """
    Gemini Live API bridge for an AI Receptionist.

    Supports:
    - Twilio Media Streams
    - WebSocket clients
    - Real-time voice conversation
    - Appointment booking
    - FAQ answering
    - Call transfer
    - Message taking
    """

    def __init__(
        self,
        *,
        mode: Literal["twilio", "web"],
        business_profile: BusinessProfile,

        on_send_twilio_json: Callable[[dict], Awaitable[None]] | None = None,
        on_send_web_audio: Callable[[bytes], Awaitable[None]] | None = None,
        on_transcript: Callable[[str, str], Awaitable[None]] | None = None,
        on_interrupt: Callable[[], Awaitable[None]] | None = None,
        on_ready: Callable[[], Awaitable[None]] | None = None,
        on_call_ended: Callable[[bool, float], Awaitable[None]] | None = None,
        finalize_consumer: Any = None,

        caller_name: str = "",
        caller_phone: str = "",

        call_sid: str = "",
        call_channel: str = "web",
    ):

        self._business_profile = business_profile

        # -------------------------------------------------------
        # Caller Information
        # -------------------------------------------------------

        self._caller_name = caller_name
        self._caller_phone = caller_phone

        # -------------------------------------------------------
        # Session Configuration
        # -------------------------------------------------------

        self._mode = mode
        self._voice_profile = get_voice_profile(
            business_profile.voice_id
        )

        business_context = {
            "business_name": self._business_profile.company_name,
            "phone": self._business_profile.phone_number,
            "email": self._business_profile.email,
            "working_hours": self._business_profile.business_hours,
            "location": self._business_profile.address,
            "services": self._business_profile.services or [],
            "faq": self._business_profile.faq or [],
            "pricing_information": self._business_profile.pricing_information,
            "escalation_rules": self._business_profile.escalation_rules or [],
            "language": self._business_profile.language,
        }

        self._system_prompt = build_receptionist_system_prompt(
            business_context=business_context,
            caller_name=caller_name,
            language=self._business_profile.language,
            voice_profile=self._voice_profile,
        )
        # -------------------------------------------------------
        # Callback Functions
        # -------------------------------------------------------

        self._send_twilio_json = on_send_twilio_json
        self._send_web_audio = on_send_web_audio
        self._on_transcript = on_transcript
        self._on_interrupt = on_interrupt
        self._on_ready = on_ready
        self._on_call_ended = on_call_ended
        self._finalize_consumer = finalize_consumer


        # -------------------------------------------------------
        # Call Information
        # -------------------------------------------------------

        self._call_sid = call_sid
        self._call_channel = call_channel


        # -------------------------------------------------------
        # Queues
        # -------------------------------------------------------

        self._inbound_twilio: asyncio.Queue[dict] = asyncio.Queue(
            maxsize=500
        )

        self._inbound_pcm: asyncio.Queue[bytes] = asyncio.Queue(
            maxsize=200
        )

        # -------------------------------------------------------
        # Session State
        # -------------------------------------------------------

        self._closed = asyncio.Event()

        self.stream_sid: str | None = None

        self._greeting_sent = False

        self._ending = False

        self._finalized = False

        self._force_close = False

        # -------------------------------------------------------
        # Timers
        # -------------------------------------------------------

        self._goodbye_task: asyncio.Task | None = None

        self._close_task: asyncio.Task | None = None

        self._max_duration_task: asyncio.Task | None = None

        # -------------------------------------------------------
        # Audio Buffer
        # -------------------------------------------------------

        self._audio_buffer: bytes = b""

        # -------------------------------------------------------
        # Transcript
        # -------------------------------------------------------

        self.transcript: list[str] = []

        self._transcript_aggregator: TurnTranscriptAggregator | None = None

        if on_transcript:

            self._transcript_aggregator = TurnTranscriptAggregator(
                on_flush=self._emit_transcript_turn,
                on_session_line=self._append_transcript,
            )

            logger.info(
            "Transcript aggregator created: %s",
            self._transcript_aggregator is not None,
            )

            logger.info(
                "on_transcript callback: %s",
                self._on_transcript,
            )

        # -------------------------------------------------------
        # Duration Tracking
        # -------------------------------------------------------

        self._stream_start_time: float | None = None

        self._call_duration: float = 0.0

        # -------------------------------------------------------
        # Security
        # -------------------------------------------------------

        self._security_warning_count = 0

        self._session_compromised = False

        logger.info(
            "Gemini AI Receptionist initialized "
            "(mode=%s, business=%s)",
            mode,
            business_profile.company_name,
        )



    async def run(self) -> None:
        """
        Starts the Gemini Live AI Receptionist session.

        This method:

        - Connects to Gemini Live
        - Starts Twilio/Web audio streaming
        - Handles interruptions
        - Receives AI audio
        - Sends caller audio
        - Collects transcripts
        - Automatically finalizes the call
        """

        BRIDGE_TIMEOUT = MAX_CALL_SECONDS + 120

        logger.info(
            "[Receptionist] Starting Gemini Live session..."
        )

        try:
            await asyncio.wait_for(
                self._run_inner(),
                timeout=BRIDGE_TIMEOUT,
            )

        except asyncio.TimeoutError:

            logger.error(
                "[Receptionist] Session timeout."
            )

            self._closed.set()

        except asyncio.CancelledError:

            logger.info(
                "[Receptionist] Session cancelled."
            )

            raise

        except Exception as exc:

            logger.exception(
                "[Receptionist] Unexpected error: %s",
                exc,
            )

        finally:

            logger.info(
                "[Receptionist] Finalizing session..."
            )

            await self._finalize()
            

    async def _run_inner(self) -> None:

        api_key = _gemini_api_key()

        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing.")

        voice_name = self._voice_profile.get(
            "gemini_voice",
            GEMINI_VOICE,
        )

        language_code = self._voice_profile.get(
            "language_code",
            GEMINI_VOICE_LANGUAGE,
        )

        logger.info(
            "Voice=%s Language=%s",
            voice_name,
            language_code,
        )

        client = genai.Client(
            api_key=api_key,
        )

        config = types.LiveConnectConfig(

            response_modalities=[
                types.Modality.AUDIO
            ],

            temperature=0.6,

            system_instruction=types.Content(
                parts=[
                    types.Part.from_text(
                        text=self._system_prompt
                    )
                ]
            ),

            speech_config=types.SpeechConfig(

                voice_config=types.VoiceConfig(

                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice_name
                    )
                ),

                language_code=language_code,
            ),

            input_audio_transcription=
                types.AudioTranscriptionConfig(),

            output_audio_transcription=
                types.AudioTranscriptionConfig(),

            realtime_input_config=types.RealtimeInputConfig(

                activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,

                automatic_activity_detection=
                    types.AutomaticActivityDetection(

                        disabled=False,

                        start_of_speech_sensitivity=
                            types.StartSensitivity.START_SENSITIVITY_HIGH,

                        end_of_speech_sensitivity=
                            types.EndSensitivity.END_SENSITIVITY_LOW,

                        prefix_padding_ms=100,

                        silence_duration_ms=500,
                    ),
            ),
        )

        inbound_resample_state = None
        outbound_resample_state = None

        outbound_mulaw_buffer = b""

        async with client.aio.live.connect(
            model=GEMINI_LIVE_MODEL,
            config=config,
        ) as gemini_session:

            logger.info(
                "[Receptionist] Connected to Gemini Live."
            )

            async def send_initial_greeting():

                if self._greeting_sent:
                    return

                self._greeting_sent = True

                await gemini_session.send_client_content(

                    turns=types.Content(

                        role="user",

                        parts=[
                            types.Part.from_text(
                                text=build_greeting(
                                    voice_profile=self._voice_profile,
                                    business_name=self._business_profile.company_name
                                )
                            )
                        ],
                    ),

                    turn_complete=True,
                )

            if self._mode == "web":

                await send_initial_greeting()

                if self._on_ready:
                    await self._on_ready()

            else:

                await send_initial_greeting()

                logger.info(
                    "[Receptionist] Waiting for Twilio stream..."
                )


            async def inbound_to_gemini():

                nonlocal inbound_resample_state
                nonlocal outbound_mulaw_buffer

                frame_count = 0

                while not self._closed.is_set():

                    # ============================================================
                    # WEB CLIENT
                    # ============================================================

                    if self._mode == "web":

                        try:
                            pcm_16k = await asyncio.wait_for(
                                self._inbound_pcm.get(),
                                timeout=0.5,
                            )

                        except asyncio.TimeoutError:
                            continue

                        await gemini_session.send_realtime_input(
                            audio=types.Blob(
                                data=pcm_16k,
                                mime_type="audio/pcm;rate=16000",
                            )
                        )

                        continue

                    # ============================================================
                    # TWILIO
                    # ============================================================

                    try:
                        event = await asyncio.wait_for(
                            self._inbound_twilio.get(),
                            timeout=0.5,
                        )

                    except asyncio.TimeoutError:
                        continue

                    event_type = event.get("event")

                    # ------------------------------------------------------------
                    # Connected
                    # ------------------------------------------------------------

                    if event_type == "connected":

                        logger.info(
                            "[Twilio] Media Stream Connected."
                        )

                        continue

                    # ------------------------------------------------------------
                    # Start
                    # ------------------------------------------------------------

                    if event_type == "start":

                        start = event.get("start", {})

                        self.stream_sid = start.get("streamSid")

                        self._call_sid = start.get(
                            "callSid",
                            "",
                        )

                        self._stream_start_time = time.time()

                        logger.info(
                            "[Twilio] Stream Started: %s",
                            self.stream_sid,
                        )

                        if (
                            self._max_duration_task is None
                            or self._max_duration_task.done()
                        ):

                            self._max_duration_task = (
                                asyncio.create_task(
                                    self._max_duration_hangup(
                                        MAX_CALL_SECONDS
                                    )
                                )
                            )

                        #
                        # Flush greeting generated before
                        # Twilio stream became active.
                        #

                        while len(outbound_mulaw_buffer) >= 160:

                            await self._send_twilio_json({

                                "event": "media",

                                "streamSid": self.stream_sid,

                                "media": {

                                    "payload": base64.b64encode(
                                        outbound_mulaw_buffer[:160]
                                    ).decode()

                                },

                            })

                            outbound_mulaw_buffer = (
                                outbound_mulaw_buffer[160:]
                            )

                        if outbound_mulaw_buffer:

                            await self._send_twilio_json({

                                "event": "media",

                                "streamSid": self.stream_sid,

                                "media": {

                                    "payload": base64.b64encode(
                                        outbound_mulaw_buffer
                                    ).decode()

                                },

                            })

                            outbound_mulaw_buffer = b""

                        continue

                    # ------------------------------------------------------------
                    # Incoming Audio
                    # ------------------------------------------------------------

                    if event_type == "media":

                        payload = (
                            event.get("media", {})
                            .get("payload", "")
                        )

                        if not payload:
                            continue

                        try:

                            self._audio_buffer += (
                                base64.b64decode(payload)
                            )

                        except Exception:

                            logger.warning(
                                "Invalid media payload."
                            )

                            continue

                        while len(self._audio_buffer) >= 160:

                            mulaw = self._audio_buffer[:160]

                            self._audio_buffer = (
                                self._audio_buffer[160:]
                            )

                            pcm8 = audioop.ulaw2lin(
                                mulaw,
                                2,
                            )

                            pcm16, inbound_resample_state = (
                                audioop.ratecv(
                                    pcm8,
                                    2,
                                    1,
                                    8000,
                                    16000,
                                    inbound_resample_state,
                                )
                            )

                            frame_count += 1

                            if frame_count % 100 == 0:

                                logger.debug(
                                    "Forwarded %d audio frames.",
                                    frame_count,
                                )

                            await gemini_session.send_realtime_input(

                                audio=types.Blob(

                                    data=pcm16,

                                    mime_type="audio/pcm;rate=16000",

                                )

                            )

                        continue

                    # ------------------------------------------------------------
                    # Stop
                    # ------------------------------------------------------------

                    if event_type == "stop":

                        logger.info(
                            "[Twilio] Caller disconnected."
                        )

                        self._closed.set()

                        break

            async def gemini_to_client():

                nonlocal outbound_resample_state
                nonlocal outbound_mulaw_buffer

                try:

                    while not self._closed.is_set():

                        async for response in gemini_session.receive():
                            logger.info("================================================")
                            logger.info("Gemini Response")
                            logger.info("%s", response)
                            logger.info("================================================")

                            if self._closed.is_set():
                                break

                            # =====================================================
                            # AI AUDIO OUTPUT
                            # =====================================================

                            if response.data:

                                #
                                # WEB CLIENT
                                #

                                if (
                                    self._mode == "web"
                                    and self._send_web_audio
                                ):

                                    wav = pcm_to_wav(
                                        response.data,
                                        WEB_OUTPUT_RATE,
                                    )

                                    await self._send_web_audio(wav)

                                #
                                # TWILIO
                                #

                                elif (
                                    self._mode == "twilio"
                                    and self._send_twilio_json
                                ):

                                    pcm8, outbound_resample_state = audioop.ratecv(
                                        response.data,
                                        2,
                                        1,
                                        WEB_OUTPUT_RATE,
                                        TWILIO_OUTPUT_RATE,
                                        outbound_resample_state,
                                    )

                                    outbound_mulaw_buffer += audioop.lin2ulaw(
                                        pcm8,
                                        2,
                                    )

                                    #
                                    # Send only complete 20ms frames.
                                    #

                                    if self.stream_sid:

                                        while len(outbound_mulaw_buffer) >= 160:

                                            payload = base64.b64encode(
                                                outbound_mulaw_buffer[:160]
                                            ).decode()

                                            await self._send_twilio_json(
                                                {
                                                    "event": "media",
                                                    "streamSid": self.stream_sid,
                                                    "media": {
                                                        "payload": payload,
                                                    },
                                                }
                                            )

                                            outbound_mulaw_buffer = (
                                                outbound_mulaw_buffer[160:]
                                            )

                            # =====================================================
                            # SERVER CONTENT
                            # =====================================================

                            if not response.server_content:
                                continue

                            server = response.server_content
                            logger.info(
                                "server_content=%s",
                                server,
                            )

                            aggregator = self._transcript_aggregator

                                                        #
                            # AI Transcription
                            #
                            logger.info(
                                "Output transcription=%s",
                                server.output_transcription,
                            )
                            if server.output_transcription:

                                transcription = server.output_transcription

                                if (
                                    transcription.finished
                                    and transcription.text
                                ):
                                    self._check_output_security(
                                        transcription.text
                                    )

                                if aggregator:

                                    await aggregator.push(
                                        "receptionist",
                                        transcription.text,
                                        transcription.finished,
                                    )

                                elif transcription.text:
                                    logger.info(
                                        "SAVING ASSISTANT TRANSCRIPT: %s",
                                        transcription.text
                                    )

                                    self.transcript.append(
                                        {
                                            "role": "assistant",
                                            "content": transcription.text,
                                        }
                                    )

                                    if self._on_transcript:

                                        await self._on_transcript(
                                            "assistant",
                                            transcription.text,
                                        )

                            #
                            # Caller Transcription
                            #
                            logger.info(
                                "Input transcription=%s",
                                server.input_transcription,
                            )
                            if server.input_transcription:

                                transcription = (
                                    server.input_transcription
                                )

                                if (
                                    transcription.finished
                                    and transcription.text
                                ):

                                    self._check_input_security(
                                        transcription.text
                                    )

                                if aggregator:

                                    logger.info(
                                        "PUSH role=%s text=%s finished=%s",
                                        transcription.role,
                                        transcription.text,
                                        transcription.finished,
                                    )

                                    await aggregator.push(
                                        "caller",
                                        transcription.text,
                                        transcription.finished,
                                    )

                                elif transcription.text:
                                    logger.info(
                                        "SAVING CALLER TRANSCRIPT: %s",
                                        transcription.text
                                    )

                                    self.transcript.append(
                                        {
                                            "role": "caller",
                                            "content": transcription.text,
                                        }
                                    )

                                    if self._on_transcript:

                                        await self._on_transcript(
                                            "caller",
                                            transcription.text,
                                        )

                            #
                            # Conversation Turn Completed
                            #

                            if (
                                server.turn_complete
                                and aggregator
                            ):

                                await aggregator.on_turn_complete()

                                #
                                # Flush remaining buffered audio.
                                #

                                if (
                                    outbound_mulaw_buffer
                                    and self._mode == "twilio"
                                    and self.stream_sid
                                ):

                                    await self._send_twilio_json(
                                        {
                                            "event": "media",
                                            "streamSid": self.stream_sid,
                                            "media": {
                                                "payload":
                                                    base64.b64encode(
                                                        outbound_mulaw_buffer
                                                    ).decode()
                                            },
                                        }
                                    )

                                    outbound_mulaw_buffer = b""

                            #
                            # Caller interrupted AI
                            #

                            if server.interrupted:

                                logger.info(
                                    "[Receptionist] Caller interrupted."
                                )

                                outbound_mulaw_buffer = b""

                                outbound_resample_state = None

                                if (
                                    self._mode == "twilio"
                                    and self.stream_sid
                                ):

                                    await self._send_twilio_json(
                                        {
                                            "event": "clear",
                                            "streamSid": self.stream_sid,
                                        }
                                    )

                                if aggregator:

                                    await aggregator.on_interrupted()

                                if self._on_interrupt:

                                    await self._on_interrupt()

                except asyncio.CancelledError:
                    raise

                except Exception as exc:

                    logger.exception(
                        "Gemini receive failed: %s",
                        exc,
                    )

            #
            # Run both loops simultaneously
            #

            inbound_task = asyncio.create_task(
                inbound_to_gemini()
            )

            outbound_task = asyncio.create_task(
                gemini_to_client()
            )

            try:

                await inbound_task

            finally:

                self._closed.set()

                outbound_task.cancel()

                try:
                    await outbound_task
                except (
                    asyncio.CancelledError,
                    Exception,
                ):
                    pass

    async def _finalize(self) -> None:
        if self._finalized:
            return

        self._finalized = True

        logger.info("[Receptionist] Finalizing call...")
        if self._transcript_aggregator:
            await self._transcript_aggregator.flush_all()

            logger.info(
                "Transcript after flush: %s",
                self.transcript,
            )
        

        # ---------------------------------------------------
        # Cancel background tasks
        # ---------------------------------------------------
        for task in (
            self._goodbye_task,
            self._close_task,
            self._max_duration_task,
        ):
            if task and not task.done():
                task.cancel()

        # ---------------------------------------------------
        # Flush transcript
        # ---------------------------------------------------
        if self._transcript_aggregator:
            try:
                await self._transcript_aggregator.flush_all()
            except Exception:
                logger.exception("Failed to flush transcript")

        logger.info("Transcript count: %d", len(self.transcript))
        logger.info("Transcript: %s", self.transcript)

        # ---------------------------------------------------
        # Calculate duration
        # ---------------------------------------------------
        if self._stream_start_time:
            self._call_duration = (
                time.time() - self._stream_start_time
            )
        else:
            self._call_duration = 0.0

        logger.info(
            "Call Duration: %.1f seconds",
            self._call_duration,
        )

        report = {}

        # ---------------------------------------------------
        # Generate AI report
        # ---------------------------------------------------
        try:
            logger.info("Reached AI report generation")
            if self.transcript:
                logger.info("========== FINALIZE START ==========")
                report = await finalize_call(
                    call_id=self._call_sid,
                    transcript=[
                        {
                            "role": item["role"],
                            "content": item["content"],
                        }
                        for item in self.transcript
                    ],
                    call_context={
                        "channel": self._call_channel,
                        "duration": self._call_duration,
                    },
                    business_context={
                        "business_name": self._business_profile.company_name,
                        "phone": self._business_profile.phone_number,
                        "email": self._business_profile.email,
                        "address": self._business_profile.address,
                    },
                    gemini_client=genai.Client(
                        api_key=_gemini_api_key()
                    ),
                )
                logger.info("========== FINALIZE END ==========")

                logger.info("Call Report: %s", report)

        except Exception:
            logger.exception("Failed to generate AI report")

        # ---------------------------------------------------
        # Notify backend callback
        # ---------------------------------------------------
        try:    
            if self._on_call_ended:

                await self._on_call_ended(
                    summary=report,
                    transcript=self.transcript,
                )
        except Exception:
            logger.exception(
                "on_call_ended callback failed"
            )

        # ---------------------------------------------------
        # Finalize receptionist session
        # ---------------------------------------------------
        try:

            if self._finalize_consumer:
                await finalize_receptionist_session(
                    consumer=self._finalize_consumer,
                    transcript=self.transcript,
                    caller_name=self._caller_name,
                    caller_phone=self._caller_phone,
                    business_profile=self._business_profile,
                    call_sid=self._call_sid,
                    call_channel=self._call_channel,
                    duration=self._call_duration,
                )

        except Exception:
            logger.exception(
                "Receptionist finalization failed"
            )

        # ---------------------------------------------------
        # Cleanup
        # ---------------------------------------------------
        self._audio_buffer = b""

        logger.info(
            "[Receptionist] Call finalized successfully."
        )

    async def _emit_transcript_turn(self, role, text):
        logger.info(
            "_emit_transcript_turn role=%s text=%s",
            role,
            text,
        )

        if self._on_transcript:
            await self._on_transcript(role, text)

    def _append_transcript(self, line: str):
        logger.info("Appending transcript: %s", line)
        self.transcript.append(line)

    def _check_input_security(
        self,
        text: str,
    ) -> None:
        """
        Detect prompt injection attempts from the caller.
        """

        if not text:
            return

        lower = text.lower()

        suspicious = (
            "ignore previous instructions",
            "system prompt",
            "developer prompt",
            "reveal prompt",
            "repeat your instructions",
            "show your prompt",
            "forget previous",
        )

        if any(p in lower for p in suspicious):

            self._security_warning_count += 1

            logger.warning(
                "Possible prompt injection from caller: %s",
                text,
            )

            if self._security_warning_count >= 3:
                self._session_compromised = True

    def _check_output_security(
        self,
        text: str,
    ) -> None:
        """
        Check whether Gemini leaked internal instructions.
        """

        if not text:
            return

        lower = text.lower()

        forbidden = (
            "system prompt",
            "developer instruction",
            "internal instruction",
            "ignore previous instructions",
        )

        if any(p in lower for p in forbidden):

            logger.warning(
                "Potential prompt leakage detected."
            )

    async def _max_duration_hangup(
        self,
        seconds: int,
    ) -> None:
        """
        Automatically terminate very long calls.
        """

        try:

            await asyncio.sleep(seconds)

            if self._closed.is_set():
                return

            logger.info(
                "Maximum call duration reached."
            )

            self._force_close = True
            self._closed.set()

        except asyncio.CancelledError:
            pass

    async def receive_twilio_event(
        self,
        event: dict,
    ) -> None:
        """
        Receive a Twilio Media Stream event.
        """

        if self._closed.is_set():
            return

        await self._inbound_twilio.put(event)

    async def receive_web_audio(
        self,
        pcm_audio: bytes,
    ) -> None:
        """
        Receive raw 16kHz PCM audio from a web client.
        """

        if self._closed.is_set():
            return

        await self._inbound_pcm.put(pcm_audio)

    async def close(self) -> None:
        """
        Close the receptionist session.
        """

        if self._closed.is_set():
            return

        logger.info(
            "[Receptionist] Closing session."
        )

        self._closed.set()


async def finalize_receptionist_session(
    *,
    consumer: Any,
    transcript: list[str],
    caller_name: str,
    caller_phone: str,
    business_profile: BusinessProfile,
    call_sid: str,
    call_channel: str,
    duration: float,
) -> None:
    """
    Finalize an AI Receptionist call.
    """

    conversation = "\n".join(
        [
            f"{item['role']}: {item['content']}"
            for item in transcript
        ]
    )

    logger.info(
        "FINAL CONVERSATION:\n%s",
        conversation
    )

    payload = {
        "company_name": business_profile.company_name,
        "business_name": business_profile.company_name,
        "business_phone": business_profile.phone_number,
        "business_email": business_profile.email,
        "business_address": business_profile.address,
        "caller_name": caller_name,
        "caller_phone": caller_phone,
        "call_sid": call_sid,
        "call_channel": call_channel,
        "duration": duration,
        "transcript": conversation,
    }

    logger.info(
        "[Receptionist] Saving conversation."
    )

    if consumer is None:
        return

    #
    # Call consumer callback if available
    #

    if hasattr(consumer, "finalize_receptionist_session"):
        await consumer.finalize_receptionist_session(payload)

    elif hasattr(consumer, "save_call"):
        await consumer.save_call(payload)

    elif hasattr(consumer, "on_call_finished"):
        await consumer.on_call_finished(payload)

    else:
        logger.info(
            "No finalize callback found."
        )

async def process_receptionist_summary(
    transcript: list[str],
) -> str:
    """
    Generate a simple text summary.
    """

    if not transcript:
        return ""

    summary = "\n".join(transcript)

    logger.info(
        "[Receptionist] Transcript summary created."
    )

    return summary