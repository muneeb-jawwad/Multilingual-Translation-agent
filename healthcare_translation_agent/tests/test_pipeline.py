import unittest

from models.schemas import TextAnalysis, TranslateRequest, TranslateResponse, TranslationOutput
from services.pipeline import TranslationPipeline, _TranslationCache
from services.translation_service import LLMTranslationService


class FakeAnalysisProvider:
    async def analyze_text(self, text: str) -> TextAnalysis:
        return TextAnalysis(source_language="Urdu", tone="neutral", emotion="calm", corrected_text=text)


class FakeCombinedProvider:
    async def analyze_text(self, text: str) -> TextAnalysis:
        return TextAnalysis(source_language="Urdu", tone="neutral", emotion="calm", corrected_text=text)

    async def translate_text(self, text: str, target_language: str) -> TranslationOutput:
        return TranslationOutput(translated_text=f"{target_language}:{text}")

    async def analyze_and_translate(self, text: str, target_language: str) -> TranslateResponse:
        return TranslateResponse(
            source_language="Urdu", tone="neutral", emotion="calm",
            corrected_text=text, translated_text=f"{target_language}:{text}",
        )


class TranslationPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_pipeline_with_combined_provider(self) -> None:
        provider = FakeCombinedProvider()
        pipeline = TranslationPipeline(provider, LLMTranslationService(provider))
        request = TranslateRequest(text="hello", target_language="French")
        result = await pipeline.process(request)
        self.assertEqual(result.source_language, "Urdu")
        self.assertEqual(result.translated_text, "French:hello")
        self.assertTrue(result.success)

    async def test_pipeline_falls_back_to_separate_calls(self) -> None:
        provider = FakeAnalysisProvider()

        class SimpleTranslationService:
            def __init__(self, p):
                self._provider = p

            def _get_combined_translator(self):
                return None

            async def translate(self, text, target):
                return f"{target}:{text}"

        pipeline = TranslationPipeline(provider, SimpleTranslationService(provider))
        request = TranslateRequest(text="hello", target_language="French")
        result = await pipeline.process(request)
        self.assertEqual(result.source_language, "Urdu")
        self.assertEqual(result.translated_text, "French:hello")


class TranslationCacheTests(unittest.TestCase):
    def test_cache_hit(self) -> None:
        cache = _TranslationCache(maxsize=10)
        key = ("hello", "French")
        response = TranslateResponse(
            source_language="English", tone="neutral", emotion="calm",
            corrected_text="hello", translated_text="bonjour",
        )
        cache.put(key, response)
        cached = cache.get(key)
        self.assertIsNotNone(cached)
        self.assertEqual(cached.translated_text, "bonjour")

    def test_cache_miss(self) -> None:
        cache = _TranslationCache(maxsize=10)
        result = cache.get(("missing", "key"))
        self.assertIsNone(result)

    def test_cache_evicts_oldest(self) -> None:
        cache = _TranslationCache(maxsize=2)
        cache.put(("a", "en"), TranslateResponse(source_language="en", tone="n", emotion="c", corrected_text="a", translated_text="a"))
        cache.put(("b", "en"), TranslateResponse(source_language="en", tone="n", emotion="c", corrected_text="b", translated_text="b"))
        cache.put(("c", "en"), TranslateResponse(source_language="en", tone="n", emotion="c", corrected_text="c", translated_text="c"))
        self.assertIsNone(cache.get(("a", "en")))
        self.assertIsNotNone(cache.get(("c", "en")))
        self.assertIsNotNone(cache.get(("b", "en")))


if __name__ == "__main__":
    unittest.main()
