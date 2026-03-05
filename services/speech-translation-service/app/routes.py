import os
import uuid
import time
import logging
import tempfile
from pathlib import Path
from typing import Optional

import torch
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse

from .models import TranslationResponse, ErrorResponse, LANGUAGE_CODE_MAP, SUPPORTED_LANGUAGES
from .model_loader import load_whisper, load_translation_model, get_device

logger = logging.getLogger(__name__)
router = APIRouter()

SHARED_AUDIO_DIR = Path(os.getenv("SHARED_AUDIO_DIR", "/shared/audio"))


def transcribe_audio(audio_path: str) -> str:
    """Transcribe English audio using Whisper large-v3."""
    model = load_whisper()
    logger.debug(f"Transcribing {audio_path}")
    result = model.transcribe(
        audio_path,
        language="en",
        task="transcribe",
        fp16=torch.cuda.is_available(),
        verbose=False,
    )
    text = result["text"].strip()
    logger.debug(f"Transcription: {text!r}")
    return text


def translate_text(text: str, target_lang_code: str) -> str:
    """
    Translate English text to target Indian language using IndicTrans2.

    Args:
        text: English input text
        target_lang_code: short code like 'tam', 'hin', etc.
    """
    if not text:
        return ""

    flores_code = LANGUAGE_CODE_MAP.get(target_lang_code)
    if not flores_code:
        raise ValueError(f"Unsupported language: {target_lang_code}. Supported: {SUPPORTED_LANGUAGES}")

    model, tokenizer, processor = load_translation_model()
    device = get_device()

    # IndicTrans2 expects source language as eng_Latn
    src_lang = "eng_Latn"

    batch = processor.preprocess_batch(
        [text],
        src_lang=src_lang,
        tgt_lang=flores_code,
    )

    inputs = tokenizer(
        batch,
        truncation=True,
        padding="longest",
        return_tensors="pt",
        return_attention_mask=True,
    ).to(device)

    with torch.no_grad():
        generated_tokens = model.generate(
            **inputs,
            use_cache=True,
            min_length=0,
            max_length=256,
            num_beams=5,
            num_return_sequences=1,
        )

    with tokenizer.as_target_tokenizer():
        decoded = tokenizer.batch_decode(
            generated_tokens.detach().cpu().tolist(),
            skip_special_tokens=True,
            clean_up_tokenization_spaces=True,
        )

    translations = processor.postprocess_batch(decoded, lang=flores_code)
    return translations[0] if translations else ""


@router.post("/translate", response_model=TranslationResponse)
async def translate(
    audio_file: UploadFile = File(..., description="Audio segment (WAV, 16kHz mono)"),
    target_language: str = Form(..., description=f"Target language code. Supported: {SUPPORTED_LANGUAGES}"),
    segment_id: Optional[str] = Form(None, description="Optional segment identifier for tracking"),
):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    logger.info(
        "Translation request",
        extra={
            "request_id": request_id,
            "segment_id": segment_id,
            "target_language": target_language,
        },
    )

    if target_language not in LANGUAGE_CODE_MAP:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported target_language '{target_language}'. Supported: {SUPPORTED_LANGUAGES}",
        )

    # Save audio to temp file for Whisper
    suffix = Path(audio_file.filename or "audio.wav").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp_path = tmp.name
        audio_bytes = await audio_file.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Audio file is empty")
        tmp.write(audio_bytes)

    try:
        # Step 1: Transcribe
        transcribe_start = time.time()
        try:
            original_text = transcribe_audio(tmp_path)
        except Exception as e:
            logger.error(
                "Transcription failed",
                extra={"request_id": request_id, "error": str(e)},
            )
            raise HTTPException(status_code=500, detail=f"Transcription failed: {e}")

        transcribe_time = time.time() - transcribe_start
        logger.info(
            "Transcription done",
            extra={
                "request_id": request_id,
                "segment_id": segment_id,
                "transcribe_time": round(transcribe_time, 3),
                "text_length": len(original_text),
            },
        )

        if not original_text:
            logger.warning(
                "Empty transcription",
                extra={"request_id": request_id, "segment_id": segment_id},
            )
            original_text = ""

        # Step 2: Translate
        translate_start = time.time()
        try:
            translated_text = translate_text(original_text, target_language)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except Exception as e:
            logger.error(
                "Translation failed",
                extra={"request_id": request_id, "error": str(e)},
            )
            raise HTTPException(status_code=500, detail=f"Translation failed: {e}")

        translate_time = time.time() - translate_start
        processing_time = time.time() - start_time

        logger.info(
            "Translation complete",
            extra={
                "request_id": request_id,
                "segment_id": segment_id,
                "translate_time": round(translate_time, 3),
                "processing_time": round(processing_time, 3),
            },
        )

        return TranslationResponse(
            original_text=original_text,
            translated_text=translated_text,
            source_language="eng",
            target_language=target_language,
            segment_id=segment_id,
            request_id=request_id,
            processing_time=round(processing_time, 3),
        )

    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


@router.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "speech-translation-service",
        "supported_languages": SUPPORTED_LANGUAGES,
    }


@router.get("/languages")
async def list_languages():
    return {
        "supported_languages": SUPPORTED_LANGUAGES,
        "language_map": LANGUAGE_CODE_MAP,
    }
