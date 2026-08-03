"""Translation domain service, decoupled from its provider implementation."""

from services.protocols import TranslationProvider


class LLMTranslationService:
    """Translates corrected text through the configured translation provider."""

    def __init__(self, provider: TranslationProvider) -> None:
        self._provider = provider

    async def translate(self, corrected_text: str, target_language: str) -> str:
        """Translate text and return only the final translated message."""
        output = await self._provider.translate_text(corrected_text, target_language)
        return output.translated_text

    def _get_combined_translator(self):
        """Return the provider's combined analysis+translation callable, if available."""
        return getattr(self._provider, "analyze_and_translate", None)
