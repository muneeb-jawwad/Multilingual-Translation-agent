"""Ports future telephony adapters implement; no telephony implementation lives here."""

from typing import Protocol

from telephony.contracts import IncomingAudioFrame, OutgoingAudioFrame, StreamContext


class MediaSession(Protocol):
    """A bidirectional stream of media frames associated with one conversation."""

    @property
    def context(self) -> StreamContext: ...

    async def receive_frame(self) -> IncomingAudioFrame | None: ...

    async def send_frame(self, frame: OutgoingAudioFrame) -> None: ...

    async def close(self) -> None: ...


class CallSession(MediaSession, Protocol):
    """A media session that additionally represents a telephone call lifecycle."""


class VoiceSession(MediaSession, Protocol):
    """A vendor-neutral voice conversation session."""


class MediaTransport(Protocol):
    """Creates media sessions after a transport-specific connection is accepted."""

    async def accept_session(self) -> MediaSession: ...


class TelephonyTransport(MediaTransport, Protocol):
    """Marker port for future call-provider adapters such as Twilio or Telnyx."""

