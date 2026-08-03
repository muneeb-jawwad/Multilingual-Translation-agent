import unittest

from telephony.bidirectional_session import BidirectionalSession


class BidirectionalSessionTests(unittest.TestCase):
    def test_first_utterance_uses_configured_opposite(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        target = session.target_for("Urdu")
        self.assertEqual(target, "English")
        self.assertEqual(session.speaker_a_lang, "Urdu")

    def test_same_speaker_returns_opposite_language(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        session.target_for("Urdu")
        target = session.target_for("Urdu")
        self.assertEqual(target, "English")

    def test_second_speaker_detected_automatically(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        session.target_for("Urdu")
        target = session.target_for("English")
        self.assertEqual(target, "Urdu")
        self.assertEqual(session.speaker_b_lang, "English")

    def test_case_insensitive_language_comparison(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        session.target_for("Urdu")
        target = session.target_for("urdu")
        self.assertEqual(target, "English")

    def test_case_insensitive_with_trailing_spaces(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        session.target_for("Urdu")
        target = session.target_for("  URDU  ")
        self.assertEqual(target, "English")

    def test_bidirectional_returns_back_and_forth(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        session.target_for("Urdu")
        session.target_for("English")
        self.assertTrue(session.is_bidirectional)
        self.assertEqual(session.language_pair, ("Urdu", "English"))

    def test_language_pair_before_both_detected(self) -> None:
        session = BidirectionalSession(configured_opposite="French")
        self.assertIsNone(session.language_pair)
        session.target_for("Arabic")
        self.assertEqual(session.language_pair, ("Arabic", "French"))

    def test_utterance_count(self) -> None:
        session = BidirectionalSession(configured_opposite="English")
        self.assertEqual(session.utterance_count, 0)
        session.target_for("Urdu")
        self.assertEqual(session.utterance_count, 1)
        session.target_for("English")
        self.assertEqual(session.utterance_count, 2)


if __name__ == "__main__":
    unittest.main()
