"""
Typed async HTTP clients for each downstream microservice.
Uses httpx with connection pooling.
"""
import os
import logging
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# Service base URLs — configured via environment (docker-compose sets these)
SEGMENTATION_URL = os.getenv("SEGMENTATION_SERVICE_URL", "http://audio-segmentation-service:8001")
TRANSLATION_URL = os.getenv("TRANSLATION_SERVICE_URL", "http://speech-translation-service:8002")
VOICE_CLONING_URL = os.getenv("VOICE_CLONING_SERVICE_URL", "http://voice-cloning-service:8003")
ASSEMBLY_URL = os.getenv("ASSEMBLY_SERVICE_URL", "http://audio-assembly-service:8004")

# Timeouts in seconds
SEGMENTATION_TIMEOUT = float(os.getenv("SEGMENTATION_TIMEOUT", "120"))
TRANSLATION_TIMEOUT = float(os.getenv("TRANSLATION_TIMEOUT", "300"))
VOICE_CLONING_TIMEOUT = float(os.getenv("VOICE_CLONING_TIMEOUT", "600"))
ASSEMBLY_TIMEOUT = float(os.getenv("ASSEMBLY_TIMEOUT", "300"))


async def call_segmentation_service(
    audio_bytes: bytes,
    audio_filename: str,
    srt_bytes: bytes,
    srt_filename: str,
) -> dict:
    """Call audio-segmentation-service POST /segment."""
    async with httpx.AsyncClient(timeout=SEGMENTATION_TIMEOUT) as client:
        response = await client.post(
            f"{SEGMENTATION_URL}/segment",
            files={
                "audio_file": (audio_filename, audio_bytes, "audio/wav"),
                "srt_file": (srt_filename, srt_bytes, "text/plain"),
            },
        )
        response.raise_for_status()
        return response.json()


async def call_translation_service(
    audio_path: str,
    target_language: str,
    segment_id: Optional[str] = None,
) -> dict:
    """
    Call speech-translation-service POST /translate.
    Reads audio file from shared storage.
    """
    audio_bytes = Path(audio_path).read_bytes()
    filename = Path(audio_path).name

    async with httpx.AsyncClient(timeout=TRANSLATION_TIMEOUT) as client:
        data = {"target_language": target_language}
        if segment_id:
            data["segment_id"] = segment_id

        response = await client.post(
            f"{TRANSLATION_URL}/translate",
            files={"audio_file": (filename, audio_bytes, "audio/wav")},
            data=data,
        )
        response.raise_for_status()
        return response.json()


async def call_voice_cloning_service(
    reference_audio: str,
    text: str,
    target_language: str,
    output_path: Optional[str] = None,
    segment_id: Optional[str] = None,
) -> dict:
    """Call voice-cloning-service POST /synthesize."""
    payload = {
        "reference_audio": reference_audio,
        "text": text,
        "target_language": target_language,
        "segment_id": segment_id,
    }
    if output_path:
        payload["output_path"] = output_path

    async with httpx.AsyncClient(timeout=VOICE_CLONING_TIMEOUT) as client:
        response = await client.post(
            f"{VOICE_CLONING_URL}/synthesize",
            json=payload,
        )
        response.raise_for_status()
        return response.json()


async def call_assembly_service(
    segments: list[str],
    job_id: Optional[str] = None,
    output_filename: Optional[str] = None,
) -> dict:
    """Call audio-assembly-service POST /merge."""
    payload = {
        "segments": segments,
        "job_id": job_id,
        "output_filename": output_filename,
    }
    async with httpx.AsyncClient(timeout=ASSEMBLY_TIMEOUT) as client:
        response = await client.post(
            f"{ASSEMBLY_URL}/merge",
            json=payload,
        )
        response.raise_for_status()
        return response.json()
