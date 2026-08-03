"""Text-to-speech domain service."""

from services.protocols import SpeechSynthesisProvider


class TextToSpeechService:
    """Produces an audio rendition of translated text through the selected provider."""

    def __init__(self, provider: SpeechSynthesisProvider) -> None:
        self._provider = provider

    async def synthesize(self, text: str, response_format: str = "wav") -> bytes:
        """Return audio bytes for the supplied translated text."""
        return await self._provider.synthesize_speech(text, response_format)
