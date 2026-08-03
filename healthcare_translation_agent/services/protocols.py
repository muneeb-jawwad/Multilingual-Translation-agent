"""Provider contracts used by transport-independent business services."""

from typing import Protocol

from models.schemas import TextAnalysis, TranslationOutput


class TextAnalysisProvider(Protocol):
    async def analyze_text(self, text: str) -> TextAnalysis: ...


class TranslationProvider(Protocol):
    async def translate_text(self, text: str, target_language: str) -> TranslationOutput: ...


class SpeechSynthesisProvider(Protocol):
    async def synthesize_speech(self, text: str, response_format: str = "wav") -> bytes: ...


class SpeechToTextProvider(Protocol):
    async def transcribe_audio(
        self, file_bytes: bytes, filename: str, content_type: str | None = None
    ) -> str: ...


class OutboundCallProvider(Protocol):
    async def initiate_call(self, destination: str, caller_id: str, webhook_url: str) -> dict: ...
