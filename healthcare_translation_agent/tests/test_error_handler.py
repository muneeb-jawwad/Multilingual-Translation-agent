import unittest

from core.error_handler import map_service_error
from core.exceptions import (
    LLMConfigurationError, LLMQuotaError, LLMServiceError,
    SpeechToTextConfigurationError, SpeechToTextQuotaError, SpeechToTextServiceError,
)


class ErrorHandlerTests(unittest.TestCase):
    def test_llm_configuration_error_default(self) -> None:
        mapping = map_service_error(LLMConfigurationError("no key"), operation="Translation")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 503)
        self.assertIn("Translation", mapping.detail)

    def test_llm_configuration_error_speech_operation(self) -> None:
        mapping = map_service_error(LLMConfigurationError("no key"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertIn("Text-to-speech", mapping.detail)

    def test_speech_to_text_configuration_error(self) -> None:
        mapping = map_service_error(SpeechToTextConfigurationError("no key"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertIn("Speech-to-text", mapping.detail)

    def test_llm_quota_error(self) -> None:
        mapping = map_service_error(LLMQuotaError("quota exceeded"), operation="Translation")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 429)
        self.assertEqual(mapping.category, "quota_exceeded")

    def test_speech_to_text_quota_error(self) -> None:
        mapping = map_service_error(SpeechToTextQuotaError("quota exceeded"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 429)
        self.assertIn("Speech-to-text", mapping.detail)

    def test_stt_service_error_empty_input(self) -> None:
        mapping = map_service_error(SpeechToTextServiceError("empty audio"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 400)
        self.assertEqual(mapping.category, "invalid_input")

    def test_stt_service_error_timeout(self) -> None:
        mapping = map_service_error(SpeechToTextServiceError("timed out"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 504)
        self.assertEqual(mapping.category, "timeout")

    def test_stt_service_error_generic(self) -> None:
        mapping = map_service_error(SpeechToTextServiceError("something went wrong"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 502)
        self.assertEqual(mapping.category, "provider_failed")

    def test_llm_service_error(self) -> None:
        mapping = map_service_error(LLMServiceError("api failed"), operation="Translation")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 502)

    def test_llm_service_error_speech_operation(self) -> None:
        mapping = map_service_error(LLMServiceError("api failed"), operation="Speech")
        self.assertIsNotNone(mapping)
        self.assertIn("Text-to-speech", mapping.detail)

    def test_value_error(self) -> None:
        mapping = map_service_error(ValueError("bad value"), operation="Translation")
        self.assertIsNotNone(mapping)
        self.assertEqual(mapping.status_code, 400)
        self.assertEqual(mapping.category, "invalid_input")

    def test_unknown_error_returns_none(self) -> None:
        mapping = map_service_error(RuntimeError("unknown"), operation="Translation")
        self.assertIsNone(mapping)


if __name__ == "__main__":
    unittest.main()
