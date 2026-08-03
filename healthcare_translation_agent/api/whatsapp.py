"""WhatsApp Cloud API webhook endpoints."""

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse, Response

from config import get_settings
from services.language_registry import get_language, is_greeted, mark_greeted, set_language
from services.whatsapp_service import WhatsAppService
from utils.audio_converter import wav_to_ogg
from utils.logger import get_logger

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])
logger = get_logger(__name__)

SUPPORTED_LANGUAGES = {
    "english", "hindi", "urdu", "spanish", "french", "german",
    "arabic", "chinese", "japanese", "korean", "portuguese", "russian",
    "turkish", "italian", "dutch", "polish", "vietnamese", "thai",
}

GREETING_TEXT = (
    "Thank you for contacting us! \ud83d\ude4f\n\n"
    "Please reply with your preferred language to continue.\n"
    "Example: Hindi, Urdu, Spanish, French, English..."
)

CONFIRMATION_TEMPLATES = {
    "hindi": "\u0906\u092a\u0915\u0940 \u092d\u093e\u0937\u093e \u0939\u093f\u0902\u0926\u0940 \u0938\u0947\u091f \u0939\u094b \u0917\u0908 \u0939\u0948\u0964 \u0905\u092c \u0906\u092a \u0905\u092a\u0928\u0940 \u092d\u093e\u0937\u093e \u092e\u0947\u0902 \u0938\u0902\u0926\u0947\u0936 \u092d\u0947\u091c\u0947\u0902\u0964",
    "urdu": "\u0622\u067e \u06a9\u06cc \u0632\u0628\u0627\u0646 \u0627\u0631\u062f\u0648 \u0633\u06cc\u0679 \u06c1\u0648 \u06af\u0626\u06cc \u06c1\u06d2\u06d4 \u0627\u0628 \u0622\u067e \u0627\u067e\u0646\u06cc \u0632\u0628\u0627\u0646 \u0645\u06cc\u06ba \u067e\u06cc\u063a\u0627\u0645 \u0628\u06be\u06cc\u062c\u06cc\u06ba\u06d4",
    "spanish": "Su idioma est\u00e1 configurado en espa\u00f1ol. Ahora env\u00ede mensajes en su idioma.",
    "french": "Votre langue est d\u00e9finie sur le fran\u00e7ais. Envoyez d\u00e9sormais des messages dans votre langue.",
    "english": "Your language is set to English. Now send messages in your language.",
    "arabic": "\u062a\u0645 \u062a\u0639\u064a\u064a\u0646 \u0644\u063a\u062a\u0643 \u0627\u0644\u0639\u0631\u0628\u064a\u0629. \u0627\u0644\u0622\u0646 \u0623\u0631\u0633\u0644 \u0627\u0644\u0631\u0633\u0627\u0626\u0644 \u0628\u0644\u063a\u062a\u0643.",
}

TRANSLATE_TEMPLATES = {
    "hindi": "\u0905\u0928\u0941\u0935\u093e\u0926: {translated}",
    "urdu": "\u062a\u0631\u062c\u0645\u06c1: {translated}",
    "spanish": "Traducci\u00f3n: {translated}",
    "french": "Traduction: {translated}",
    "arabic": "\u0627\u0644\u062a\u0631\u062c\u0645\u0629: {translated}",
    "english": "Translation: {translated}",
}


def _get_wa_service(request: Request) -> WhatsAppService | None:
    return getattr(request.app.state, "whatsapp_service", None)


def _get_ai_agent(request: Request):
    return getattr(request.app.state, "ai_agent", None)


def _get_tts(request: Request):
    return getattr(request.app.state, "text_to_speech_service", None)


@router.get("/webhook")
async def verify_webhook(request: Request) -> Response:
    service = _get_wa_service(request)
    if not service:
        return PlainTextResponse("Service unavailable", status_code=503)

    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    result = await service.verify_webhook(mode, token, challenge)
    if result is not None:
        return PlainTextResponse(str(result))
    return PlainTextResponse("Verification failed", status_code=403)


