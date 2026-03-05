from pydantic import BaseModel
from typing import Optional


# Maps short lang codes to XTTS v2 language identifiers
XTTS_LANGUAGE_MAP = {
    "hin": "hi",  # Hindi
    "tam": "ta",  # Tamil  (XTTS v2 supports Tamil via multilingual)
    "tel": "te",  # Telugu
    "mal": "ml",  # Malayalam (may need fallback)
    "kan": "kn",  # Kannada (may need fallback)
    "ben": "bn",  # Bengali
    "guj": "gu",  # Gujarati (may need fallback)
    "mar": "mr",  # Marathi (may need fallback)
}

# XTTS v2 fully supported languages (others use Hindi as fallback)
XTTS_SUPPORTED = {"hi", "ta", "te", "bn"}

FALLBACK_LANGUAGE = "hi"  # Hindi is well-supported by XTTS


class SynthesisRequest(BaseModel):
    reference_audio: str  # absolute path to the reference/cloning audio on shared storage
    text: str             # translated text to synthesize
    target_language: str  # short code e.g. "tam"
    output_path: Optional[str] = None  # optional explicit output path
    segment_id: Optional[str] = None


class SynthesisResponse(BaseModel):
    output_audio: str   # path to synthesized wav file
    segment_id: Optional[str] = None
    request_id: str
    processing_time: float
    language_used: str  # actual XTTS language code used (may differ from requested)


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
