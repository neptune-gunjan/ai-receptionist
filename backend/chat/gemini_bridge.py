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
from google.genai import types

from .agent import (
    DEFAULT_VOICE,
    VOICE_PROFILES,
    finalize_call,
    build_receptionist_system_prompt
)

logger = logging.getLogger(__name__)

# ============================================================
# Gemini Configuration
# ============================================================

def _gemini_api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")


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
# AI Receptionist Prompt
# ============================================================

RECEPTIONIST_PROMPT = """
You are Maya, an AI Receptionist.

Your responsibilities:

• Welcome callers warmly.
• Answer business questions.
• Book appointments.
• Cancel or reschedule appointments.
• Take messages.
• Transfer calls.
• Collect caller information.
• Never mention you are an AI unless asked.
• Keep responses concise.
• Speak naturally.

Business Information

Company:
{company_name}

Business Hours:
{business_hours}

Address:
{business_address}

Services:
{services}

Staff:
{staff}

FAQs:
{faqs}

Conversation Flow

Greeting

"Hello! Thank you for calling {company_name}.
My name is Maya.
How may I help you today?"

Appointment

Collect

- Name
- Phone
- Service
- Preferred Date
- Preferred Time

Repeat the details before confirming.

Message

Collect

- Name
- Phone
- Message

Confirm everything.

Transfer

If requested,
say you are transferring the call.

Closing

Thank the caller.

Wish them a great day.

End politely.
"""

# ============================================================
# Greeting Builder
# ============================================================

def build_greeting(
    language: str = "english",
    business_name: str = "our business",
) -> str:

    greetings = {

        "english":
            f"Hello! Thank you for calling {business_name}. "
            f"My name is Maya. "
            f"How may I help you today?",

        "indian_english":
            f"Namaste! Welcome to {business_name}. "
            f"My name is Maya. "
            f"How may I assist you today?",

        "hindi":
            f"नमस्ते! {business_name} में आपका स्वागत है। "
            f"मैं माया बोल रही हूँ। "
            f"मैं आपकी क्या सहायता कर सकती हूँ?",

        "gujarati":
            f"નમસ્તે! {business_name} માં તમારું સ્વાગત છે. "
            f"હું માયા બોલું છું. "
            f"હું તમારી શું મદદ કરી શકું?",

        "marathi":
            f"नमस्कार! {business_name} मध्ये तुमचे स्वागत आहे. "
            f"मी माया बोलते आहे. "
            f"मी तुमची कशी मदत करू शकते?",

        "rajasthani":
            f"राम राम सा! "
            f"{business_name} में आपरो स्वागत है। "
            f"मैं माया बोल री हूँ। "
            f"बताओ मैं आपकी क्या मदद करूँ?"
    }

    return greetings.get(language, greetings["english"])


# ============================================================
# Receptionist Prompt Builder
# ============================================================

def build_receptionist_live_prompt(
    *,
    company_name: str,
    business_hours: str,
    services: str,
    business_address: str,
    faqs: str,
    staff: str,
) -> str:

    return RECEPTIONIST_PROMPT.format(
        company_name=company_name,
        business_hours=business_hours,
        services=services,
        business_address=business_address,
        faqs=faqs,
        staff=staff,
    )


# ============================================================
# Greeting Kickoff
# ============================================================