@router.post("/webhook")
async def handle_webhook(request: Request) -> Response:
    service = _get_wa_service(request)
    agent = _get_ai_agent(request)
    tts = _get_tts(request)
    if not service or not agent:
        logger.warning("whatsapp_service_not_ready")
        return Response(status_code=200)

    try:
        body = await request.json()
    except Exception as exc:
        logger.error("whatsapp_webhook_parse_error", extra={"error": str(exc)})
        return Response(status_code=200)

    entry = body.get("entry")
    if not entry:
        return Response(status_code=200)

    for ent in entry:
        changes = ent.get("changes") or []
        for change in changes:
            value = change.get("value") or {}
            messages = value.get("messages") or []
            for msg in messages:
                await _process_message(service, agent, tts, msg, value)

    return Response(status_code=200)


async def _process_message(
    service: WhatsAppService,
    agent,
    tts,
    msg: dict,
    value: dict,
) -> None:
    phone = msg.get("from")
    msg_type = msg.get("type")

    if not phone or not msg_type:
        return

    if msg_type not in ("text", "audio"):
        await service.send_text(phone, "Only text and voice messages are supported.")
        return

    if not is_greeted(phone):
        mark_greeted(phone)
        await service.send_text(phone, GREETING_TEXT)
        return

    user_lang = get_language(phone)
    if not user_lang:
        if msg_type == "audio":
            await service.send_text(phone, "Please set your language first by sending a text message with your language name.")
            return

        text_body = (msg.get("text") or {}).get("body", "").strip().lower()
        if text_body in SUPPORTED_LANGUAGES:
            detected_lang = text_body
            set_language(phone, detected_lang)
            confirmation = CONFIRMATION_TEMPLATES.get(detected_lang, f"Language set to {detected_lang.title()}.")
            await service.send_text(phone, confirmation)
        else:
            await service.send_text(
                phone,
                "Please reply with a valid language name.\nExample: Hindi, Urdu, Spanish, French, English...",
            )
        return

    target_language = "English"

    if msg_type == "text":
        text_body = (msg.get("text") or {}).get("body", "").strip()
        if not text_body:
            return

        from models.schemas import TextRequest

        try:
            result = await agent.process_text(TextRequest(text=text_body, target_language=target_language))
            translated = result.translated_text
        except Exception as exc:
            logger.error("whatsapp_translation_failed", extra={"error": str(exc)})
            await service.send_text(phone, "Translation failed. Please try again.")
            return

        template = TRANSLATE_TEMPLATES.get(user_lang.lower(), "Translation: {translated}")
        reply = template.format(translated=translated)
        await service.send_text(phone, reply)

    elif msg_type == "audio":
        media_id = (msg.get("audio") or {}).get("id")
        if not media_id:
            return

        ogg_bytes = await service.download_media(media_id)
        if not ogg_bytes:
            await service.send_text(phone, "Failed to download audio. Please try again.")
            return

        from models.schemas import AudioRequest

        try:
            result = await agent.process_audio(
                AudioRequest(
                    audio_bytes=ogg_bytes,
                    filename="voice.ogg",
                    content_type="audio/ogg",
                    target_language=target_language,
                ),
                audio_format="wav",
            )
            translated = result.translation.translated_text if result.translation else ""

            template = TRANSLATE_TEMPLATES.get(user_lang.lower(), "Translation: {translated}")
            text_reply = template.format(translated=translated)
            await service.send_text(phone, text_reply)

            if tts and translated:
                wav_bytes = await tts.synthesize(translated, response_format="wav")
                try:
                    ogg_result = await wav_to_ogg(wav_bytes)
                    media_id_out = await service.upload_media(ogg_result, "translation.ogg", "audio/ogg")
                    if media_id_out:
                        await service.send_audio(phone, media_id_out)
                except RuntimeError:
                    try:
                        mp3_bytes = await tts.synthesize(translated, response_format="mp3")
                        media_id_out = await service.upload_media(mp3_bytes, "translation.mp3", "audio/mpeg")
                        if media_id_out:
                            await service.send_audio(phone, media_id_out)
                    except Exception as exc2:
                        logger.error("whatsapp_tts_fallback_failed", extra={"error": str(exc2)})
        except Exception as exc:
            logger.error("whatsapp_voice_processing_failed", extra={"error": str(exc)})
            await service.send_text(phone, "Voice processing failed. Please try again.")
