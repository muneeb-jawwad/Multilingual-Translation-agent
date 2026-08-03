"""Provider-neutral exceptions used across application layers."""


class LLMServiceError(RuntimeError):
    """Raised when an upstream LLM request or response is unusable."""


class LLMConfigurationError(LLMServiceError):
    """Raised when required LLM configuration has not been supplied."""


class LLMQuotaError(LLMServiceError):
    """Raised when the provider account has exhausted its available quota."""


class SpeechToTextServiceError(RuntimeError):
    """Raised when a speech-to-text request or response is unusable."""


class SpeechToTextConfigurationError(SpeechToTextServiceError):
    """Raised when required speech-to-text configuration has not been supplied."""


class SpeechToTextQuotaError(SpeechToTextServiceError):
    """Raised when the provider account has exhausted its available quota."""


class WhisperServiceError(SpeechToTextServiceError):
    """Compatibility name for historical Whisper-specific exceptions."""


class WhisperConfigurationError(SpeechToTextConfigurationError):
    """Compatibility name for historical Whisper-specific exceptions."""


class WhisperQuotaError(SpeechToTextQuotaError):
    """Compatibility name for historical Whisper-specific exceptions."""
