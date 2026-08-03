import asyncio
import time
import unittest

from config import Settings
from models.schemas import AudioProcessingResult, TranslateResponse
from websocket.audio_queue import AudioQueue, AudioStreamBuffer
from websocket.stream_worker import AudioStreamWorker
from websocket.websocket_handler import AudioWebSocketHandler


class FakeAgent:
    def __init__(self) -> None:
        self.requests = []

    async def process_stream(self, request):
        self.requests.append(request)
        return AudioProcessingResult(
            transcript="heard",
            translation=TranslateResponse(
                source_language="English",
                tone="neutral",
                emotion="calm",
                corrected_text="heard",
                translated_text="translated",
            ),
            audio_bytes=b"translated-audio",
        )


class FakeWebSocket:
    class Client:
        host = "test-client"

    client = Client()

    def __init__(self, messages=None, query_params=None) -> None:
        self._messages = list(messages or [])
        self.accepted = False
        self.sent: list[bytes] = []
        self.query_params = query_params or {}

    async def accept(self) -> None:
        self.accepted = True

    async def receive(self):
        if self._messages:
            return self._messages.pop(0)
        return {"type": "websocket.disconnect"}

    async def send_bytes(self, audio: bytes) -> None:
        self.sent.append(audio)


class AudioStreamBufferTests(unittest.TestCase):
    def test_buffer_accumulates_multiple_chunks_and_ignores_empty_chunks(self) -> None:
        buffer = AudioStreamBuffer(max_bytes=10, max_chunks=3)
        self.assertFalse(buffer.add(b""))
        self.assertFalse(buffer.add(b"ab"))
        self.assertFalse(buffer.add(b"cd"))
        self.assertTrue(buffer.add(b"ef"))
        self.assertEqual(buffer.flush(), b"abcdef")
        self.assertFalse(buffer.has_audio)

    def test_buffer_flush_returns_empty_when_empty(self) -> None:
        buffer = AudioStreamBuffer(max_bytes=100, max_chunks=5)
        self.assertEqual(buffer.flush(), b"")
        self.assertFalse(buffer.has_audio)

    def test_buffer_byte_threshold_triggered(self) -> None:
        buffer = AudioStreamBuffer(max_bytes=5, max_chunks=100)
        self.assertFalse(buffer.add(b"ab"))
        self.assertFalse(buffer.add(b"cd"))
        self.assertTrue(buffer.add(b"e"))

    def test_buffer_chunk_count_triggered(self) -> None:
        buffer = AudioStreamBuffer(max_bytes=1000, max_chunks=2)
        self.assertFalse(buffer.add(b"hello"))
        self.assertTrue(buffer.add(b"world"))

    def test_buffer_properties(self) -> None:
        buffer = AudioStreamBuffer(max_bytes=100, max_chunks=5)
        self.assertEqual(buffer.byte_count, 0)
        self.assertEqual(buffer.chunk_count, 0)
        buffer.add(b"abc")
        self.assertEqual(buffer.byte_count, 3)
        self.assertEqual(buffer.chunk_count, 1)


class AudioQueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_put_and_get(self) -> None:
        queue = AudioQueue(maxsize=5)
        await queue.put(b"test")
        result = await queue.get()
        self.assertEqual(result, b"test")

    async def test_clear_empties_queue(self) -> None:
        queue = AudioQueue(maxsize=5)
        await queue.put(b"one")
        await queue.put(b"two")
        await queue.clear()
        self.assertEqual(await queue.size(), 0)

    async def test_size(self) -> None:
        queue = AudioQueue(maxsize=5)
        self.assertEqual(await queue.size(), 0)
        await queue.put(b"a")
        await queue.put(b"b")
        self.assertEqual(await queue.size(), 2)


class AudioStreamWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_continuous_streaming_flushes_pauses_and_keeps_worker_alive(self) -> None:
        queue = AudioQueue()
        socket = FakeWebSocket()
        agent = FakeAgent()
        worker = AudioStreamWorker(
            socket, agent, queue, "English", buffer_max_bytes=100, buffer_max_chunks=2,
            utterance_silence_seconds=0.02,
        )
        await worker.start()
        await queue.put(b"one")
        await queue.put(b"two")
        await self._wait_for(lambda: len(socket.sent) == 1)
        await asyncio.sleep(0.03)
        await queue.put(b"three")
        await self._wait_for(lambda: len(socket.sent) == 2)
        self.assertEqual([request.audio_bytes for request in agent.requests], [b"onetwo", b"three"])
        await worker.stop()

    async def test_stop_cancels_an_indefinitely_waiting_worker(self) -> None:
        worker = AudioStreamWorker(
            FakeWebSocket(), FakeAgent(), AudioQueue(), "English", buffer_max_bytes=100,
            buffer_max_chunks=2, utterance_silence_seconds=1,
        )
        await worker.start()
        started_at = time.perf_counter()
        await worker.stop()
        self.assertLess(time.perf_counter() - started_at, 0.1)

    async def _wait_for(self, condition) -> None:
        for _ in range(100):
            if condition():
                return
            await asyncio.sleep(0.005)
        self.fail("timed out waiting for streamed audio")


class AudioWebSocketHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_message_is_graceful(self) -> None:
        socket = FakeWebSocket(messages=[{"type": "websocket.disconnect"}])
        handler = AudioWebSocketHandler(FakeAgent(), Settings())
        await handler.handle(socket, "English")
        self.assertTrue(socket.accepted)

    async def test_language_from_query_param(self) -> None:
        socket = FakeWebSocket(
            messages=[{"type": "websocket.disconnect"}],
            query_params={"target_language": "Urdu"},
        )
        handler = AudioWebSocketHandler(FakeAgent(), Settings())
        result = handler._language_from_query(socket, "English")
        self.assertEqual(result, "Urdu")

    async def test_language_from_query_param_short(self) -> None:
        socket = FakeWebSocket(
            messages=[{"type": "websocket.disconnect"}],
            query_params={"lang": "French"},
        )
        handler = AudioWebSocketHandler(FakeAgent(), Settings())
        result = handler._language_from_query(socket, "English")
        self.assertEqual(result, "French")

    async def test_language_fallback(self) -> None:
        socket = FakeWebSocket(messages=[{"type": "websocket.disconnect"}])
        handler = AudioWebSocketHandler(FakeAgent(), Settings())
        result = handler._language_from_query(socket, "Spanish")
        self.assertEqual(result, "Spanish")

    async def test_close_text_message_is_graceful(self) -> None:
        socket = FakeWebSocket(messages=[{"type": "websocket.send", "text": "close"}])
        handler = AudioWebSocketHandler(FakeAgent(), Settings())
        await handler.handle(socket, "English")
        self.assertTrue(socket.accepted)
