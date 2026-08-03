"""Background worker that processes incoming audio chunks through the existing pipeline."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Optional

from core.error_handler import map_service_error
from models.schemas import StreamRequest
from services.ai_agent import AIAgent
from telephony.bidirectional_session import BidirectionalSession
from utils.logger import get_logger
from websocket.audio_queue import AudioQueue, AudioStreamBuffer

logger = get_logger(__name__)


class AudioStreamWorker:
    """Processes queued audio chunks and streams translated audio back over a websocket."""

    def __init__(
        self,
        websocket,
        agent: AIAgent,
        queue: AudioQueue,
        target_language: str,
        buffer_max_bytes: int,
        buffer_max_chunks: int,
        utterance_silence_seconds: float,
        session: BidirectionalSession | None = None,
    ) -> None:
        self._websocket = websocket
        self._agent = agent
        self._queue = queue
        self._session = session or BidirectionalSession(configured_opposite=target_language)
        self._current_target = target_language
        self._buffer = AudioStreamBuffer(buffer_max_bytes, buffer_max_chunks)
        self._utterance_silence_seconds = utterance_silence_seconds
        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Stop a waiting worker promptly when its transport disconnects."""
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _run(self) -> None:
        try:
            while not self._stop_event.is_set():
                chunk = await self._next_chunk()
                if not chunk:
                    continue
                should_flush = self._buffer.add(chunk)
                if should_flush:
                    await self._flush_buffer("capacity")
        except asyncio.CancelledError:
            raise
        except (ConnectionResetError, RuntimeError) as exc:
            logger.warning("websocket_client_disconnected", extra={"reason": str(exc)})
        except Exception as exc:
            mapping = map_service_error(exc, operation="Speech")
            if mapping is not None:
                logger.warning("websocket_service_error", extra={"category": mapping.category, "reason": mapping.detail})
                return
            logger.exception("websocket_worker_error", extra={"reason": str(exc)})

    async def _next_chunk(self) -> bytes:
        """Wait indefinitely for a first chunk, or flush a paused utterance on silence."""
        if not self._buffer.has_audio:
            return await self._queue.get()
        try:
            return await asyncio.wait_for(
                self._queue.get(), timeout=self._utterance_silence_seconds
            )
        except asyncio.TimeoutError:
            await self._flush_buffer("silence")
            return b""

    async def _flush_buffer(self, reason: str) -> None:
        """Send one complete transport-neutral utterance to the existing agent workflow."""
        chunk_count = self._buffer.chunk_count
        audio = self._buffer.flush()
        if not audio:
            return
        started_at = time.perf_counter()
        logger.info(
            "websocket_buffer_flushed",
            extra={"reason": reason, "chunk_count": chunk_count, "byte_count": len(audio)},
        )
        logger.info("websocket_stt_started", extra={"byte_count": len(audio)})
        result = await self._agent.process_stream(
            StreamRequest(
                audio_bytes=audio,
                filename="stream.wav",
                content_type="audio/wav",
                target_language=self._current_target,
            )
        )
        source_lang = result.translation.source_language if result.translation else "unknown"
        self._current_target = self._session.target_for(source_lang)
        logger.info(
            "websocket_stt_completed",
            extra={
                "transcript": result.transcript,
                "source_language": source_lang,
                "next_target": self._current_target,
            },
        )
        if result.translation is None:
            raise RuntimeError("Stream processing completed without translation")
        logger.info(
            "websocket_translation_completed",
            extra={"translated_text": result.translation.translated_text},
        )
        audio_bytes = result.audio_bytes
        if audio_bytes is None:
            raise RuntimeError("Stream processing completed without synthesized audio")
        logger.info("websocket_tts_completed", extra={"bytes": len(audio_bytes)})
        await self._websocket.send_bytes(audio_bytes)
        logger.info(
            "websocket_audio_sent",
            extra={"latency_ms": round((time.perf_counter() - started_at) * 1000, 2)},
        )
