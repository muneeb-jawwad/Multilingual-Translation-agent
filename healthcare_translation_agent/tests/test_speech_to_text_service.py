import unittest

from config import Settings
from services.whisper_service import GroqSpeechToTextService


class GroqSpeechToTextServiceTests(unittest.IsolatedAsyncioTestCase):
    def test_init_uses_groq_configuration(self) -> None:
        settings = Settings(
            groq_api_key="gsk-test-key",
            groq_speech_model="whisper-large-v3",
            groq_timeout_seconds=45.0,
        )

        service = GroqSpeechToTextService(settings)

        self.assertEqual(str(service._clients[0].base_url), "https://api.groq.com/openai/v1/")
        self.assertEqual(service._clients[0].headers.get("Authorization"), "Bearer gsk-test-key")
        self.assertEqual(service._settings.groq_model, "whisper-large-v3")

    def test_no_clients_when_no_groq_key(self) -> None:
        settings = Settings(groq_api_key=None)
        service = GroqSpeechToTextService(settings)
        self.assertEqual(len(service._clients), 0)


class SpeechToTextServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_allowed_suffixes_and_content_types(self) -> None:
        self.assertIn(".mp3", GroqSpeechToTextService.ALLOWED_SUFFIXES)
        self.assertIn(".wav", GroqSpeechToTextService.ALLOWED_SUFFIXES)
        self.assertIn("audio/mpeg", GroqSpeechToTextService.ALLOWED_CONTENT_TYPES)
        self.assertIn("audio/wav", GroqSpeechToTextService.ALLOWED_CONTENT_TYPES)


if __name__ == "__main__":
    unittest.main()
