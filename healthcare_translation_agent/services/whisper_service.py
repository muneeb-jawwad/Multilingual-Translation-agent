"""Transport-independent speech-to-text facade and compatibility exports."""

from core.exceptions import (
    SpeechToTextConfigurationError,
    SpeechToTextQuotaError,
    SpeechToTextServiceError,
    WhisperConfigurationError,
    WhisperQuotaError,
    WhisperServiceError,
)
from providers.groq.groq_speech_provider import GroqSpeechToTextService
from services.protocols import SpeechToTextProvider


class SpeechToTextService:
    """Thin facade around a replaceable speech-to-text provider."""

    def __init__(self, provider: SpeechToTextProvider) -> None:
        self._provider = provider

    async def transcribe_audio(
        self, file_bytes: bytes, filename: str, content_type: str | None = None
    ) -> str:
        return await self._provider.transcribe_audio(file_bytes, filename, content_type)

    async def close(self) -> None:
        close_handler = getattr(self._provider, "close", None)
        if callable(close_handler):
            await close_handler()


WhisperSpeechToTextService = GroqSpeechToTextService

__all__ = [
    "GroqSpeechToTextService", "SpeechToTextConfigurationError", "SpeechToTextProvider",
    "SpeechToTextQuotaError", "SpeechToTextService", "SpeechToTextServiceError",
    "WhisperConfigurationError", "WhisperQuotaError", "WhisperServiceError",
    "WhisperSpeechToTextService",
]
