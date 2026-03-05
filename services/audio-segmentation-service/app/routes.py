import os
import re
import uuid
import time
import logging
import subprocess
from pathlib import Path
from typing import List, Tuple

from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from fastapi.responses import JSONResponse

from .models import SegmentInfo, SegmentationResponse, ErrorResponse

logger = logging.getLogger(__name__)
router = APIRouter()

SHARED_AUDIO_DIR = Path(os.getenv("SHARED_AUDIO_DIR", "/shared/audio"))
SHARED_AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def parse_srt_time(time_str: str) -> float:
    """Convert SRT timestamp HH:MM:SS,mmm to seconds."""
    time_str = time_str.strip().replace(",", ".")
    parts = time_str.split(":")
    hours = float(parts[0])
    minutes = float(parts[1])
    seconds = float(parts[2])
    return hours * 3600 + minutes * 60 + seconds


def format_srt_time(time_str: str) -> str:
    """Normalize SRT timestamp to HH:MM:SS.mmm format."""
    return time_str.strip().replace(",", ".")


def parse_srt(srt_content: str) -> List[Tuple[int, str, str, str]]:
    """
    Parse SRT content into list of (index, start, end, text) tuples.
    Returns raw SRT timestamps as strings.
    """
    segments = []
    # Normalize line endings
    srt_content = srt_content.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\n+", srt_content.strip())

    for block in blocks:
        lines = [l for l in block.strip().split("\n") if l.strip()]
        if len(lines) < 3:
            continue

        # Index line
        try:
            index = int(lines[0].strip())
        except ValueError:
            raise ValueError(f"Invalid SRT block index: {lines[0]!r}")

        # Timestamp line
        time_pattern = r"(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})"
        match = re.match(time_pattern, lines[1].strip())
        if not match:
            raise ValueError(f"Invalid SRT timestamp line: {lines[1]!r}")

        start = format_srt_time(match.group(1))
        end = format_srt_time(match.group(2))
        text = " ".join(lines[2:])
        segments.append((index, start, end, text))

    if not segments:
        raise ValueError("SRT file contains no valid segments")

    return segments


def ffmpeg_cut_segment(
    input_path: str,
    output_path: str,
    start_time: str,
    end_time: str,
) -> None:
    """
    Cut audio segment using ffmpeg.
    Normalizes to 16kHz mono WAV.
    """
    start_sec = parse_srt_time(start_time)
    end_sec = parse_srt_time(end_time)
    duration = end_sec - start_sec

    if duration <= 0:
        raise ValueError(f"Invalid segment duration: start={start_time} end={end_time}")

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-ss", str(start_sec),
        "-t", str(duration),
        "-ar", "16000",      # 16kHz sample rate
        "-ac", "1",          # mono
        "-acodec", "pcm_s16le",  # 16-bit PCM WAV
        "-vn",               # no video
        output_path,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=120,
    )

    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr}")


@router.post("/segment", response_model=SegmentationResponse)
async def segment_audio(
    audio_file: UploadFile = File(..., description="Input audio file"),
    srt_file: UploadFile = File(..., description="SRT subtitle file with timestamps"),
):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    logger.info(
        "Segmentation request received",
        extra={"request_id": request_id, "audio": audio_file.filename, "srt": srt_file.filename},
    )

    # Create job directory
    job_dir = SHARED_AUDIO_DIR / request_id / "segments"
    job_dir.mkdir(parents=True, exist_ok=True)

    # Save uploaded audio
    audio_path = SHARED_AUDIO_DIR / request_id / f"input{Path(audio_file.filename).suffix or '.wav'}"
    try:
        audio_bytes = await audio_file.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty")
        audio_path.write_bytes(audio_bytes)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to save audio file", extra={"request_id": request_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to save audio: {e}")

    # Parse SRT
    try:
        srt_bytes = await srt_file.read()
        if not srt_bytes:
            raise HTTPException(status_code=400, detail="SRT file is empty")
        srt_content = srt_bytes.decode("utf-8", errors="replace")
        srt_segments = parse_srt(srt_content)
    except HTTPException:
        raise
    except ValueError as e:
        logger.error("Invalid SRT file", extra={"request_id": request_id, "error": str(e)})
        raise HTTPException(status_code=422, detail=f"Invalid SRT format: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse SRT: {e}")

    # Cut segments
    result_segments: List[SegmentInfo] = []
    failed = []

    for idx, start, end, text in srt_segments:
        seg_filename = f"segment_{idx:04d}.wav"
        seg_path = str(job_dir / seg_filename)

        try:
            ffmpeg_cut_segment(str(audio_path), seg_path, start, end)
            result_segments.append(
                SegmentInfo(
                    id=idx,
                    start=start,
                    end=end,
                    file=str(job_dir / seg_filename),
                )
            )
            logger.debug(
                "Segment cut",
                extra={"request_id": request_id, "segment_id": idx, "start": start, "end": end},
            )
        except Exception as e:
            logger.warning(
                "Failed to cut segment",
                extra={"request_id": request_id, "segment_id": idx, "error": str(e)},
            )
            failed.append(idx)

    if not result_segments:
        raise HTTPException(status_code=500, detail="All segments failed to cut")

    processing_time = time.time() - start_time
    logger.info(
        "Segmentation complete",
        extra={
            "request_id": request_id,
            "total_segments": len(result_segments),
            "failed": len(failed),
            "processing_time": round(processing_time, 3),
        },
    )

    return SegmentationResponse(
        segments=result_segments,
        request_id=request_id,
        processing_time=round(processing_time, 3),
        total_segments=len(result_segments),
    )


@router.get("/health")
async def health():
    return {"status": "healthy", "service": "audio-segmentation-service"}
