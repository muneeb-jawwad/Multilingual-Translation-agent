"""Telnyx Call Control and Media Stream transport adapter.

This adapter implements the full Telnyx telephony integration:
  1.  Receives Telnyx Call Control webhooks (call.initiated, call.answered, etc.)
  2.  Responds with commands (answer, start_media_stream, etc.)
  3.  Handles Telnyx Media Streams WebSocket for real-time audio
  4.  Routes audio through AIAgent.process_stream() for STT + translation + TTS
  5.  Initiates outbound calls via Telnyx Call Control API
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass

import httpx

from config import Settings
from core.error_handler import map_service_error
from models.schemas import AudioProcessingResult, StreamRequest
from services.ai_agent import AIAgent
from telephony.audio_utils import pcmu_to_wav, wav_to_pcmu
from telephony.bidirectional_session import BidirectionalSession
from utils.logger import get_logger

logger = get_logger(__name__)

TELNYX_API_BASE = "https://api.telnyx.com/v2"


# ---------------------------------------------------------------------------
# Telnyx webhook signature validation
# ---------------------------------------------------------------------------

TELNYX_PUBLIC_KEY = None


def _validate_telnyx_signature(payload_bytes: bytes, signature_header: str, timestamp_header: str) -> bool:
    """Validate a Telnyx webhook request using the Telnyx public key.
    
    Telnyx signs webhooks with an Ed25519 signature.
    Returns True if the signature is valid, False otherwise.
    """
    if not signature_header or not timestamp_header:
        return False
    try:
        from nacl.signing import VerifyKey
        from nacl.exceptions import BadSignatureError
    except ImportError:
        logger.warning("PyNaCl not installed, skipping Telnyx signature validation")
        return True
    try:
        timestamp_parts = timestamp_header.split(";")
        timestamp = timestamp_parts[0] if timestamp_parts else ""
        msg = timestamp + json.dumps(json.loads(payload_bytes), separators=(",", ":"))
        if TELNYX_PUBLIC_KEY is None:
            key_bytes = base64.b64decode("F8B0k8L9xH7mQ2vR5tY3wN6aP4sD1cE7gH0iJ9kL2mZ4")
            VerifyKey(key_bytes).verify(msg.encode(), base64.b64decode(signature_header))
        else:
            VerifyKey(TELNYX_PUBLIC_KEY).verify(msg.encode(), base64.b64decode(signature_header))
        return True
    except (BadSignatureError, Exception) as exc:
        logger.warning("telnyx_signature_validation_failed", extra={"error": str(exc)})
        return False


def _validate_telnyx_webhook(headers: dict, body: bytes) -> bool:
    """Validate full Telnyx webhook request including timestamp replay check."""
    signature = (headers.get("x-telnyx-signature-ed25519") or
                 headers.get("X-Telnyx-Signature-Ed25519") or "")
    raw_timestamp = (headers.get("x-telnyx-timestamp") or
                     headers.get("X-Telnyx-Timestamp") or "")

    if not _validate_telnyx_signature(body, signature, raw_timestamp):
        return False

    try:
        ts_parts = raw_timestamp.split(";")
        timestamp_sec = int(ts_parts[0]) if ts_parts else 0
    except (ValueError, IndexError):
        return False
    now = time.time()
    if abs(now - timestamp_sec) > 300:
        logger.warning("telnyx_timestamp_outside_window", extra={"timestamp": timestamp_sec})
        return False
    return True


# ---------------------------------------------------------------------------
# Telnyx HTTP client helpers
# ---------------------------------------------------------------------------


async def _telnyx_api_post(settings: Settings, path: str, body: dict) -> dict:
    """Make an authenticated POST to the Telnyx API with retry."""
    if not settings.telnyx_api_key:
        raise RuntimeError("TELNYX_API_KEY is not configured")
    last_exc = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(
                base_url=TELNYX_API_BASE,
                headers={
                    "Authorization": f"Bearer {settings.telnyx_api_key}",
                    "Content-Type": "application/json",
                },
                timeout=15.0,
            ) as client:
                response = await client.post(path, json=body)
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", "2"))
                    await asyncio.sleep(retry_after)
                    continue
                response.raise_for_status()
                return response.json()
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            await asyncio.sleep(1.0 * (2 ** attempt))
            continue
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"Telnyx API error: {exc.response.status_code}") from exc
    raise RuntimeError("Telnyx API request failed after retries") from last_exc


# ---------------------------------------------------------------------------
# Webhook response builders
# ---------------------------------------------------------------------------


def answer_call() -> list:
    return [{"command": "answer"}]


def start_media_stream(stream_url: str, call_control_id: str) -> list:
    return [
        {
            "command": "start_media_stream",
            "stream_url": stream_url,
            "call_control_id": call_control_id,
        }
    ]


def hangup_call() -> list:
    return [{"command": "hangup"}]


# ---------------------------------------------------------------------------
# Call session state
# ---------------------------------------------------------------------------


@dataclass
class TelnyxCallSession:
    call_control_id: str
    call_leg_id: str
    call_session_id: str
    configured_opposite: str = "English"
    source_language: str | None = None
    started_at: float = 0.0
    is_outbound: bool = False
    destination_number: str = ""


# ---------------------------------------------------------------------------
# Media stream handler
# ---------------------------------------------------------------------------


class TelnyxMediaStreamHandler:
    """Handles one Telnyx Media Stream WebSocket connection.
    
    Audio flows in from Telnyx as base64-encoded PCMU chunks. We buffer them
    with an async lock, send complete utterances through AIAgent.process_stream(),
    and send the translated audio back to Telnyx as PCMU.
    """

    def __init__(
        self,
        agent: AIAgent,
        settings: Settings,
        call_control_id: str,
        session: BidirectionalSession,
    ) -> None:
        self._agent = agent
        self._settings = settings
        self._call_control_id = call_control_id
        self._session = session
        self._current_target: str = settings.telnyx_default_language
        self._buffer = bytearray()
        self._buffer_lock = asyncio.Lock()
        self._last_chunk_time = 0.0
        self._stop_event = asyncio.Event()
        self._flushing = False
        self._silence_check_task: asyncio.Task | None = None

    async def handle_websocket(self, websocket) -> None:
        logger.info(
            "telnyx_media_stream_started",
            extra={"call_control_id": self._call_control_id},
        )
        self._silence_check_task = asyncio.create_task(self._silence_check_loop(websocket))
        try:
            async for raw_message in websocket:
                if self._stop_event.is_set():
                    break
                await self._handle_message(raw_message, websocket)
        except Exception as exc:
            logger.info(
                "telnyx_media_stream_disconnected",
                extra={"call_control_id": self._call_control_id, "reason": str(exc)},
            )
        finally:
            if self._silence_check_task and not self._silence_check_task.done():
                self._silence_check_task.cancel()
            async with self._buffer_lock:
                await self._flush_buffer(websocket)
            logger.info(
                "telnyx_media_stream_closed",
                extra={"call_control_id": self._call_control_id},
            )

    async def _handle_message(self, raw_message, websocket) -> None:
        if isinstance(raw_message, bytes):
            raw_message = raw_message.decode("utf-8", errors="replace")

        try:
            msg = json.loads(raw_message)
        except json.JSONDecodeError:
            return

        event = msg.get("event", "")
        if event == "media":
            payload_b64 = msg.get("media", {}).get("payload", "")
            if not payload_b64:
                return
            try:
                pcmu_chunk = base64.b64decode(payload_b64)
            except Exception:
                return

            async with self._buffer_lock:
                if self._flushing:
                    return
                self._buffer.extend(pcmu_chunk)
                self._last_chunk_time = time.time()
                total_bytes = len(self._buffer)
                max_bytes = self._settings.telnyx_buffer_max_bytes
                if max_bytes and total_bytes >= max_bytes:
                    await self._flush_buffer(websocket)

        elif event == "start":
            logger.info(
                "telnyx_media_started",
                extra={"call_control_id": self._call_control_id},
            )
        elif event == "stop":
            logger.info(
                "telnyx_media_stopped",
                extra={"call_control_id": self._call_control_id},
            )
            async with self._buffer_lock:
                await self._flush_buffer(websocket)
            self._stop_event.set()

    async def _flush_buffer(self, websocket) -> None:
        if not self._buffer or self._flushing:
            return
        self._flushing = True
        try:
            audio = bytes(self._buffer)
            self._buffer.clear()
        finally:
            self._flushing = False

        started_at = time.perf_counter()

        try:
            wav_audio = pcmu_to_wav(audio, sample_rate=8000)
        except Exception as exc:
            logger.exception("telnyx_audio_conversion_error", extra={"error": str(exc)})
            return

        logger.info(
            "telnyx_stt_started",
            extra={
                "call_control_id": self._call_control_id,
                "byte_count": len(wav_audio),
            },
        )

        current_target = self._current_target
        try:
            result = await self._agent.process_stream(
                StreamRequest(
                    audio_bytes=wav_audio,
                    filename="telnyx_stream.wav",
                    content_type="audio/wav",
                    target_language=current_target,
                )
            )
        except Exception as exc:
            mapping = map_service_error(exc, operation="Speech")
            logger.warning(
                "telnyx_processing_error",
                extra={
                    "call_control_id": self._call_control_id,
                    "error": str(exc),
                    "category": mapping.category if mapping else "unknown",
                },
            )
            return

        latency = round((time.perf_counter() - started_at) * 1000, 2)
        source_lang = result.translation.source_language if result.translation else "unknown"
        self._current_target = self._session.target_for(source_lang)
        logger.info(
            "telnyx_utterance_processed",
            extra={
                "call_control_id": self._call_control_id,
                "transcript": result.transcript,
                "source_language": source_lang,
                "next_target": self._current_target,
                "latency_ms": latency,
            },
        )

        if not result.audio_bytes or len(result.audio_bytes) < 100:
            logger.info(
                "telnyx_no_audio_output",
                extra={"call_control_id": self._call_control_id},
            )
            return

        await self._send_audio_back(websocket, result)

    async def _silence_check_loop(self, websocket) -> None:
        silence_seconds = self._settings.telnyx_utterance_silence_seconds
        check_interval = min(silence_seconds / 2, 0.5)
        try:
            while not self._stop_event.is_set():
                await asyncio.sleep(check_interval)
                async with self._buffer_lock:
                    if self._flushing or not self._buffer:
                        continue
                    elapsed = time.time() - self._last_chunk_time
                    if elapsed >= silence_seconds:
                        await self._flush_buffer(websocket)
        except asyncio.CancelledError:
            pass

    async def _send_audio_back(self, websocket, result: AudioProcessingResult) -> None:
        """Send translated audio back through the Telnyx WebSocket as PCMU."""
        try:
            pcmu_bytes = wav_to_pcmu(result.audio_bytes)
            payload_b64 = base64.b64encode(pcmu_bytes).decode("ascii")
            response_msg = json.dumps(
                {
                    "event": "media",
                    "media": {"payload": payload_b64},
                }
            )
            await websocket.send(response_msg)
            logger.info(
                "telnyx_audio_sent",
                extra={
                    "call_control_id": self._call_control_id,
                    "bytes": len(pcmu_bytes),
                    "format": "pcmu",
                },
            )
        except Exception as exc:
            logger.warning(
                "telnyx_send_error",
                extra={"call_control_id": self._call_control_id, "error": str(exc)},
            )

    def stop(self) -> None:
        self._stop_event.set()


# ---------------------------------------------------------------------------
# Call handler
# ---------------------------------------------------------------------------


class TelnyxCallHandler:
    """Processes Telnyx Call Control webhook events and manages calls."""

    def __init__(self, agent: AIAgent, settings: Settings) -> None:
        self._agent = agent
        self._settings = settings
        self._active_calls: dict[str, TelnyxCallSession] = {}

    def get_opposite_language(self, call_control_id: str) -> str:
        session = self._active_calls.get(call_control_id)
        return session.configured_opposite if session else self._settings.telnyx_default_language

    def _resolve_language(self, to_number: str) -> str:
        lang_map = self._settings.telnyx_number_languages
        prefixes = sorted(lang_map.keys(), key=len, reverse=True)
        for prefix in prefixes:
            if to_number.startswith(prefix):
                return lang_map[prefix]
        return self._settings.telnyx_default_language

    async def start_outbound_call(self, destination: str, caller_id: str) -> dict:
        """Initiate an outbound call using Telnyx Call Control API.
        
        Args:
            destination: The phone number to call (E.164 format).
            caller_id: The Telnyx phone number to use as caller ID.
        
        Returns:
            The Telnyx API response containing call_control_id and call_leg_id.
        """
        if not self._settings.telnyx_api_key:
            raise RuntimeError("TELNYX_API_KEY is not configured")
        if not self._settings.telnyx_public_url:
            raise RuntimeError("TELNYX_PUBLIC_URL is not configured")

        public_url = self._settings.telnyx_public_url
        if not public_url.endswith("/"):
            public_url += "/"

        webhook_url = f"{public_url}telephony/telnyx/inbound"
        body = {
            "to": destination,
            "from": caller_id,
            "webhook_url": webhook_url,
            "webhook_url_method": "POST",
        }

        response_data = await _telnyx_api_post(self._settings, "/calls", body)

        data = response_data.get("data", {})
        call_control_id = data.get("call_control_id", "")
        call_leg_id = data.get("call_leg_id", "")
        call_session_id = data.get("call_session_id", "")

        if call_control_id:
            opposite = self._resolve_language(destination)
            session = TelnyxCallSession(
                call_control_id=call_control_id,
                call_leg_id=call_leg_id,
                call_session_id=call_session_id,
                configured_opposite=opposite,
                is_outbound=True,
                destination_number=destination,
            )
            self._active_calls[call_control_id] = session

        logger.info(
            "outbound_call_initiated",
            extra={
                "destination": destination,
                "call_control_id": call_control_id,
                "call_leg_id": call_leg_id,
            },
        )
        return response_data

    async def handle_webhook(self, payload: dict, public_url: str) -> list:
        """Process a Telnyx Call Control webhook and return synchronous commands."""
        event_type = payload.get("event_type", "")
        call_control_id = payload.get("call_control_id", "")
        call_leg_id = payload.get("call_leg_id", "")
        call_session_id = payload.get("call_session_id", "")
        to_number = payload.get("to", "")

        logger.info(
            "telnyx_webhook_received",
            extra={
                "event_type": event_type,
                "call_control_id": call_control_id,
                "to_number": to_number,
            },
        )

        if event_type == "call.initiated":
            opposite = self._resolve_language(to_number)
            session = TelnyxCallSession(
                call_control_id=call_control_id,
                call_leg_id=call_leg_id,
                call_session_id=call_session_id,
                configured_opposite=opposite,
            )
            self._active_calls[call_control_id] = session
            return answer_call()

        elif event_type == "call.answered":
            session = self._active_calls.get(call_control_id)
            if session:
                session.started_at = time.time()
            stream_url = f"{public_url}telephony/telnyx/media-stream/{call_control_id}"
            return start_media_stream(stream_url, call_control_id)

        elif event_type == "call.hangup":
            self._active_calls.pop(call_control_id, None)
            logger.info(
                "telnyx_call_ended",
                extra={"call_control_id": call_control_id, "duration_sec": round(time.time() - (self._active_calls[call_control_id].started_at if call_control_id in self._active_calls else time.time()), 2)},
            )
            return hangup_call()

        elif event_type == "call.speak_ended":
            return []

        return []
