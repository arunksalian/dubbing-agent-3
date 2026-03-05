import logging
import sys
import json

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .routes import router
from .model_loader import load_whisper, load_translation_model


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        for field in ("request_id", "segment_id", "processing_time", "target_language"):
            if hasattr(record, field):
                log_data[field] = getattr(record, field)
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_data)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler])


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Pre-load models at startup to avoid cold start latency on first request
    logger = logging.getLogger(__name__)
    logger.info("Pre-loading Whisper model...")
    load_whisper()
    logger.info("Pre-loading IndicTrans2 model...")
    load_translation_model()
    logger.info("All models loaded. Service ready.")
    yield


app = FastAPI(
    title="Speech Translation Service",
    description="Transcribes English audio and translates to Indian languages using Whisper + IndicTrans2",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logging.getLogger(__name__).error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)},
    )
