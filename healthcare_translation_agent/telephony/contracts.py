"""Transport-neutral media contracts for future telephony adapters.

These are interfaces and immutable data contracts only. They perform no media,
network, provider, or call-control work.
"""

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class StreamContext:
    """Transport-supplied metadata associated with one bidirectional media stream."""

    session_id: str
    target_language: str
    source_language: str | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class IncomingAudioFrame:
    """A decoded inbound audio frame independent of its transport or vendor."""

    audio_bytes: bytes
    filename: str
    content_type: str | None
    sequence_number: int | None = None
    is_final: bool = False


@dataclass(frozen=True)
class OutgoingAudioFrame:
    """An outbound audio frame ready for a transport adapter to encode/send."""

    audio_bytes: bytes
    content_type: str
    sequence_number: int | None = None
