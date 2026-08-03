"""Auto-learning bidirectional language session for two-party calls.

The session observes the source language of each utterance and automatically
determines the opposite language for translation.  No upfront configuration
is required — it learns from the conversation.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BidirectionalSession:
    """Tracks the two languages in a conversation and picks the right target.

    Observer pattern — after each utterance the caller passes the detected
    source language and receives the correct target language to use.
    """

    configured_opposite: str = "English"
    speaker_a_lang: str | None = None
    speaker_b_lang: str | None = None
    utterance_count: int = 0

    def target_for(self, source_language: str) -> str:
        self.utterance_count += 1
        source_language_upper = source_language.strip().lower()

        # First utterance ever — store and use configured default
        if self.speaker_a_lang is None:
            self.speaker_a_lang = source_language
            return self.configured_opposite

        # Same language as speaker A → translate to speaker B (or configured default)
        if source_language_upper == self.speaker_a_lang.strip().lower():
            return self.speaker_b_lang if self.speaker_b_lang else self.configured_opposite

        # New language detected — this is speaker B
        if self.speaker_b_lang is None:
            self.speaker_b_lang = source_language

        # Translate back to speaker A's language
        return self.speaker_a_lang

    @property
    def language_pair(self) -> tuple[str, str] | None:
        if self.speaker_a_lang and self.speaker_b_lang:
            return (self.speaker_a_lang, self.speaker_b_lang)
        if self.speaker_a_lang:
            return (self.speaker_a_lang, self.configured_opposite)
        return None

    @property
    def is_bidirectional(self) -> bool:
        return self.speaker_a_lang is not None and self.speaker_b_lang is not None
