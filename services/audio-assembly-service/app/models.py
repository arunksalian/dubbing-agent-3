from pydantic import BaseModel
from typing import List, Optional


class MergeRequest(BaseModel):
    segments: List[str]          # Ordered list of absolute WAV file paths
    output_filename: Optional[str] = None  # Optional output filename stem
    job_id: Optional[str] = None


class MergeResponse(BaseModel):
    output_audio: str    # Absolute path to merged WAV
    total_segments: int
    job_id: Optional[str] = None
    request_id: str
    processing_time: float


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
