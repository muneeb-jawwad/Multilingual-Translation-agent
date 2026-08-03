"""SIP media transport adapter scaffold.

SIP integration is not currently implemented. To add it:
- Implement a SIP media session handler following TelnyxMediaStreamHandler in telnyx_adapter.py
- Convert RTP audio frames to StreamRequest and call AIAgent.process_stream()
- See telephony/telnyx_adapter.py for a complete reference implementation
"""
