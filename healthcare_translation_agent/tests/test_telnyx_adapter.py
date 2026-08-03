import asyncio
import json
import time
import unittest
from unittest.mock import AsyncMock, patch

from config import Settings
from models.schemas import AudioProcessingResult, TranslateResponse
from services.ai_agent import AIAgent
from telephony.bidirectional_session import BidirectionalSession
from telephony.telnyx_adapter import (
    TelnyxCallHandler,
    TelnyxCallSession,
    TelnyxMediaStreamHandler,
    _telnyx_api_post,
    _validate_telnyx_webhook,
    answer_call,
    hangup_call,
    start_media_stream,
)


class TelnyxWebhookResponseTests(unittest.TestCase):
    def test_answer_call(self) -> None:
        self.assertEqual(answer_call(), [{"command": "answer"}])

    def test_hangup_call(self) -> None:
        self.assertEqual(hangup_call(), [{"command": "hangup"}])

    def test_start_media_stream(self) -> None:
        result = start_media_stream("ws://example.com/stream", "call-123")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["command"], "start_media_stream")
        self.assertEqual(result[0]["stream_url"], "ws://example.com/stream")
        self.assertEqual(result[0]["call_control_id"], "call-123")


class TelnyxSignatureValidationTests(unittest.TestCase):
    def test_signature_validation_fails_without_headers(self) -> None:
        self.assertFalse(_validate_telnyx_webhook({}, b"{}"))

    def test_signature_validation_fails_with_empty_signature(self) -> None:
        self.assertFalse(
            _validate_telnyx_webhook(
                {"x-telnyx-timestamp": "1234567890"}, b"{}"
            )
        )

    def test_signature_validation_fails_with_replay_timestamp(self) -> None:
        old_timestamp = int(time.time()) - 600
        self.assertFalse(
            _validate_telnyx_webhook(
                {
                    "x-telnyx-signature-ed25519": "abc",
                    "x-telnyx-timestamp": str(old_timestamp),
                },
                b"{}",
            )
        )


class TelnyxCallHandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            telnyx_api_key="test-key",
            telnyx_public_url="https://example.com/",
            telnyx_number_languages={"+92": "Urdu", "+1": "English"},
        )
        self.agent = AsyncMock(spec=AIAgent)
        self.handler = TelnyxCallHandler(self.agent, self.settings)

    def test_opposite_language_default(self) -> None:
        result = self.handler.get_opposite_language("nonexistent")
        self.assertEqual(result, "English")

    def test_resolve_language_urdu(self) -> None:
        result = self.handler._resolve_language("+923001234567")
        self.assertEqual(result, "Urdu")

    def test_resolve_language_english(self) -> None:
        result = self.handler._resolve_language("+14155551234")
        self.assertEqual(result, "English")

    def test_resolve_language_fallback(self) -> None:
        result = self.handler._resolve_language("+9991234567")
        self.assertEqual(result, "English")

    def test_incoming_call_initiated(self) -> None:
        result = asyncio.run(
            self.handler.handle_webhook(
                {
                    "event_type": "call.initiated",
                    "call_control_id": "cc-1",
                    "call_leg_id": "leg-1",
                    "call_session_id": "session-1",
                    "to": "+923001234567",
                },
                "https://example.com/",
            )
        )
        self.assertEqual(result, [{"command": "answer"}])
        self.assertIn("cc-1", self.handler._active_calls)

    def test_incoming_call_answered(self) -> None:
        self.handler._active_calls["cc-1"] = TelnyxCallSession(
            call_control_id="cc-1",
            call_leg_id="leg-1",
            call_session_id="session-1",
        )
        result = asyncio.run(
            self.handler.handle_webhook(
                {
                    "event_type": "call.answered",
                    "call_control_id": "cc-1",
                },
                "https://example.com/",
            )
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["command"], "start_media_stream")

    def test_incoming_call_hangup(self) -> None:
        self.handler._active_calls["cc-1"] = TelnyxCallSession(
            call_control_id="cc-1",
            call_leg_id="leg-1",
            call_session_id="session-1",
        )
        result = asyncio.run(
            self.handler.handle_webhook(
                {
                    "event_type": "call.hangup",
                    "call_control_id": "cc-1",
                },
                "https://example.com/",
            )
        )
        self.assertEqual(result, [{"command": "hangup"}])
        self.assertNotIn("cc-1", self.handler._active_calls)

    def test_speak_ended_returns_empty(self) -> None:
        result = asyncio.run(
            self.handler.handle_webhook(
                {"event_type": "call.speak_ended", "call_control_id": "cc-1"},
                "https://example.com/",
            )
        )
        self.assertEqual(result, [])

    def test_unknown_event_returns_empty(self) -> None:
        result = asyncio.run(
            self.handler.handle_webhook(
                {"event_type": "call.unknown", "call_control_id": "cc-1"},
                "https://example.com/",
            )
        )
        self.assertEqual(result, [])

    @patch("telephony.telnyx_adapter._telnyx_api_post")
    def test_outbound_call(self, mock_post: AsyncMock) -> None:
        mock_post.return_value = {
            "data": {
                "call_control_id": "outbound-cc-1",
                "call_leg_id": "outbound-leg-1",
                "call_session_id": "outbound-session-1",
            }
        }
        result = asyncio.run(
            self.handler.start_outbound_call("+923001234567", "+14155551234")
        )
        self.assertIn("data", result)
        self.assertIn("outbound-cc-1", self.handler._active_calls)
        self.assertTrue(self.handler._active_calls["outbound-cc-1"].is_outbound)


class TelnyxMediaStreamHandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        from telephony.audio_utils import pcm16_to_wav

        wav_audio = pcm16_to_wav(b"\x00\x00\xff\x7f" * 100, sample_rate=8000)
        self.settings = Settings(
            telnyx_buffer_max_bytes=1024,
            telnyx_buffer_max_chunks=10,
            telnyx_utterance_silence_seconds=0.5,
            telnyx_default_language="English",
        )
        self.agent = AsyncMock(spec=AIAgent)
        self.agent.process_stream.return_value = AudioProcessingResult(
            transcript="hello",
            translation=TranslateResponse(
                source_language="Urdu",
                tone="neutral",
                emotion="calm",
                corrected_text="hello",
                translated_text="world",
            ),
            audio_bytes=wav_audio,
        )
        self.session = BidirectionalSession(configured_opposite="English")
        self.handler = TelnyxMediaStreamHandler(
            agent=self.agent,
            settings=self.settings,
            call_control_id="test-call",
            session=self.session,
        )

    class FakeWebSocket:
        def __init__(self) -> None:
            self.sent: list[str] = []
            self.messages: list[str] = []

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.messages:
                return self.messages.pop(0)
            raise StopAsyncIteration

        async def send(self, msg: str) -> None:
            self.sent.append(msg)

    async def test_handle_media_message_buffers_audio(self) -> None:
        import base64
        ws = self.FakeWebSocket()
        pcmu_chunk = b"\x80\x81\x82\x83"
        payload_b64 = base64.b64encode(pcmu_chunk).decode("ascii")
        msg = json.dumps({"event": "media", "media": {"payload": payload_b64}})
        ws.messages.append(msg)

        await self.handler._handle_message(msg, ws)
        self.assertGreater(len(self.handler._buffer), 0)

    async def test_stop_event_terminates_loop(self) -> None:
        ws = self.FakeWebSocket()
        self.handler._stop_event.set()
        await self.handler.handle_websocket(ws)

    async def test_flush_buffer_skips_when_empty(self) -> None:
        ws = self.FakeWebSocket()
        await self.handler._flush_buffer(ws)
        self.assertEqual(len(ws.sent), 0)

    async def test_audio_processed_and_sent_back(self) -> None:
        ws = self.FakeWebSocket()
        self.handler._buffer.extend(b"\x80" * 2000)
        self.handler._last_chunk_time = time.time()

        await self.handler._flush_buffer(ws)
        self.agent.process_stream.assert_called_once()
        self.assertGreater(len(ws.sent), 0)

    async def test_concurrent_buffer_access_safe(self) -> None:
        self.handler._buffer.extend(b"\x80" * 100)

        async def writer():
            for _ in range(100):
                async with self.handler._buffer_lock:
                    self.handler._buffer.extend(b"\x80" * 10)

        async def reader():
            for _ in range(100):
                async with self.handler._buffer_lock:
                    _ = len(self.handler._buffer)

        await asyncio.gather(writer(), reader())
        self.assertEqual(len(self.handler._buffer), 100 + 1000)

    async def test_silence_check_does_not_flush_during_flush(self) -> None:
        ws = self.FakeWebSocket()
        self.handler._buffer.extend(b"\x80" * 2000)
        self.handler._last_chunk_time = 0

        async with self.handler._buffer_lock:
            self.handler._flushing = True
            self.handler._stop_event.set()

        await self.handler._silence_check_loop(ws)

    async def test_concurrent_handle_and_silence(self) -> None:
        import base64
        ws = self.FakeWebSocket()

        for _ in range(5):
            pcmu_chunk = b"\x80" * 100
            payload = base64.b64encode(pcmu_chunk).decode("ascii")
            msg = json.dumps({"event": "media", "media": {"payload": payload}})
            ws.messages.append(msg)

        await self.handler.handle_websocket(ws)


class TelnyxApiPostTests(unittest.IsolatedAsyncioTestCase):
    async def test_api_post_requires_api_key(self) -> None:
        settings = Settings(telnyx_api_key=None)
        with self.assertRaises(RuntimeError, msg="TELNYX_API_KEY is not configured"):
            await _telnyx_api_post(settings, "/calls", {})


if __name__ == "__main__":
    unittest.main()
