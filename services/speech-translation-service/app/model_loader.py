"""
Singleton model loader for Whisper and IndicTrans2.
Models are loaded once at startup and reused across requests.
"""
import logging
import os
from functools import lru_cache

import torch

logger = logging.getLogger(__name__)

_whisper_model = None
_translation_model = None
_translation_tokenizer = None
_indic_processor = None


def get_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def load_whisper():
    global _whisper_model
    if _whisper_model is not None:
        return _whisper_model

    import whisper
    model_name = os.getenv("WHISPER_MODEL", "large-v3")
    device = get_device()
    logger.info(f"Loading Whisper model '{model_name}' on {device}")
    _whisper_model = whisper.load_model(model_name, device=device)
    logger.info("Whisper model loaded")
    return _whisper_model


def load_translation_model():
    global _translation_model, _translation_tokenizer, _indic_processor
    if _translation_model is not None:
        return _translation_model, _translation_tokenizer, _indic_processor

    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    from IndicTransTokenizer import IndicProcessor

    model_name = os.getenv("INDICTRANS_MODEL", "ai4bharat/indictrans2-en-indic-1B")
    device = get_device()

    logger.info(f"Loading IndicTrans2 tokenizer from '{model_name}'")
    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)

    logger.info(f"Loading IndicTrans2 model from '{model_name}' on {device}")
    model = AutoModelForSeq2SeqLM.from_pretrained(
        model_name,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    model = model.to(device)
    model.eval()

    processor = IndicProcessor(inference=True)

    _translation_model = model
    _translation_tokenizer = tokenizer
    _indic_processor = processor

    logger.info("IndicTrans2 model loaded")
    return _translation_model, _translation_tokenizer, _indic_processor
