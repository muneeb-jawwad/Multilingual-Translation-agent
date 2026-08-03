"""Application entry point for the multilingual translation service."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.translate import router as translation_router
from api.telephony import router as telephony_router
from api.whatsapp import router as whatsapp_router
from config import get_settings
from services.llm_service import MistralLLMService
from services.ai_agent import AIAgent
from services.pipeline import TranslationPipeline
from services.translation_service import LLMTranslationService
from services.tts_service import TextToSpeechService
from services.whatsapp_service import WhatsAppService
from services.whisper_service import GroqSpeechToTextService, SpeechToTextService
from telephony.telnyx_adapter import TelnyxCallHandler
from utils.logger import configure_logging, get_logger
from websocket.websocket_handler import AudioWebSocketHandler

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


def _validate_config(settings) -> None:
    """Validate critical configuration at startup, warn on missing optional config."""
    missing = []
    if not settings.mistral_api_key:
        missing.append("MISTRAL_API_KEY")
    if not settings.groq_api_key:
        missing.append("GROQ_API_KEY")
    if missing:
        logger.warning(
            "missing_required_api_keys",
            extra={"keys": missing, "detail": "STT and translation will fail without these keys"},
        )
    if settings.telnyx_api_key:
        if not settings.telnyx_public_url:
            logger.warning(
                "telnyx_public_url_missing",
                extra={"detail": "TELNYX_PUBLIC_URL is required for Telnyx media stream URLs"},
            )
    if settings.environment == "production":
        if not settings.telnyx_api_key:
            logger.warning("telnyx_not_configured_production")
        try:
            __import__("nacl")
        except ImportError:
            logger.warning("PyNaCl not installed, Telnyx webhook signature validation disabled")
    logger.info("configuration_validated", extra={"environment": settings.environment})


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Create long-lived service dependencies once at application startup."""
    _validate_config(settings)
    llm_service = MistralLLMService(settings)
    application.state.translation_pipeline = TranslationPipeline(
        analysis_service=llm_service,
        translation_service=LLMTranslationService(llm_service),
    )
    application.state.text_to_speech_service = TextToSpeechService(llm_service)
    speech_to_text_provider = GroqSpeechToTextService(settings)
    application.state.speech_to_text_service = SpeechToTextService(speech_to_text_provider)
    application.state.whisper_service = application.state.speech_to_text_service
    application.state.ai_agent = AIAgent(
        pipeline=application.state.translation_pipeline,
        speech_to_text_service=application.state.speech_to_text_service,
        text_to_speech_service=application.state.text_to_speech_service,
    )
    application.state.websocket_handler = AudioWebSocketHandler(application.state.ai_agent, settings)
    application.state.telnyx_call_handler = TelnyxCallHandler(application.state.ai_agent, settings)
    application.state.whatsapp_service = WhatsAppService(settings)
    application.state.settings = settings
    public_url = settings.telnyx_public_url
    if public_url and not public_url.endswith("/"):
        public_url += "/"
    application.state.public_url = public_url
    logger.info("application_started", extra={"environment": settings.environment})
    yield
    await llm_service.close()
    await application.state.speech_to_text_service.close()
    logger.info("application_stopped")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Multilingual translation agent supporting text, voice upload, live WebSocket streaming, telephony (Telnyx), and WhatsApp.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(translation_router)
app.include_router(telephony_router)
app.include_router(whatsapp_router)


@app.get("/", tags=["health"])
async def root() -> dict[str, str]:
    """Provide a useful response when the base URL is opened in a browser."""
    return {"message": "Multilingual Translation Agent is running.", "docs": "/docs"}


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Return a lightweight liveness response suitable for load balancers."""
    return {"status": "ok"}


@app.websocket("/ws/audio")
async def websocket_audio_stream(websocket: WebSocket) -> None:
    """Accept binary audio chunks and stream translated audio back over the websocket.

    Query parameters:
      - target_language / lang: target language for translation (default: English)
    """
    handler: AudioWebSocketHandler = websocket.app.state.websocket_handler
    await handler.handle(websocket, target_language="English")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a stable, non-internal response for invalid client payloads."""
    return JSONResponse(status_code=422, content={"success": False, "detail": exc.errors()})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, _: Exception) -> JSONResponse:
    """Avoid exposing implementation details while retaining a correlation ID in logs."""
    logger.exception("unhandled_error", extra={"path": request.url.path})
    return JSONResponse(
        status_code=500,
        content={"success": False, "detail": "An unexpected server error occurred."},
    )
