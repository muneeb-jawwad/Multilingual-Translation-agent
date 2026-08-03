"""Meta WhatsApp Cloud API client."""

import httpx
from config import Settings
from utils.logger import get_logger

logger = get_logger(__name__)

API_BASE = "https://graph.facebook.com/v22.0"


class WhatsAppService:
    def __init__(self, settings: Settings) -> None:
        self._token = settings.whatsapp_api_token
        self._phone_id = settings.whatsapp_phone_number_id
        self._verify_token = settings.whatsapp_verify_token
        self._default_language = settings.whatsapp_default_language

    @property
    def _is_configured(self) -> bool:
        return bool(self._token and self._phone_id)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}"}

    async def verify_webhook(self, mode: str | None, token: str | None, challenge: str | None) -> int | None:
        if mode == "subscribe" and token == self._verify_token and challenge:
            return int(challenge)
        return None

    async def send_text(self, to: str, text: str) -> bool:
        if not self._is_configured:
            logger.warning("whatsapp_not_configured", extra={"action": "send_text"})
            return False
        url = f"{API_BASE}/{self._phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(url, json=payload, headers=self._headers())
                r.raise_for_status()
                logger.info("whatsapp_text_sent", extra={"to": to})
                return True
        except httpx.HTTPError as exc:
            logger.error("whatsapp_send_failed", extra={"to": to, "error": str(exc)})
            return False

    async def upload_media(self, file_bytes: bytes, filename: str, mime_type: str) -> str | None:
        if not self._is_configured:
            logger.warning("whatsapp_not_configured", extra={"action": "upload_media"})
            return None
        url = f"{API_BASE}/{self._phone_id}/media"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(
                    url,
                    files={"file": (filename, file_bytes, mime_type)},
                    data={"messaging_product": "whatsapp"},
                    headers=self._headers(),
                )
                r.raise_for_status()
                media_id = r.json().get("id")
                logger.info("whatsapp_media_uploaded", extra={"media_id": media_id})
                return media_id
        except httpx.HTTPError as exc:
            logger.error("whatsapp_upload_failed", extra={"error": str(exc)})
            return None

    async def send_audio(self, to: str, media_id: str) -> bool:
        if not self._is_configured:
            logger.warning("whatsapp_not_configured", extra={"action": "send_audio"})
            return False
        url = f"{API_BASE}/{self._phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "audio",
            "audio": {"id": media_id},
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(url, json=payload, headers=self._headers())
                r.raise_for_status()
                logger.info("whatsapp_audio_sent", extra={"to": to})
                return True
        except httpx.HTTPError as exc:
            logger.error("whatsapp_audio_send_failed", extra={"to": to, "error": str(exc)})
            return False

    async def download_media(self, media_id: str) -> bytes | None:
        if not self._is_configured:
            logger.warning("whatsapp_not_configured", extra={"action": "download_media"})
            return None
        url = f"{API_BASE}/{media_id}"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(url, headers=self._headers())
                r.raise_for_status()
                data = r.json()
                download_url = data.get("url")
                if not download_url:
                    return None
                r2 = await client.get(download_url, headers=self._headers())
                r2.raise_for_status()
                logger.info("whatsapp_media_downloaded", extra={"media_id": media_id})
                return r2.content
        except httpx.HTTPError as exc:
            logger.error("whatsapp_download_failed", extra={"media_id": media_id, "error": str(exc)})
            return None
