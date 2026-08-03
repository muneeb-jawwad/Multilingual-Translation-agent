# Multilingual Translation Agent

Real-time multilingual communication platform for healthcare settings. Supports **text translation**, **voice upload**, **live WebSocket audio streaming**, and **telephony** (Telnyx).

## Features

- **Text translation** — detect source language, tone, emotion; correct grammar; translate
- **Voice upload** — transcribe audio (Groq/Whisper), translate, synthesize speech (Mistral TTS)
- **WebSocket streaming** — bidirectional live audio via `/ws/audio`
- **Telephony** — Telnyx call control + media stream WebSocket integration
- **Bidirectional language detection** — auto-learns both speakers' languages from conversation

## Architecture

```text
api/translate.py ─┐
                  ├─> AIAgent ─> TranslationPipeline
websocket/* ──────┘       │           │
                           │           └─> LLMTranslationService ─> Mistral
                           ├─> SpeechToTextService ─> Groq
                           └─> TextToSpeechService ─> Mistral

telephony/telnyx_adapter.py ─> AIAgent.process_stream()

core/error_handler.py <─ api/, websocket/, telephony/
```

## Project layout

```text
healthcare_translation_agent/
├── app.py                          # FastAPI entry point, lifespan, DI
├── config.py                       # Pydantic Settings (env-backed)
├── config/language_map.json        # Phone prefix → language mapping
├── api/
│   ├── translate.py                # REST: /translate, /translate/speech
│   └── telephony.py                # Telnyx webhooks + media WS routes
├── core/
│   ├── exceptions.py               # Provider-neutral exceptions
│   └── error_handler.py            # Transport-neutral error mapping
├── models/schemas.py               # Pydantic contracts (request/response)
├── services/
│   ├── ai_agent.py                 # Transport-independent orchestrator
│   ├── pipeline.py                 # Analysis → translation pipeline + cache
│   ├── protocols.py                # Provider protocol interfaces
│   ├── llm_service.py              # Re-exports for Mistral
│   ├── translation_service.py      # Translation domain service
│   ├── whisper_service.py          # STT facade + compatibility exports
│   └── tts_service.py              # TTS domain service
├── providers/
│   ├── mistral/mistral_provider.py # Mistral AI (LLM, TTS) implementation
│   └── groq/groq_speech_provider.py# Groq Whisper STT implementation
├── websocket/
│   ├── websocket_handler.py        # WS accept → receive → queue loop
│   ├── stream_worker.py            # Background worker: buffer → AI → send
│   └── audio_queue.py              # Async bounded queue + AudioStreamBuffer
├── telephony/
│   ├── telnyx_adapter.py           # Telnyx Call Control + Media Stream
│   ├── bidirectional_session.py    # Auto-learns two-party language pair
│   ├── audio_utils.py              # PCMU ↔ PCM16 conversion + WAV headers
│   ├── contracts.py                # Transport-neutral media contracts
│   ├── ports.py                    # Protocol interfaces for future adapters
│   ├── twilio_adapter.py           # Placeholder
│   ├── sip_adapter.py              # Placeholder
│   └── webrtc_adapter.py           # Placeholder
├── utils/logger.py                 # Central logging config
└── tests/                          # Unit tests (pytest)
```

## Quick start

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Set API keys in `.env` (see `.env` for required keys), then:

```powershell
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://127.0.0.1:8000/docs`.

## API endpoints

### `POST /translate`

```json
{"text": "Doctor mera pait dard kar raha hai.", "target_language": "English"}
```

Returns: detected language, tone, emotion, corrected text, translated text.

### `POST /translate/speech`

Multipart form with `audio` file + `target_language`. Returns MP3 audio.

Send `Accept: application/json` header to receive transcript JSON instead.

### `GET /ws/audio` (WebSocket)

Send binary audio chunks → receive translated MP3 frames back.

Optional query params: `?target_language=Urdu` or `?lang=French`.

### Telephony

| Endpoint | Method | Purpose |
|---|---|---|
| `/telephony/telnyx/inbound` | POST | Telnyx Call Control webhooks |
| `/telephony/telnyx/media-stream/{id}` | WS | Telnyx Media Stream audio |

## Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `MISTRAL_API_KEY` | Yes | — | Mistral AI credential (LLM + TTS) |
| `GROQ_API_KEY` | Yes | — | Groq credential (STT) |
| `MISTRAL_MODEL` | No | `mistral-small-latest` | Chat model |
| `MISTRAL_TTS_MODEL` | No | `voxtral-mini-tts-2603` | TTS model |
| `MISTRAL_TTS_VOICE_ID` | No | bundled preset | Custom voice ID |
| `GROQ_SPEECH_MODEL` | No | `whisper-large-v3` | STT model |
| `WEBSOCKET_BUFFER_MAX_BYTES` | No | 65536 | Audio buffer byte threshold |
| `WEBSOCKET_BUFFER_MAX_CHUNKS` | No | 8 | Audio buffer chunk threshold |
| `WEBSOCKET_SILENCE_SECONDS` | No | 0.35 | Silence timeout (WebSocket) |
| `TELNYX_API_KEY` | No | — | Telnyx credential |
| `TELNYX_DEFAULT_LANGUAGE` | No | `English` | Default language for unknown numbers |
| `TELNYX_BUFFER_MAX_BYTES` | No | 65536 | Telnyx buffer byte threshold |
| `TELNYX_SILENCE_SECONDS` | No | 1.0 | Silence timeout (Telnyx) |
| `TELNYX_PUBLIC_URL` | No | — | Public base URL for media stream WS |
| `LOG_LEVEL` | No | `INFO` | Python log level |

## Buffering strategy

| Transport | Buffer class | Triggers |
|---|---|---|
| WebSocket | `AudioStreamBuffer` | byte threshold / chunk count / silence timeout |
| Telnyx | `bytearray` in handler | byte threshold / silence timeout / stop event |

## Testing

```powershell
python -m pytest tests/ -v
```

## Production notes

- Place behind TLS + authenticated API gateway with rate limits
- Store API keys in a secret manager, not `.env`, on production servers
- Add request IDs, tracing, and audit logging before handling real patient data
- Healthcare data may be regulated — obtain legal approval before processing PHI
