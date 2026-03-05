"""
Audio normalization and preprocessing utilities.
All audio is normalized to 16kHz mono WAV before synthesis.
"""
import subprocess
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def normalize_audio(input_path: str, output_path: str, sample_rate: int = 16000) -> str:
    """
    Normalize audio to 16kHz mono WAV using ffmpeg loudnorm filter.
    Returns output_path on success.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-ar", str(sample_rate),
        "-ac", "1",
        "-af", "loudnorm=I=-16:LRA=11:TP=-1.5",
        "-acodec", "pcm_s16le",
        output_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        logger.warning(f"loudnorm normalization failed, trying basic conversion: {result.stderr[:200]}")
        # Fallback: basic resample without loudnorm
        cmd_fallback = [
            "ffmpeg", "-y",
            "-i", input_path,
            "-ar", str(sample_rate),
            "-ac", "1",
            "-acodec", "pcm_s16le",
            output_path,
        ]
        result2 = subprocess.run(cmd_fallback, capture_output=True, text=True, timeout=60)
        if result2.returncode != 0:
            raise RuntimeError(f"Audio normalization failed: {result2.stderr}")
    return output_path


def validate_audio_file(path: str) -> None:
    """Validate that a file exists and is a readable audio file via ffprobe."""
    import os
    if not os.path.exists(path):
        raise FileNotFoundError(f"Audio file not found: {path}")
    if os.path.getsize(path) == 0:
        raise ValueError(f"Audio file is empty: {path}")

    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1", path]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise ValueError(f"Invalid or corrupted audio file: {path}")