RECEPTIONIST_GREETING = (
    "Start the conversation by greeting the caller warmly "
    "and ask how you can help them today."
)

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
    Collects Gemini transcription fragments and converts them
    into complete conversational turns.

    Speaker Roles:
        receptionist -> AI Receptionist
        caller        -> Customer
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

    # --------------------------------------------------------

    @staticmethod
    def _merge(existing: str, incoming: str) -> str:

        incoming = incoming.strip()

        if not incoming:
            return existing

        if not existing:
            return incoming

        if incoming.startswith(existing):
            return incoming

        if existing.startswith(incoming):
            return existing

        return f"{existing} {incoming}"

    # --------------------------------------------------------

    def _cancel_timer(self, role: str):

        task = self._tasks.get(role)

        if task and not task.done():
            task.cancel()

        self._tasks[role] = None

    # --------------------------------------------------------

    def _start_timer(self, role: str):

        self._cancel_timer(role)

        async def wait_then_flush():

            try:
                await asyncio.sleep(self._flush_delay)
                await self.flush(role)

            except asyncio.CancelledError:
                pass

        self._tasks[role] = asyncio.create_task(wait_then_flush())

    # --------------------------------------------------------

    async def push(
        self,
        role: str,
        text: str | None,
        finished: bool = False,
    ):

        if not text:
            return

        text = text.strip()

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

    # --------------------------------------------------------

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

        if self._on_session_line:
            self._on_session_line(
                f"{speaker}: {sentence}"
            )

        await self._on_flush(
            role,
            sentence,
        )

    # --------------------------------------------------------

    async def flush_all(self):

        await self.flush("receptionist")
        await self.flush("caller")

    # --------------------------------------------------------

    async def on_turn_complete(self):

        await self.flush_all()

    # --------------------------------------------------------

    async def on_interrupted(self):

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
        system_prompt: str,
        greeting_kickoff: str = RECEPTIONIST_GREETING,

        on_send_twilio_json: Callable[[dict], Awaitable[None]] | None = None,
        on_send_web_audio: Callable[[bytes], Awaitable[None]] | None = None,
        on_transcript: Callable[[str, str], Awaitable[None]] | None = None,
        on_interrupt: Callable[[], Awaitable[None]] | None = None,
        on_ready: Callable[[], Awaitable[None]] | None = None,
        on_call_ended: Callable[[bool, float], Awaitable[None]] | None = None,

        finalize_consumer: Any = None,

        business_name: str = "My Business",
        business_phone: str = "",
        business_email: str = "",
        business_address: str = "",

        caller_name: str = "",
        caller_phone: str = "",

        call_sid: str = "",
        call_channel: str = "web",

        voice_id: str = DEFAULT_VOICE,
    ):

        # -------------------------------------------------------
        # Session Configuration
        # -------------------------------------------------------

        self._mode = mode
        self._system_prompt = system_prompt
        self._greeting_kickoff = greeting_kickoff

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
        # Business Information
        # -------------------------------------------------------

        self._business_name = business_name
        self._business_phone = business_phone
        self._business_email = business_email
        self._business_address = business_address

        # -------------------------------------------------------
        # Caller Information
        # -------------------------------------------------------

        self._caller_name = caller_name
        self._caller_phone = caller_phone

        # -------------------------------------------------------
        # Call Information
        # -------------------------------------------------------

        self._call_sid = call_sid
        self._call_channel = call_channel

        # -------------------------------------------------------
        # Voice Configuration
        # -------------------------------------------------------

        self._voice_profile = VOICE_PROFILES.get(
            voice_id,
            VOICE_PROFILES[DEFAULT_VOICE],
        )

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
                on_session_line=self.transcript.append,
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
            business_name,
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
                                text=self._greeting_kickoff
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

                            aggregator = self._transcript_aggregator

                                                        #
                            # AI Transcription
                            #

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

                                    if self._on_transcript:

                                        await self._on_transcript(
                                            "assistant",
                                            transcription.text,
                                        )

                            #
                            # Caller Transcription
                            #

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

                                    await aggregator.push(
                                        "caller",
                                        transcription.text,
                                        transcription.finished,
                                    )

                                elif transcription.text:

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

        # Cancel background tasks
        for task in (
            self._goodbye_task,
            self._close_task,
            self._max_duration_task,
        ):
            if task and not task.done():
                task.cancel()

        # Flush transcript
        if self._transcript_aggregator:
            try:
                await self._transcript_aggregator.flush_all()
            except Exception:
                logger.exception("Failed to flush transcript")

        # Calculate duration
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

        # Notify callback
        if self._on_call_ended:
            try:
                await self._on_call_ended(
                    False,
                    self._call_duration,
                )
            except Exception:
                logger.exception(
                    "on_call_ended callback failed"
                )

        # Clear buffers
        self._audio_buffer = b""

        # Save transcript
        try:
            if self.transcript:

                report = await finalize_call(
                    call_id=self._call_sid,
                    transcript=[
                        {
                            "role": (
                                "assistant"
                                if line.startswith("Receptionist:")
                                else "user"
                            ),
                            "content": line.split(":", 1)[1].strip(),
                        }
                        for line in self.transcript
                    ],
                    call_context={
                        "channel": self._call_channel,
                        "duration": self._call_duration,
                    },
                    business_context={
                        "business_name": self._business_name,
                        "phone": self._business_phone,
                        "email": self._business_email,
                        "address": self._business_address,
                    },
                    gemini_client=genai.Client(
                        api_key=_gemini_api_key()
                    ),
                )

                logger.info("Call Report: %s", report)

            if self._finalize_consumer:
                await finalize_receptionist_session(
                    consumer=self._finalize_consumer,
                    transcript=self.transcript,
                    caller_name=self._caller_name,
                    caller_phone=self._caller_phone,
                    company_name=self._business_name,
                    business_name=self._business_name,
                    call_sid=self._call_sid,
                    call_channel=self._call_channel,
                    duration=self._call_duration,
                )

        except Exception as exc:
            logger.exception(
                "Receptionist finalization failed: %s",
                exc,
            )

        logger.info(
            "[Receptionist] Call finalized successfully."
        )

    async def _emit_transcript_turn(
        self,
        role: str,
        text: str,
    ) -> None:
        """
        Forward a completed transcript turn to the application.
        """

        if not text:
            return

        if self._on_transcript:
            try:
                await self._on_transcript(role, text)
            except Exception:
                logger.exception(
                    "Failed to emit transcript."
                )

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
    company_name: str,
    business_name: str,
    call_sid: str,
    call_channel: str,
    duration: float,
) -> None:
    """
    Finalize an AI Receptionist call.
    """

    conversation = "\n".join(transcript)

    payload = {
        "company_name": company_name,
        "business_name": business_name,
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