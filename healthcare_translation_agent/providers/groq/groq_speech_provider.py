"""Groq implementation of the speech-to-text provider contract."""

import asyncio
import time
from pathlib import Path

import httpx

from config import Settings
from core.exceptions import WhisperConfigurationError, WhisperQuotaError, WhisperServiceError
from services.protocols import SpeechToTextProvider
from utils.logger import get_logger

logger = get_logger(__name__)


class GroqSpeechToTextService(SpeechToTextProvider):
    """Send uploaded audio to Groq's Whisper-compatible transcription endpoint."""

    ALLOWED_SUFFIXES = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4", ".mpeg", ".m4p", ".aac"}
    ALLOWED_CONTENT_TYPES = {
        "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/mp4", "audio/x-m4a",
        "audio/webm", "audio/ogg", "application/ogg", "video/mp4", "video/webm", "audio/aac", "audio/x-aac",
    }

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._clients: list[httpx.AsyncClient] = []
        if settings.groq_api_key:
            self._clients.append(httpx.AsyncClient(
                base_url="https://api.groq.com/openai/v1",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                timeout=settings.groq_timeout_seconds,
            ))
        self._consecutive_failures = 0

    async def close(self) -> None:
        for client in self._clients:
            await client.aclose()

    async def transcribe_audio(self, file_bytes: bytes, filename: str, content_type: str | None = None) -> str:
        if not file_bytes:
            raise WhisperServiceError("Uploaded audio file is empty")
        if not self._clients:
            raise WhisperConfigurationError("GROQ_API_KEY is missing")
        if Path(filename).suffix.lower() not in self.ALLOWED_SUFFIXES:
            raise WhisperServiceError("Unsupported audio file format")
        if content_type and content_type != "application/octet-stream":
            base_ct = content_type.split(";")[0].strip()
            if base_ct not in self.ALLOWED_CONTENT_TYPES:
                raise WhisperServiceError("Unsupported audio content type")
        logger.info("speech_to_text_upload_received", extra={"file_name": filename, "byte_count": len(file_bytes), "content_type_value": content_type or "unknown"})
        started_at = time.perf_counter()

        for attempt in range(3):
            try:
                response = await self._clients[0].post(
                    "/audio/transcriptions",
                    files={"file": (filename, file_bytes, content_type or "application/octet-stream")},
                    data={"model": self._settings.groq_speech_model, "response_format": "json"},
                )
            except httpx.TimeoutException:
                if attempt < 2:
                    await asyncio.sleep(1.0 * (2 ** attempt))
                    continue
                raise WhisperServiceError("Groq transcription timed out")
            except httpx.HTTPError:
                if attempt < 2:
                    await asyncio.sleep(1.0 * (2 ** attempt))
                    continue
                raise WhisperServiceError("Groq API request failed")

            if response.status_code == 429:
                if attempt < 2:
                    retry_after = int(response.headers.get("Retry-After", "2"))
                    await asyncio.sleep(retry_after)
                    continue
                raise WhisperQuotaError("Groq API quota or rate limit exceeded")
            if response.status_code == 401:
                raise WhisperConfigurationError("Groq API key is invalid")
            if response.status_code >= 500:
                if attempt < 2:
                    await asyncio.sleep(2.0 * (2 ** attempt))
                    continue
                raise WhisperServiceError("Groq service returned an internal error")

            try:
                response.raise_for_status()
                transcript = (response.json().get("text") or "").strip()
            except httpx.HTTPStatusError as exc:
                raise WhisperServiceError("Groq transcription failed") from exc
            except ValueError as exc:
                raise WhisperServiceError("Groq returned an invalid response payload") from exc
            if not transcript:
                raise WhisperServiceError("Groq returned an empty transcript")
            self._consecutive_failures = 0
            logger.info("speech_to_text_transcript_generated", extra={"transcript_length": len(transcript), "duration_seconds": round(time.perf_counter() - started_at, 3)})
            return transcript

        raise WhisperServiceError("Groq transcription failed after retries")
