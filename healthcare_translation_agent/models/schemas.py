"""Request and response contracts for the public API and service boundary."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TranslateRequest(BaseModel):
    """Text and desired output language supplied by a conversation participant."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(..., min_length=1, max_length=5000, examples=["Doctor mera pait dard kar raha hai."])
    target_language: str = Field(..., min_length=2, max_length=80, examples=["English"])

    @field_validator("text", "target_language")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        """Reject whitespace-only values after Pydantic strips them."""
        if not value:
            raise ValueError("must not be blank")
        return value


# The existing public REST contract keeps its original name.  This alias names the
# same transport-independent contract for agent and future-adapter code.
TextRequest = TranslateRequest


class TextAnalysis(BaseModel):
    """Structured LLM output describing and correcting the source message."""

    model_config = ConfigDict(extra="forbid")

    source_language: str = Field(..., min_length=1, max_length=80)
    tone: str = Field(..., min_length=1, max_length=80)
    emotion: str = Field(..., min_length=1, max_length=80)
    corrected_text: str = Field(..., min_length=1, max_length=6000)


class TranslateResponse(TextAnalysis):
    """Successful result returned to the client."""

    success: bool = True
    translated_text: str = Field(..., min_length=1, max_length=10000)


class TranslationOutput(BaseModel):
    """Narrow structured output used by a translation provider."""

    model_config = ConfigDict(extra="forbid")

    translated_text: str = Field(..., min_length=1, max_length=10000)


class AudioRequest(BaseModel):
    """Transport-independent audio input for the communication agent."""

    model_config = ConfigDict(extra="forbid")

    audio_bytes: bytes = Field(..., min_length=1)
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str | None = Field(default=None, max_length=100)
    target_language: str = Field(..., min_length=2, max_length=80)


class StreamRequest(AudioRequest):
    """An audio frame supplied by any live-media transport."""


class AudioProcessingResult(BaseModel):
    """Transport-neutral output from voice upload and live streaming paths."""

    transcript: str
    translation: TranslateResponse | None = None
    audio_bytes: bytes | None = None
