import unittest

from api.translate import _accepts_json


class AcceptHeaderTests(unittest.TestCase):
    def test_application_json(self) -> None:
        self.assertTrue(_accepts_json("application/json"))

    def test_wildcard(self) -> None:
        self.assertTrue(_accepts_json("*/*"))

    def test_application_wildcard(self) -> None:
        self.assertTrue(_accepts_json("application/*"))

    def test_audio_mpeg_rejects(self) -> None:
        self.assertFalse(_accepts_json("audio/mpeg"))

    def test_multiple_with_json(self) -> None:
        self.assertTrue(_accepts_json("text/html, application/json; q=0.9, */*; q=0.1"))

    def test_multiple_without_json(self) -> None:
        self.assertFalse(_accepts_json("text/html, audio/mpeg"))

    def test_none_header(self) -> None:
        self.assertFalse(_accepts_json(None))

    def test_empty_header(self) -> None:
        self.assertFalse(_accepts_json(""))


if __name__ == "__main__":
    unittest.main()
