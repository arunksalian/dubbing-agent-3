"""
Singleton loader for Coqui TTS XTTS v2 model.
XTTS v2 supports multilingual voice cloning in a single model.
"""
import logging
import os

logger = logging.getLogger(__name__)

_tts_model = None


def load_tts():
    global _tts_model
    if _tts_model is not None:
        return _tts_model

    from TTS.api import TTS
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_name = os.getenv("TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2")

    logger.info(f"Loading Coqui TTS model '{model_name}' on {device}")

    # TTS() auto-downloads model on first run
    tts = TTS(model_name).to(device)
    _tts_model = tts

    logger.info("Coqui TTS XTTS v2 model loaded")
    return _tts_model
