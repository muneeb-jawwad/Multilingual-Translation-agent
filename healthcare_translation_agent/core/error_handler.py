"""Transport-neutral mapping of expected provider failures."""

from dataclasses import dataclass

from core.exceptions import (
    LLMConfigurationError,
    LLMQuotaError,
    LLMServiceError,
    SpeechToTextConfigurationError,
    SpeechToTextQuotaError,
    SpeechToTextServiceError,
)


@dataclass(frozen=True)
class ErrorMapping:
    """A safe, transport-independent description of a provider failure."""

    status_code: int
    detail: str
    category: str


def map_service_error(error: Exception, *, operation: str) -> ErrorMapping | None:
    """Map known provider errors once for REST, WebSocket, and future adapters."""
    _speech_ops = {"Speech", "SpeechToText", "STT"}

    if isinstance(error, LLMConfigurationError):
        label = "Text-to-speech" if operation in _speech_ops else "Translation"
        return ErrorMapping(503, f"{label} service is not configured.", "unavailable")
    if isinstance(error, SpeechToTextConfigurationError):
        return ErrorMapping(503, "Speech-to-text service is not configured.", "unavailable")
    if isinstance(error, LLMQuotaError):
        label = "Text-to-speech" if operation in _speech_ops else "Translation"
        return ErrorMapping(429, f"{label} provider quota or rate limit exceeded.", "quota_exceeded")
    if isinstance(error, SpeechToTextQuotaError):
        return ErrorMapping(429, "Speech-to-text provider quota or rate limit exceeded.", "quota_exceeded")
    if isinstance(error, SpeechToTextServiceError):
        message = str(error)
        lowered = message.lower()
        if "empty" in lowered or "unsupported" in lowered:
            return ErrorMapping(400, message, "invalid_input")
        if "timed out" in lowered:
            return ErrorMapping(504, message, "timeout")
        return ErrorMapping(502, message, "provider_failed")
    if isinstance(error, LLMServiceError):
        label = "Text-to-speech" if operation in _speech_ops else "Translation"
        return ErrorMapping(502, f"{label} provider could not process the request.", "provider_failed")
    if isinstance(error, ValueError):
        return ErrorMapping(400, str(error), "invalid_input")
    return None
