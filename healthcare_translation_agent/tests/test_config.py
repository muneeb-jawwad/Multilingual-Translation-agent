import unittest

from config import Settings


class SettingsTests(unittest.TestCase):
    def test_settings_defaults_are_sane(self) -> None:
        settings = Settings()
        self.assertEqual(settings.app_name, "Multilingual Translation Agent")
        self.assertEqual(settings.websocket_buffer_max_bytes, 65536)
        self.assertEqual(settings.websocket_buffer_max_chunks, 8)
        self.assertEqual(settings.telnyx_buffer_max_bytes, 65536)
        self.assertEqual(settings.telnyx_default_language, "English")
        self.assertAlmostEqual(settings.websocket_utterance_silence_seconds, 0.35)

    def test_telnyx_number_languages_loaded_from_json(self) -> None:
        settings = Settings()
        self.assertIn("+1", settings.telnyx_number_languages)
        self.assertEqual(settings.telnyx_number_languages["+91"], "Hindi")
        self.assertEqual(settings.telnyx_number_languages["+92"], "Urdu")

    def test_mistral_tts_voice_id_has_default(self) -> None:
        settings = Settings()
        self.assertEqual(settings.mistral_tts_voice_id, "c69964a6-ab8b-4f8a-9465-ec0925096ec8")

    def test_env_override_works(self) -> None:
        settings = Settings(environment="production", log_level="DEBUG")
        self.assertEqual(settings.environment, "production")
        self.assertEqual(settings.log_level, "DEBUG")


if __name__ == "__main__":
    unittest.main()
