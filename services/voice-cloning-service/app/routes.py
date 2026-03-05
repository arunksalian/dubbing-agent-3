import os
import uuid
import time
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from .models import SynthesisRequest, SynthesisResponse, ErrorResponse, XTTS_LANGUAGE_MAP, XTTS_SUPPORTED, FALLBACK_LANGUAGE
from .model_loader import load_tts
from .audio_utils import normalize_audio, validate_audio_file

logger = logging.getLogger(__name__)
router = APIRouter()

SHARED_AUDIO_DIR = Path(os.getenv("SHARED_AUDIO_DIR", "/shared/audio"))
TTS_OUTPUT_DIR = SHARED_AUDIO_DIR / "tts_output"
TTS_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def synthesize_with_voice_clone(
    text: str,
    reference_audio: str,
    target_language: str,
    output_path: str,
) -> str:
    """
    Synthesize text in target language cloning the voice from reference_audio.
    Uses XTTS v2 zero-shot voice cloning.
    """
    tts = load_tts()

    xtts_lang = XTTS_LANGUAGE_MAP.get(target_language)
    language_used = xtts_lang if xtts_lang else FALLBACK_LANGUAGE

    if xtts_lang and xtts_lang not in XTTS_SUPPORTED:
        logger.warning(
            f"Language '{xtts_lang}' may have limited XTTS support, attempting anyway",
            extra={"language": xtts_lang},
        )

    # Normalize reference audio before cloning
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        norm_ref_path = tmp.name

    try:
        normalize_audio(reference_audio, norm_ref_path)

        tts.tts_to_file(
            text=text,
            speaker_wav=norm_ref_path,
            language=language_used,
            file_path=output_path,
            split_sentences=True,
        )
    finally:
        try:
            os.unlink(norm_ref_path)
        except OSError:
            pass

    return language_used


@router.post("/synthesize", response_model=SynthesisResponse)
async def synthesize(request: SynthesisRequest):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    logger.info(
        "Synthesis request",
        extra={
            "request_id": request_id,
            "segment_id": request.segment_id,
            "target_language": request.target_language,
            "text_length": len(request.text),
        },
    )

    # Validate inputs
    if not request.text or not request.text.strip():
        raise HTTPException(status_code=422, detail="Text is empty — nothing to synthesize")

    if request.target_language not in XTTS_LANGUAGE_MAP:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported language '{request.target_language}'. Supported: {list(XTTS_LANGUAGE_MAP.keys())}",
        )

    # Validate reference audio
    try:
        validate_audio_file(request.reference_audio)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(status_code=422, detail=f"Reference audio invalid: {e}")

    # Determine output path
    if request.output_path:
        output_path = request.output_path
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    else:
        seg_suffix = f"_{request.segment_id}" if request.segment_id else ""
        output_path = str(TTS_OUTPUT_DIR / f"synth_{request_id}{seg_suffix}.wav")

    # Run synthesis (CPU/GPU blocking call — handled by uvicorn worker)
    try:
        language_used = synthesize_with_voice_clone(
            text=request.text,
            reference_audio=request.reference_audio,
            target_language=request.target_language,
            output_path=output_path,
        )
    except Exception as e:
        logger.error(
            "Synthesis failed",
            extra={"request_id": request_id, "error": str(e)},
        )
        raise HTTPException(status_code=500, detail=f"Voice synthesis failed: {e}")

    processing_time = time.time() - start_time
    logger.info(
        "Synthesis complete",
        extra={
            "request_id": request_id,
            "segment_id": request.segment_id,
            "processing_time": round(processing_time, 3),
            "output_path": output_path,
        },
    )

    return SynthesisResponse(
        output_audio=output_path,
        segment_id=request.segment_id,
        request_id=request_id,
        processing_time=round(processing_time, 3),
        language_used=language_used,
    )


@router.get("/audio/{filename}")
async def get_audio(filename: str):
    """Serve synthesized audio files."""
    file_path = TTS_OUTPUT_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(str(file_path), media_type="audio/wav")


@router.get("/health")
async def health():
    return {"status": "healthy", "service": "voice-cloning-service"}
