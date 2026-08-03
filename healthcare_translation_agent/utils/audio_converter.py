"""WAV-to-OGG conversion via FFmpeg with graceful fallback."""

import os
import shutil
import subprocess
import tempfile
from utils.logger import get_logger

logger = get_logger(__name__)

_HAS_FFMPEG: bool | None = None


def _check_ffmpeg() -> bool:
    global _HAS_FFMPEG
    if _HAS_FFMPEG is not None:
        return _HAS_FFMPEG
    _HAS_FFMPEG = shutil.which("ffmpeg") is not None
    if not _HAS_FFMPEG:
        logger.warning("ffmpeg_not_found", extra={"detail": "WAV->OGG conversion will not be available"})
    return _HAS_FFMPEG


async def wav_to_ogg(wav_bytes: bytes) -> bytes:
    if not _check_ffmpeg():
        raise RuntimeError("FFmpeg is not installed. Cannot convert WAV to OGG.")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as wav_f:
        wav_f.write(wav_bytes)
        wav_path = wav_f.name

    ogg_path = wav_path.replace(".wav", ".ogg")

    try:
        subprocess.run(
            ["ffmpeg", "-i", wav_path, "-c:a", "libopus", "-b:a", "24k", ogg_path],
            capture_output=True,
            check=True,
            timeout=30,
        )
        with open(ogg_path, "rb") as f:
            ogg_bytes = f.read()
        return ogg_bytes
    except subprocess.CalledProcessError as exc:
        logger.error("ffmpeg_conversion_failed", extra={"stderr": exc.stderr.decode(errors="replace")})
        raise RuntimeError("FFmpeg conversion failed") from exc
    except subprocess.TimeoutExpired:
        raise RuntimeError("FFmpeg conversion timed out")
    finally:
        try:
            os.unlink(wav_path)
            os.unlink(ogg_path)
        except OSError:
            pass
