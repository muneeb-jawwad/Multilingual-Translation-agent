# Telephony Architecture

## Implemented

| Provider | Status | Files |
|----------|--------|-------|
| **Telnyx** | Fully implemented | `telephony/telnyx_adapter.py`, `telephony/audio_utils.py` |
| Telnyx Media Stream | Fully operational | PCMU audio, bi-directional | |
| Inbound Calling | Fully operational | Webhook + auto-answer + media stream |
| Outbound Calling | Fully operational | REST API + Telnyx Call Control API |
| Network Calls | Active — makes real Telnyx API calls via httpx |

## Not Yet Implemented

| Provider | Scaffold Location |
|----------|-------------------|
| Twilio | `telephony/twilio_adapter.py` |
| SIP | `telephony/sip_adapter.py` |
| WebRTC | `telephony/webrtc_adapter.py` |

## Media Flow

```text
Phone
  -> Telnyx Media Stream WebSocket
  -> TelnyxMediaStreamHandler (PCMU buffer + silence detection)
  -> StreamRequest
  -> AIAgent.process_stream()
  -> Groq STT -> Mistral Translation -> Mistral TTS (WAV)
  -> wav_to_pcmu() conversion
  -> Telnyx Media Stream WebSocket (PCMU)
  -> Phone
```

## Adapter pattern

Each provider adapter:
1. Receives vendor-specific media (WebSocket, RTP, etc.)
2. Decodes to the transport-neutral `StreamRequest`
3. Calls `AIAgent.process_stream()`
4. Encodes the result back to vendor format
5. Sends it to the phone

## Key files

- `telephony/telnyx_adapter.py` — Telnyx Call Control webhooks + Media Stream handler + outbound calling
- `telephony/audio_utils.py` — PCMU ↔ PCM16 conversion, WAV parser, PCMU codec
- `telephony/bidirectional_session.py` — Auto-learns two-party language direction
- `telephony/contracts.py` — Transport-neutral media contracts for future adapters
- `telephony/ports.py` — Protocol interfaces for future adapters
- `api/telephony.py` — FastAPI routes: inbound webhook, outbound REST, media stream WS

## Adding a new provider

Implement the provider adapter, register its routes in `api/`, and inject it via
lifespan. No changes needed to `AIAgent`, `TranslationPipeline`, STT, TTS, or
any business service.
