"""Pure-Python mu-law ↔ linear PCM conversion and WAV utilities.

Telnyx media streams use 8-bit mu-law (PCMU / G.711) audio at 8000 Hz.
This module converts between PCMU and 16-bit linear PCM so our STT and TTS
services can process the audio.
"""

import struct


def mulaw_to_linear(mulaw_sample: int) -> int:
    """Decode one 8-bit mu-law byte to a signed 16-bit linear PCM sample."""
    mulaw_sample = ~mulaw_sample & 0xFF
    sign = mulaw_sample & 0x80
    exponent = (mulaw_sample >> 4) & 0x07
    mantissa = mulaw_sample & 0x0F
    sample = ((mantissa << 3) + 0x84) << (exponent + 2)
    sample -= 0x84 << 8
    if sign:
        sample = -sample
    return max(-32768, min(32767, sample))


def linear_to_mulaw(linear_sample: int) -> int:
    """Encode one signed 16-bit linear PCM sample to 8-bit mu-law."""
    MAX = 0x7FFF
    BIAS = 0x84
    sign = 0
    if linear_sample < 0:
        sign = 0x80
        linear_sample = (-linear_sample) + BIAS
    else:
        linear_sample = linear_sample + BIAS
    if linear_sample > MAX:
        linear_sample = MAX
    exponent = 0
    temp = linear_sample
    while temp > 0x3F and exponent < 7:
        temp >>= 1
        exponent += 1
    mantissa = (linear_sample >> (exponent + 3)) & 0x0F
    return (~(sign | (exponent << 4) | mantissa)) & 0xFF


def decode_pcmu_to_pcm16(pcmu_bytes: bytes) -> bytes:
    """Convert a block of PCMU bytes to 16-bit linear PCM (little-endian)."""
    samples = []
    for byte in pcmu_bytes:
        sample = mulaw_to_linear(byte)
        samples.append(struct.pack("<h", sample))
    return b"".join(samples)


def encode_pcm16_to_pcmu(pcm16_bytes: bytes) -> bytes:
    """Convert 16-bit linear PCM (little-endian) back to PCMU bytes."""
    result = bytearray()
    for i in range(0, len(pcm16_bytes), 2):
        sample = struct.unpack("<h", pcm16_bytes[i : i + 2])[0]
        result.append(linear_to_mulaw(sample))
    return bytes(result)


def pcmu_to_wav(pcmu_bytes: bytes, sample_rate: int = 8000) -> bytes:
    """Wrap raw PCMU audio in a WAV container for STT services.

    All STT providers (Groq, Whisper, etc.) accept WAV.  We use the
    WAVE_FORMAT_MULAW (0x0101) codec tag so no transcoding is needed.
    """
    num_channels = 1
    bits_per_sample = 8
    byte_rate = sample_rate * num_channels * bits_per_sample // 8
    block_align = num_channels * bits_per_sample // 8
    data_size = len(pcmu_bytes)

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,  # chunk size
        0x0101,  # WAVE_FORMAT_MULAW
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcmu_bytes


def pcm16_to_wav(pcm16_bytes: bytes, sample_rate: int = 8000) -> bytes:
    """Wrap 16-bit linear PCM in a WAV container."""
    num_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * num_channels * bits_per_sample // 8
    block_align = num_channels * bits_per_sample // 8
    data_size = len(pcm16_bytes)

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        0x0001,  # WAVE_FORMAT_PCM
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcm16_bytes


def wav_to_pcm16(wav_bytes: bytes) -> bytes:
    """Extract raw PCM16 data from a WAV container.

    Supports both PCM (0x0001) and MuLaw (0x0101) formats.
    For MuLaw, decodes to PCM16 first.
    """
    if len(wav_bytes) < 44:
        raise ValueError("WAV data too short for header")
    if wav_bytes[:4] != b"RIFF" or wav_bytes[8:12] != b"WAVE":
        raise ValueError("Invalid WAV header")

    bits_per_sample = struct.unpack_from("<H", wav_bytes, 34)[0]
    audio_format = struct.unpack_from("<H", wav_bytes, 20)[0]

    offset = 12
    data_offset = 0
    data_size = 0
    while offset + 8 <= len(wav_bytes):
        chunk_id = wav_bytes[offset:offset+4]
        chunk_size = struct.unpack_from("<I", wav_bytes, offset + 4)[0]
        if chunk_id == b"data":
            data_offset = offset + 8
            data_size = chunk_size
            break
        offset += 8 + chunk_size
        if chunk_size % 2:
            offset += 1

    if data_offset == 0 or data_offset + data_size > len(wav_bytes):
        raise ValueError("No data chunk found in WAV")

    pcm_data = wav_bytes[data_offset:data_offset + data_size]

    if audio_format == 0x0101:
        return decode_pcmu_to_pcm16(pcm_data)
    if audio_format != 0x0001:
        raise ValueError(f"Unsupported WAV audio format: {audio_format}")

    if bits_per_sample == 8:
        import array
        unsigned = array.array("B", pcm_data)
        signed = array.array("h", (b - 128 << 8 for b in unsigned))
        return signed.tobytes()

    if bits_per_sample == 16:
        return pcm_data

    raise ValueError(f"Unsupported bits per sample: {bits_per_sample}")


def wav_to_pcmu(wav_bytes: bytes) -> bytes:
    """Decode any supported WAV format directly to PCMU."""
    pcm16 = wav_to_pcm16(wav_bytes)
    return encode_pcm16_to_pcmu(pcm16)
