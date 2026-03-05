import os
import uuid
import time
import logging
import subprocess
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .models import MergeRequest, MergeResponse

logger = logging.getLogger(__name__)
router = APIRouter()

SHARED_AUDIO_DIR = Path(os.getenv("SHARED_AUDIO_DIR", "/shared/audio"))
MERGED_OUTPUT_DIR = SHARED_AUDIO_DIR / "merged"
MERGED_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def validate_segment_files(segments: list[str]) -> None:
    """Ensure all segment files exist and are non-empty."""
    for seg_path in segments:
        if not os.path.exists(seg_path):
            raise FileNotFoundError(f"Segment file not found: {seg_path}")
        if os.path.getsize(seg_path) == 0:
            raise ValueError(f"Segment file is empty: {seg_path}")


def merge_audio_segments(segment_paths: list[str], output_path: str) -> None:
    """
    Merge ordered audio segments using ffmpeg concat demuxer.
    All inputs must be same format/sample rate (guaranteed by upstream services).
    """
    # Write ffmpeg concat list file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        concat_list_path = f.name
        for seg in segment_paths:
            # ffmpeg concat list requires escaped paths
            escaped = seg.replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")

    try:
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_list_path,
            "-ar", "16000",
            "-ac", "1",
            "-acodec", "pcm_s16le",
            output_path,
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,  # up to 10 mins for long files
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg merge failed: {result.stderr}")
    finally:
        try:
            os.unlink(concat_list_path)
        except OSError:
            pass


@router.post("/merge", response_model=MergeResponse)
async def merge(request: MergeRequest):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    logger.info(
        "Merge request",
        extra={
            "request_id": request_id,
            "job_id": request.job_id,
            "total_segments": len(request.segments),
        },
    )

    if not request.segments:
        raise HTTPException(status_code=422, detail="No segments provided")

    if len(request.segments) > 5000:
        raise HTTPException(status_code=422, detail="Too many segments (max 5000)")

    # Validate all files exist first
    try:
        validate_segment_files(request.segments)
    except FileNotFoundError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Determine output path
    filename_stem = request.output_filename or f"dubbed_{request.job_id or request_id}"
    output_path = str(MERGED_OUTPUT_DIR / f"{filename_stem}.wav")

    try:
        merge_audio_segments(request.segments, output_path)
    except RuntimeError as e:
        logger.error("Merge failed", extra={"request_id": request_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error("Unexpected merge error", extra={"request_id": request_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Audio assembly failed: {e}")

    processing_time = time.time() - start_time
    logger.info(
        "Merge complete",
        extra={
            "request_id": request_id,
            "processing_time": round(processing_time, 3),
            "output_path": output_path,
        },
    )

    return MergeResponse(
        output_audio=output_path,
        total_segments=len(request.segments),
        job_id=request.job_id,
        request_id=request_id,
        processing_time=round(processing_time, 3),
    )


@router.get("/audio/{filename}")
async def get_audio(filename: str):
    """Serve merged audio files."""
    file_path = MERGED_OUTPUT_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(str(file_path), media_type="audio/wav", filename=filename)


@router.get("/health")
async def health():
    return {"status": "healthy", "service": "audio-assembly-service"}
