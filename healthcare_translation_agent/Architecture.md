# AI Communication Platform Architecture

## Folder structure

```text
healthcare_translation_agent/
├── app.py                 # FastAPI entry, lifespan DI, global exception handlers
├── config.py              # Pydantic Settings (env + JSON file)
├── config/language_map.json  # Phone prefix → language lookup
├── api/
│   ├── translate.py       # REST: /translate (text), /translate/speech (voice upload)
│   └── telephony.py       # Telnyx webhook + media stream WS routes
├── core/
│   ├── exceptions.py      # Provider-neutral exception hierarchy
│   └── error_handler.py   # Transport-neutral error → status code mapping
├── models/schemas.py      # All Pydantic contracts (request/response)
├── services/
│   ├── ai_agent.py        # Transport-independent orchestrator
│   ├── pipeline.py        # Analysis + translation pipeline (with LRU cache)
│   ├── protocols.py       # Provider protocol interfaces (Protocol classes)
│   ├── translation_service.py  # Translation domain service
│   ├── whisper_service.py      # STT facade + Groq/compat exports
│   ├── tts_service.py     # TTS domain service
│   └── llm_service.py     # Compatibility re-exports
├── providers/
│   ├── mistral/mistral_provider.py  # Mistral: LLM analysis, translation, TTS
│   └── groq/groq_speech_provider.py # Groq: Whisper-compatible STT
├── websocket/
│   ├── websocket_handler.py  # WS accept → receive → AudioQueue loop
│   ├── stream_worker.py      # Background task: buffer → AI → send bytes
│   └── audio_queue.py        # Async AudioQueue + AudioStreamBuffer
├── telephony/
│   ├── telnyx_adapter.py        # Telnyx Call Control + Media Stream handler
│   ├── bidirectional_session.py # Auto-learns two-party language direction
│   ├── audio_utils.py           # PCMU ↔ PCM16 + WAV header utilities
│   ├── contracts.py             # Frozen dataclass contracts for future adapters
│   ├── ports.py                 # Protocol interfaces (future adapters)
│   ├── twilio_adapter.py        # Placeholder
│   ├── sip_adapter.py           # Placeholder
│   └── webrtc_adapter.py        # Placeholder
├── utils/logger.py       # Central logging configuration
└── tests/                 # Unit tests (pytest, 58+ tests)
```

## Dependency graph

```text
api/translate.py ─┐
                  ├─> AIAgent ─> TranslationPipeline
websocket/* ──────┘       │           │
                           │           ├─> LLMTranslationService ─> Mistral
                           │           └─> _TranslationCache (LRU)
                           ├─> SpeechToTextService ─> Groq
                           └─> TextToSpeechService ─> Mistral

telephony/telnyx_adapter.py ─> AIAgent.process_stream()

core/error_handler.py <─ api/, websocket/stream_worker.py
```

## Execution flows

### REST text

```text
Client -> POST /translate -> AIAgent.process_text
     -> TranslationPipeline -> Mistral (analyze_and_translate or analyze + translate)
     -> TranslateResponse
```

### REST voice upload

```text
Client -> POST /translate/speech -> AIAgent.process_audio
     -> Groq STT -> TranslationPipeline -> Mistral TTS -> MP3 response
```

Optional `Accept: application/json` returns transcript JSON only.

### WebSocket stream

```text
Client -> /ws/audio -> AudioQueue -> AudioStreamWorker (buffer)
     -> capacity/silence flush -> StreamRequest -> AIAgent.process_stream
     -> Groq STT -> TranslationPipeline -> Mistral TTS -> binary audio frame
```

Configurable thresholds:
- `websocket_buffer_max_bytes` (default 64 KB)
- `websocket_buffer_max_chunks` (default 8 chunks)
- `websocket_utterance_silence_seconds` (default 350 ms)

### Telnyx telephony

```text
Telnyx -> POST /telephony/telnyx/inbound (call control webhooks)
     -> answer_call + start_media_stream
     -> WS /telephony/telnyx/media-stream/{id}
     -> TelnyxMediaStreamHandler (PCMU buffer)
     -> silence/byte flush -> pcmu_to_wav -> StreamRequest -> AIAgent.process_stream
     -> Groq STT -> TranslationPipeline -> Mistral TTS -> base64 media frame
```

Telnyx adapter includes:
- `TelnyxCallHandler` — webhook event processing, call state tracking, language resolution
- `TelnyxMediaStreamHandler` — bidirectional audio relay with silence-based flush
- `BidirectionalSession` — automatic language direction learning
- `pcmu_to_wav` — wraps PCMU in WAV (WAVE_FORMAT_MULAW) for STT services

## Key design decisions

| Decision | Rationale |
|---|---|
| Protocol classes in `protocols.py` | Provider implementations are swappable without changing services |
| `AudioStreamBuffer` + `AudioQueue` separation | Buffer tracks utterance boundaries; queue decouples receive from process |
| Transport-neutral `StreamRequest` | Same interface for WebSocket, Telnyx, and future Twilio/SIP/WebRTC |
| No message text in logs | Privacy requirement for healthcare data |
| LRU translation cache (`_TranslationCache`) | Avoids redundant API calls for identical text+language combinations |
| Thread-safe cache with `threading.Lock` | Safe across concurrent requests in async workers |
| `BidirectionalSession` case-insensitive | Handles LLM output variation ("English" vs "english") |
