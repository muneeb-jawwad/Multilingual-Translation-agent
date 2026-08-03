"""WebRTC media transport adapter scaffold.

WebRTC integration is not currently implemented. To add it:
- Implement a WebRTC peer connection handler following TelnyxMediaStreamHandler in telnyx_adapter.py
- Convert Opus audio frames to StreamRequest and call AIAgent.process_stream()
- See telephony/telnyx_adapter.py for a complete reference implementation
"""
