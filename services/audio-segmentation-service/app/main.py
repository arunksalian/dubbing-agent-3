import logging
import sys
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .routes import router

# Structured JSON logging
class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "request_id"):
            log_data["request_id"] = record.request_id
        if hasattr(record, "segment_id"):
            log_data["segment_id"] = record.segment_id
        if hasattr(record, "processing_time"):
            log_data["processing_time"] = record.processing_time
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_data)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler])

app = FastAPI(
    title="Audio Segmentation Service",
    description="Splits audio files into segments based on SRT timestamps",
    version="1.0.0",
)

app.include_router(router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logging.getLogger(__name__).error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)},
    )
