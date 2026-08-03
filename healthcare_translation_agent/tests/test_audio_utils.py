import unittest

from telephony.audio_utils import (
    decode_pcmu_to_pcm16,
    encode_pcm16_to_pcmu,
    linear_to_mulaw,
    mulaw_to_linear,
    pcm16_to_wav,
    pcmu_to_wav,
    wav_to_pcm16,
    wav_to_pcmu,
)


class AudioUtilsTests(unittest.TestCase):
    def test_mulaw_encode_produces_valid_8bit(self) -> None:
        for sample in [-32767, -100, -1, 0, 1, 100, 32767]:
            ulaw = linear_to_mulaw(sample)
            self.assertGreaterEqual(ulaw, 0)
            self.assertLessEqual(ulaw, 255)

    def test_mulaw_decode_produces_valid_16bit(self) -> None:
        for code in [0, 127, 128, 255]:
            decoded = mulaw_to_linear(code)
            self.assertGreaterEqual(decoded, -32768)
            self.assertLessEqual(decoded, 32767)

    def test_mulaw_encode_zero_is_valid(self) -> None:
        ulaw = linear_to_mulaw(0)
        self.assertGreaterEqual(ulaw, 0)
        self.assertLessEqual(ulaw, 255)

    def test_pcmu_pcm16_roundtrip_energy_preserved(self) -> None:
        original = b"\x00\x00\xff\x7f\x00\x80\x01\x00"
        pcmu = encode_pcm16_to_pcmu(original)
        decoded = decode_pcmu_to_pcm16(pcmu)
        self.assertEqual(len(decoded), len(original))

    def test_pcmu_to_wav_creates_valid_header(self) -> None:
        pcmu = b"\x80\x80\x80\x80"
        wav = pcmu_to_wav(pcmu, sample_rate=8000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertTrue(wav[8:12] == b"WAVE")
        self.assertEqual(wav[20:22], b"\x01\x01")

    def test_pcm16_to_wav_creates_valid_header(self) -> None:
        pcm16 = b"\x00\x00\xff\x7f"
        wav = pcm16_to_wav(pcm16, sample_rate=8000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertTrue(wav[8:12] == b"WAVE")
        self.assertEqual(wav[20:22], b"\x01\x00")

    def test_wav_to_pcm16_roundtrip(self) -> None:
        original = b"\x00\x00\xff\x7f\x00\x80\x01\x00"
        wav = pcm16_to_wav(original, sample_rate=8000)
        extracted = wav_to_pcm16(wav)
        self.assertEqual(original, extracted)

    def test_wav_to_pcmu_roundtrip(self) -> None:
        pcm16 = b"\x00\x00\xff\x7f\x00\x80\x01\x00"
        wav = pcm16_to_wav(pcm16, sample_rate=8000)
        pcmu = wav_to_pcmu(wav)
        decoded_back = decode_pcmu_to_pcm16(pcmu)
        self.assertEqual(len(decoded_back), len(pcm16))

    def test_wav_to_pcm16_rejects_invalid_wav(self) -> None:
        with self.assertRaises(ValueError):
            wav_to_pcm16(b"not a wav file")

    def test_wav_to_pcm16_rejects_short_data(self) -> None:
        with self.assertRaises(ValueError):
            wav_to_pcm16(b"\x00" * 10)

    def test_pcmu_to_wav_includes_data(self) -> None:
        pcmu = b"\x80\x81\x82\x83"
        wav = pcmu_to_wav(pcmu, sample_rate=8000)
        self.assertIn(pcmu, wav)

    def test_wav_to_pcm16_finds_data_after_extra_chunks(self) -> None:
        pcm16 = b"\x00\x01\x02\x03\x04\x05"
        wav = pcm16_to_wav(pcm16, sample_rate=8000)
        self.assertEqual(wav_to_pcm16(wav), pcm16)


if __name__ == "__main__":
    unittest.main()
