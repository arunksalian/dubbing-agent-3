from pydantic import BaseModel
from typing import Optional


# Maps short language codes to IndicTrans2 Flores-200 language tags
LANGUAGE_CODE_MAP = {
    "hin": "hin_Deva",   # Hindi
    "tam": "tam_Taml",   # Tamil
    "tel": "tel_Telu",   # Telugu
    "mal": "mal_Mlym",   # Malayalam
    "kan": "kan_Knda",   # Kannada
    "ben": "ben_Beng",   # Bengali
    "guj": "guj_Gujr",   # Gujarati
    "mar": "mar_Deva",   # Marathi
    "pan": "pan_Guru",   # Punjabi
    "ory": "ory_Orya",   # Odia
    "asm": "asm_Beng",   # Assamese
    "urd": "urd_Arab",   # Urdu
}

SUPPORTED_LANGUAGES = list(LANGUAGE_CODE_MAP.keys())


class TranslationResponse(BaseModel):
    original_text: str
    translated_text: str
    source_language: str
    target_language: str
    segment_id: Optional[str] = None
    request_id: str
    processing_time: float


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
