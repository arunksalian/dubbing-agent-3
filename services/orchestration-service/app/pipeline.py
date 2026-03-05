"""
Core dubbing pipeline.
Orchestrates segmentation → translation+synthesis (parallel) → assembly.
Uses asyncio.gather for concurrent segment processing.
"""
import asyncio
import logging
import time
from typing import Optional

from .models import JobStatus, SegmentResult
from .service_clients import (
    call_segmentation_service,
    call_translation_service,
    call_voice_cloning_service,
    call_assembly_service,
)

logger = logging.getLogger(__name__)

# Max segments processed in parallel — tune based on GPU/CPU capacity
MAX_CONCURRENT_SEGMENTS = int(__import__("os").getenv("MAX_CONCURRENT_SEGMENTS", "4"))


async def process_single_segment(
    segment: dict,
    target_language: str,
    semaphore: asyncio.Semaphore,
) -> Optional[SegmentResult]:
    """
    Translate + synthesize a single segment.
    Returns SegmentResult or None on failure.
    """
    seg_id = segment["id"]
    seg_file = segment["file"]

    async with semaphore:
        try:
            logger.info(
                "Processing segment",
                extra={"segment_id": seg_id, "file": seg_file},
            )

            # Step 1: Translate
            translation = await call_translation_service(
                audio_path=seg_file,
                target_language=target_language,
                segment_id=str(seg_id),
            )
            original_text = translation.get("original_text", "")
            translated_text = translation.get("translated_text", "")

            if not translated_text:
                logger.warning(
                    "Empty translation for segment",
                    extra={"segment_id": seg_id},
                )
                return None

            # Step 2: Voice cloning synthesis
            synthesis = await call_voice_cloning_service(
                reference_audio=seg_file,
                text=translated_text,
                target_language=target_language,
                segment_id=str(seg_id),
            )
            synthesized_audio = synthesis["output_audio"]

            logger.info(
                "Segment complete",
                extra={
                    "segment_id": seg_id,
                    "original_text": original_text[:50],
                    "synthesized_audio": synthesized_audio,
                },
            )

            return SegmentResult(
                segment_id=seg_id,
                start=segment["start"],
                end=segment["end"],
                original_text=original_text,
                translated_text=translated_text,
                synthesized_audio=synthesized_audio,
            )

        except Exception as e:
            logger.error(
                "Segment processing failed",
                extra={"segment_id": seg_id, "error": str(e)},
            )
            return None


async def run_dubbing_pipeline(
    audio_bytes: bytes,
    audio_filename: str,
    srt_bytes: bytes,
    srt_filename: str,
    target_language: str,
    job_id: str,
    status_callback=None,
) -> dict:
    """
    Execute the complete dubbing pipeline.

    Returns dict with keys:
        output_audio, total_segments, completed_segments, failed_segments, processing_time
    """
    pipeline_start = time.time()

    async def update_status(status: JobStatus, **kwargs):
        if status_callback:
            await status_callback(status, **kwargs)

    # --- Stage 1: Segmentation ---
    await update_status(JobStatus.SEGMENTING)
    logger.info("Starting segmentation", extra={"job_id": job_id})

    try:
        seg_response = await call_segmentation_service(
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            srt_bytes=srt_bytes,
            srt_filename=srt_filename,
        )
    except Exception as e:
        logger.error("Segmentation failed", extra={"job_id": job_id, "error": str(e)})
        raise RuntimeError(f"Segmentation failed: {e}")

    segments = seg_response["segments"]
    total = len(segments)
    logger.info(
        "Segmentation done",
        extra={"job_id": job_id, "total_segments": total},
    )

    if total == 0:
        raise RuntimeError("No segments produced by segmentation service")

    # --- Stage 2: Parallel translation + synthesis ---
    await update_status(JobStatus.PROCESSING, total_segments=total)

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_SEGMENTS)
    tasks = [
        process_single_segment(seg, target_language, semaphore)
        for seg in segments
    ]

    results = await asyncio.gather(*tasks, return_exceptions=False)

    # Separate successes from failures; maintain original order
    ordered_results = []
    failed = 0
    for seg, result in zip(segments, results):
        if result is not None:
            ordered_results.append(result)
        else:
            failed += 1
            logger.warning(
                "Segment skipped due to failure",
                extra={"job_id": job_id, "segment_id": seg["id"]},
            )

    completed = len(ordered_results)
    logger.info(
        "Parallel processing done",
        extra={"job_id": job_id, "completed": completed, "failed": failed},
    )

    if completed == 0:
        raise RuntimeError("All segments failed to process")

    # Sort by segment_id to preserve original ordering
    ordered_results.sort(key=lambda r: r.segment_id)
    synthesized_files = [r.synthesized_audio for r in ordered_results]

    # --- Stage 3: Assembly ---
    await update_status(JobStatus.ASSEMBLING)
    logger.info("Assembling final audio", extra={"job_id": job_id})

    try:
        assembly_response = await call_assembly_service(
            segments=synthesized_files,
            job_id=job_id,
            output_filename=f"dubbed_{job_id}",
        )
    except Exception as e:
        logger.error("Assembly failed", extra={"job_id": job_id, "error": str(e)})
        raise RuntimeError(f"Audio assembly failed: {e}")

    processing_time = time.time() - pipeline_start

    logger.info(
        "Pipeline complete",
        extra={
            "job_id": job_id,
            "output_audio": assembly_response["output_audio"],
            "processing_time": round(processing_time, 3),
        },
    )

    return {
        "output_audio": assembly_response["output_audio"],
        "total_segments": total,
        "completed_segments": completed,
        "failed_segments": failed,
        "processing_time": round(processing_time, 3),
        "segment_results": ordered_results,
    }
