import unittest

from models.schemas import AudioRequest, TextAnalysis, TranslationOutput
from services.ai_agent import AIAgent
from services.pipeline import TranslationPipeline
from services.translation_service import LLMTranslationService
from services.tts_service import TextToSpeechService
from services.whisper_service import SpeechToTextService


class FakeProvider:
    async def analyze_text(self, text: str) -> TextAnalysis:
        return TextAnalysis(source_language="Urdu", tone="neutral", emotion="calm", corrected_text=text)

    async def translate_text(self, text: str, target_language: str) -> TranslationOutput:
        return TranslationOutput(translated_text=f"{target_language}:{text}")

    async def synthesize_speech(self, text: str, response_format: str = "wav") -> bytes:
        return f"audio:{text}".encode()

    async def transcribe_audio(self, file_bytes: bytes, filename: str, content_type: str | None = None) -> str:
        return "spoken text"


class AIAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_audio_and_stream_share_the_same_voice_flow(self) -> None:
        provider = FakeProvider()
        agent = AIAgent(
            TranslationPipeline(provider, LLMTranslationService(provider)),
            SpeechToTextService(provider),
            TextToSpeechService(provider),
        )
        request = AudioRequest(audio_bytes=b"audio", filename="clip.wav", content_type="audio/wav", target_language="English")
        audio_result = await agent.process_audio(request)
        stream_result = await agent.process_stream(request)
        self.assertEqual(audio_result.transcript, "spoken text")
        self.assertEqual(audio_result.audio_bytes, stream_result.audio_bytes)

    async def test_process_audio_transcript_only(self) -> None:
        provider = FakeProvider()
        agent = AIAgent(
            TranslationPipeline(provider, LLMTranslationService(provider)),
            SpeechToTextService(provider),
            TextToSpeechService(provider),
        )
        request = AudioRequest(audio_bytes=b"audio", filename="clip.wav", content_type="audio/wav", target_language="English")
        result = await agent.process_audio(request, translate_and_synthesize=False)
        self.assertEqual(result.transcript, "spoken text")
        self.assertIsNone(result.translation)
        self.assertIsNone(result.audio_bytes)

    async def test_text_processing_works(self) -> None:
        provider = FakeProvider()
        agent = AIAgent(
            TranslationPipeline(provider, LLMTranslationService(provider)),
            SpeechToTextService(provider),
            TextToSpeechService(provider),
        )
        from models.schemas import TextRequest
        result = await agent.process_text(TextRequest(text="hello", target_language="French"))
        self.assertEqual(result.source_language, "Urdu")
        self.assertEqual(result.translated_text, "French:hello")
