"""Orchestration for the text translation workflow."""

import threading
from typing import Tuple

from models.schemas import TranslateRequest, TranslateResponse
from services.protocols import TextAnalysisProvider
from services.translation_service import LLMTranslationService


class TranslationPipeline:
    """Coordinates analysis/correction before translating the corrected text."""

    def __init__(self, analysis_service: TextAnalysisProvider, translation_service: LLMTranslationService) -> None:
        self._analysis_service = analysis_service
        self._translation_service = translation_service

    async def process(self, request: TranslateRequest) -> TranslateResponse:
        """Execute the text pipeline, using a single combined LLM call when the provider supports it."""
        return await self._analyze_and_translate(request.text, request.target_language)

    async def _analyze_and_translate(self, text: str, target_language: str) -> TranslateResponse:
        combined_method = getattr(self._translation_service, "_get_combined_translator", None)
        if combined_method is not None:
            translator = combined_method()
            if translator is not None:
                cache_key = (text, target_language)
                cached = _translation_cache.get(cache_key)
                if cached is not None:
                    return cached
                result = await translator(text, target_language)
                result.success = True
                _translation_cache.put(cache_key, result)
                return result
        analysis = await self._analysis_service.analyze_text(text)
        translated_text = await self._translation_service.translate(
            analysis.corrected_text, target_language
        )
        return TranslateResponse(**analysis.model_dump(), translated_text=translated_text)


class _TranslationCache:
    """Thread-safe bounded LRU cache for translation results."""

    def __init__(self, maxsize: int = 256) -> None:
        self._maxsize = maxsize
        self._data: dict[Tuple[str, str], TranslateResponse] = {}
        self._lock = threading.Lock()

    def get(self, key: Tuple[str, str]) -> TranslateResponse | None:
        with self._lock:
            return self._data.get(key)

    def put(self, key: Tuple[str, str], value: TranslateResponse) -> None:
        with self._lock:
            if len(self._data) >= self._maxsize:
                oldest = next(iter(self._data))
                del self._data[oldest]
            self._data[key] = value


_translation_cache = _TranslationCache(maxsize=256)
