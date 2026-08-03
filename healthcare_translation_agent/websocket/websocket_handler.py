"""FastAPI WebSocket endpoint for live audio streaming."""

from __future__ import annotations

from typing import Dict

from fastapi import WebSocket, WebSocketDisconnect

from config import Settings
from services.ai_agent import AIAgent
from utils.logger import get_logger
from websocket.audio_queue import AudioQueue
from websocket.stream_worker import AudioStreamWorker

logger = get_logger(__name__)


class ConnectionManager:
    """Manage multiple active websocket clients."""

    def __init__(self) -> None:
        self._clients: Dict[str, AudioStreamWorker] = {}

    async def connect(self, websocket: WebSocket, worker: AudioStreamWorker) -> None:
        self._clients[websocket.client.host if websocket.client else "unknown"] = worker
        await worker.start()

    async def disconnect(self, websocket: WebSocket, worker: AudioStreamWorker) -> None:
        await worker.stop()
        client_id = websocket.client.host if websocket.client else "unknown"
        self._clients.pop(client_id, None)


class AudioWebSocketHandler:
    """Handles incoming websocket audio and delegates to a background worker."""

    def __init__(self, agent: AIAgent, settings: Settings) -> None:
        self._agent = agent
        self._settings = settings
        self._manager = ConnectionManager()

    def _language_from_query(self, websocket: WebSocket, fallback: str) -> str:
        """Extract target_language from query string or return fallback."""
        query = websocket.query_params
        return query.get("target_language", query.get("lang", fallback))

    async def handle(self, websocket: WebSocket, target_language: str) -> None:
        await websocket.accept()
        target_language = self._language_from_query(websocket, target_language)
        logger.info("websocket_client_connected", extra={"target_language": target_language})
        queue = AudioQueue(maxsize=self._settings.websocket_queue_max_size)
        worker = AudioStreamWorker(
            websocket=websocket,
            agent=self._agent,
            queue=queue,
            target_language=target_language,
            buffer_max_bytes=self._settings.websocket_buffer_max_bytes,
            buffer_max_chunks=self._settings.websocket_buffer_max_chunks,
            utterance_silence_seconds=self._settings.websocket_utterance_silence_seconds,
        )
        await self._manager.connect(websocket, worker)
        try:
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    logger.info("websocket_client_disconnected")
                    await queue.clear()
                    break
                if "bytes" in message:
                    chunk = message["bytes"]
                    if not chunk:
                        continue
                    await queue.put(chunk)
                    logger.info("websocket_audio_received", extra={"chunk_size": len(chunk)})
                elif message.get("text") == "close":
                    logger.info("websocket_client_close_requested")
                    break
        except WebSocketDisconnect:
            logger.info("websocket_client_disconnected")
        except RuntimeError as exc:
            if "once a disconnect message has been received" in str(exc):
                logger.info("websocket_client_disconnected")
            else:
                logger.exception("websocket_handler_error", extra={"reason": str(exc)})
        except Exception as exc:
            logger.exception("websocket_handler_error", extra={"reason": str(exc)})
        finally:
            await self._manager.disconnect(websocket, worker)
            await queue.clear()
            logger.info("websocket_connection_closed")
