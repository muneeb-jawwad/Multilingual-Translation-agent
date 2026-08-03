"""Translation HTTP endpoint."""

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response

from models.schemas import TranslateRequest, TranslateResponse
from core.error_handler import map_service_error
from models.schemas import AudioRequest
from services.ai_agent import AIAgent
from utils.logger import get_logger

router = APIRouter(prefix="/translate", tags=["translation"])
logger = get_logger(__name__)


def _accepts_json(accept_header: str | None) -> bool:
    """Check if the client accepts application/json per RFC 7231."""
    if not accept_header:
        return False
    for part in accept_header.split(","):
        media_range = part.split(";")[0].strip().lower()
        if media_range in ("application/json", "*/*", "application/*"):
            return True
    return False


def _raise_mapped_error(error: Exception, *, operation: str) -> None:
    """Convert the shared provider error mapping into the legacy HTTP response."""
    mapping = map_service_error(error, operation=operation)
    if mapping is not None:
        raise HTTPException(status_code=mapping.status_code, detail=mapping.detail) from error
    raise error


@router.post("", response_model=TranslateResponse, status_code=status.HTTP_200_OK)
async def translate(payload: TranslateRequest, request: Request) -> TranslateResponse:
    """Analyse, correct, and translate text into the requested target language."""
    agent: AIAgent = request.app.state.ai_agent
    try:
        result = await agent.process_text(payload)
        logger.info(
            "translation_completed",
            extra={"source_language": result.source_language, "target_language": payload.target_language},
        )
        return result
    except Exception as exc:
        _raise_mapped_error(exc, operation="Translation")


@router.post("/speech", response_class=Response, responses={200: {"content": {"audio/wav": {}, "application/json": {}}}})
async def translate_and_synthesize(
    request: Request,
    audio: UploadFile = File(...),
    target_language: str = Form(...),
) -> Response:
    """Transcribe uploaded audio, run the existing translation pipeline, and return either transcript JSON or translated WAV audio."""
    agent: AIAgent = request.app.state.ai_agent

    if not audio or not audio.filename:
        raise HTTPException(status_code=400, detail="Audio file is required.")

    try:
        logger.info(
            "speech_upload_received",
            extra={"file_name": audio.filename, "content_type_value": audio.content_type},
        )
        audio_request = AudioRequest(
            audio_bytes=await audio.read(),
            filename=audio.filename,
            content_type=audio.content_type,
            target_language=target_language,
        )
        accept_header = request.headers.get("accept")
        if _accepts_json(accept_header):
            result = await agent.process_audio(audio_request, translate_and_synthesize=False)
            return JSONResponse(
                status_code=200,
                content={
                    "transcript": result.transcript,
                    "target_language": target_language,
                },
            )

        result = await agent.process_audio(audio_request)
        audio_bytes = result.audio_bytes
        if audio_bytes is None:
            raise RuntimeError("Voice processing completed without synthesized audio")

        try:
            sample_hex = audio_bytes[:8].hex()
        except Exception:
            sample_hex = "<unavailable>"
        logger.info(
            "tts_audio_generated",
            extra={"bytes": len(audio_bytes), "sample_hex": sample_hex},
        )
        if not audio_bytes or len(audio_bytes) < 100:
            logger.warning(
                "tts_audio_unusual",
                extra={"bytes": len(audio_bytes), "path": request.url.path},
            )
        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={"Content-Disposition": "inline; filename=translated-speech.wav"},
        )
    except Exception as exc:
        _raise_mapped_error(exc, operation="Speech")
