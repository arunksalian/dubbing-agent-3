import os
import uuid
import time
import asyncio
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse

from .models import DubJobResponse, DubStatus, JobStatus
from .pipeline import run_dubbing_pipeline

logger = logging.getLogger(__name__)
router = APIRouter()

SHARED_AUDIO_DIR = Path(os.getenv("SHARED_AUDIO_DIR", "/shared/audio"))

# In-memory job store (replace with Redis in production)
_job_store: dict[str, dict] = {}

SUPPORTED_LANGUAGES = [
    "hin", "tam", "tel", "mal", "kan", "ben", "guj", "mar", "pan", "ory", "asm", "urd"
]


async def _run_job(job_id: str, audio_bytes: bytes, audio_filename: str,
                   srt_bytes: bytes, srt_filename: str, target_language: str):
    """Background task that runs the pipeline and updates job store."""

    async def status_update(status: JobStatus, **kwargs):
        _job_store[job_id].update({"status": status, **kwargs})

    try:
        result = await run_dubbing_pipeline(
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            srt_bytes=srt_bytes,
            srt_filename=srt_filename,
            target_language=target_language,
            job_id=job_id,
            status_callback=status_update,
        )
        _job_store[job_id].update({
            "status": JobStatus.COMPLETED,
            "output_audio": result["output_audio"],
            "total_segments": result["total_segments"],
            "completed_segments": result["completed_segments"],
            "failed_segments": result["failed_segments"],
            "processing_time": result["processing_time"],
        })
        logger.info(
            "Job completed",
            extra={"job_id": job_id, "processing_time": result["processing_time"]},
        )
    except Exception as e:
        logger.error("Job failed", extra={"job_id": job_id, "error": str(e)})
        _job_store[job_id].update({
            "status": JobStatus.FAILED,
            "error": str(e),
        })


@router.post("/dub", response_model=DubJobResponse, status_code=202)
async def dub(
    background_tasks: BackgroundTasks,
    audio_file: UploadFile = File(..., description="English audio file to dub"),
    srt_file: UploadFile = File(..., description="SRT file with segment timestamps"),
    target_language: str = Form(..., description=f"Target Indian language code. Options: {SUPPORTED_LANGUAGES}"),
):
    """
    Submit a dubbing job. Returns immediately with a job_id.
    Poll GET /dub/{job_id} for status and result.
    """
    if target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported target_language '{target_language}'. Supported: {SUPPORTED_LANGUAGES}",
        )

    job_id = str(uuid.uuid4())

    # Read files upfront (UploadFile stream is exhausted in background)
    audio_bytes = await audio_file.read()
    srt_bytes = await srt_file.read()

    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty")
    if not srt_bytes:
        raise HTTPException(status_code=400, detail="SRT file is empty")

    _job_store[job_id] = {
        "job_id": job_id,
        "status": JobStatus.PENDING,
        "target_language": target_language,
        "total_segments": 0,
        "completed_segments": 0,
        "failed_segments": 0,
        "output_audio": None,
        "processing_time": None,
        "error": None,
    }

    logger.info(
        "Job submitted",
        extra={"job_id": job_id, "target_language": target_language},
    )

    background_tasks.add_task(
        _run_job,
        job_id=job_id,
        audio_bytes=audio_bytes,
        audio_filename=audio_file.filename or "input.wav",
        srt_bytes=srt_bytes,
        srt_filename=srt_file.filename or "input.srt",
        target_language=target_language,
    )

    return DubJobResponse(
        job_id=job_id,
        status=JobStatus.PENDING,
        target_language=target_language,
    )


@router.post("/dub/sync", response_model=DubJobResponse)
async def dub_sync(
    audio_file: UploadFile = File(..., description="English audio file to dub"),
    srt_file: UploadFile = File(..., description="SRT file with segment timestamps"),
    target_language: str = Form(..., description=f"Target Indian language code. Options: {SUPPORTED_LANGUAGES}"),
):
    """
    Synchronous dubbing endpoint — waits for completion.
    Suitable for shorter files; use /dub (async) for long files.
    """
    if target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported target_language '{target_language}'. Supported: {SUPPORTED_LANGUAGES}",
        )

    job_id = str(uuid.uuid4())

    audio_bytes = await audio_file.read()
    srt_bytes = await srt_file.read()

    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty")
    if not srt_bytes:
        raise HTTPException(status_code=400, detail="SRT file is empty")

    try:
        result = await run_dubbing_pipeline(
            audio_bytes=audio_bytes,
            audio_filename=audio_file.filename or "input.wav",
            srt_bytes=srt_bytes,
            srt_filename=srt_file.filename or "input.srt",
            target_language=target_language,
            job_id=job_id,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    return DubJobResponse(
        job_id=job_id,
        status=JobStatus.COMPLETED,
        output_audio=result["output_audio"],
        total_segments=result["total_segments"],
        completed_segments=result["completed_segments"],
        failed_segments=result["failed_segments"],
        target_language=target_language,
        processing_time=result["processing_time"],
    )


@router.get("/dub/{job_id}", response_model=DubStatus)
async def get_job_status(job_id: str):
    """Poll job status. When status is 'completed', output_audio contains the result path."""
    if job_id not in _job_store:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    job = _job_store[job_id]
    return DubStatus(**job)


@router.get("/dub/{job_id}/download")
async def download_result(job_id: str):
    """Download the final dubbed audio file."""
    if job_id not in _job_store:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    job = _job_store[job_id]
    if job["status"] != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail=f"Job is not completed. Current status: {job['status']}",
        )

    output_path = job.get("output_audio")
    if not output_path or not Path(output_path).exists():
        raise HTTPException(status_code=404, detail="Output audio file not found")

    return FileResponse(
        output_path,
        media_type="audio/wav",
        filename=f"dubbed_{job_id}.wav",
    )


@router.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "orchestration-service",
        "active_jobs": len([j for j in _job_store.values() if j["status"] in (JobStatus.PENDING, JobStatus.PROCESSING, JobStatus.SEGMENTING, JobStatus.ASSEMBLING)]),
    }
