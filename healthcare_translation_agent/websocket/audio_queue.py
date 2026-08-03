"""Asynchronous queue for streaming audio chunks."""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Deque


class AudioQueue:
    """Bounded async queue that stores incoming audio chunks for background processing."""

    def __init__(self, maxsize: int = 50) -> None:
        self._queue: Deque[bytes] = deque()
        self._maxsize = maxsize
        self._condition = asyncio.Condition()

    async def put(self, chunk: bytes) -> None:
        async with self._condition:
            while len(self._queue) >= self._maxsize:
                await self._condition.wait()
            self._queue.append(chunk)
            self._condition.notify()

    async def get(self) -> bytes:
        async with self._condition:
            while not self._queue:
                await self._condition.wait()
            chunk = self._queue.popleft()
            self._condition.notify()
            return chunk

    async def size(self) -> int:
        async with self._condition:
            return len(self._queue)

    async def clear(self) -> None:
        async with self._condition:
            self._queue.clear()
            self._condition.notify()


class AudioStreamBuffer:
    """Accumulate transport audio chunks into an utterance-sized byte sequence.

    The buffer does not inspect audio or perform speech recognition.  A caller
    chooses boundaries using chunk/byte thresholds or a period of input silence.
    """

    def __init__(self, max_bytes: int, max_chunks: int) -> None:
        self._max_bytes = max_bytes
        self._max_chunks = max_chunks
        self._audio = bytearray()
        self._chunk_count = 0

    @property
    def has_audio(self) -> bool:
        return bool(self._audio)

    @property
    def chunk_count(self) -> int:
        return self._chunk_count

    @property
    def byte_count(self) -> int:
        return len(self._audio)

    def add(self, chunk: bytes) -> bool:
        """Add a non-empty chunk and return whether a size boundary was reached."""
        if not chunk:
            return False
        self._audio.extend(chunk)
        self._chunk_count += 1
        return len(self._audio) >= self._max_bytes or self._chunk_count >= self._max_chunks

    def flush(self) -> bytes:
        """Return accumulated audio and reset the buffer atomically for its caller."""
        audio = bytes(self._audio)
        self._audio.clear()
        self._chunk_count = 0
        return audio
