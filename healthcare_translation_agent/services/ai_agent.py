"""Transport-independent orchestration for the communication platform."""

from models.schemas import AudioProcessingResult, AudioRequest, StreamRequest, TextRequest, TranslateResponse
from services.pipeline import TranslationPipeline
from services.tts_service import TextToSpeechService
from services.whisper_service import SpeechToTextService


class AIAgent:
    """Selects an existing business-service flow without knowing the transport."""

    def __init__(
        self,
        pipeline: TranslationPipeline,
        speech_to_text_service: SpeechToTextService,
        text_to_speech_service: TextToSpeechService,
    ) -> None:
        self._pipeline = pipeline
        self._speech_to_text_service = speech_to_text_service
        self._text_to_speech_service = text_to_speech_service

    async def process_text(self, request: TextRequest) -> TranslateResponse:
        """Run the text-only business flow."""
        return await self._pipeline.process(request)

    async def process_audio(
        self, request: AudioRequest, *, translate_and_synthesize: bool = True,
        audio_format: str = "wav",
    ) -> AudioProcessingResult:
        """Run STT, translation, and TTS once for a complete audio input."""
        transcript = await self._speech_to_text_service.transcribe_audio(
            request.audio_bytes, request.filename, request.content_type
        )
        if not translate_and_synthesize:
            return AudioProcessingResult(transcript=transcript)
        translation = await self.process_text(
            TextRequest(text=transcript, target_language=request.target_language)
        )
        audio_bytes = await self._text_to_speech_service.synthesize(
            translation.translated_text, response_format=audio_format,
        )
        return AudioProcessingResult(
            transcript=transcript, translation=translation, audio_bytes=audio_bytes
        )

    async def process_stream(self, request: StreamRequest) -> AudioProcessingResult:
        """Process one transport-neutral live-media frame through the voice flow."""
        result = await self.process_audio(request)
        if result.translation is None or result.audio_bytes is None:
            raise RuntimeError("Stream processing requires translated audio output")
        return result
