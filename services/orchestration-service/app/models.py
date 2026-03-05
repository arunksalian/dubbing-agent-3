from pydantic import BaseModel
from typing import List, Optional
from enum import Enum


class JobStatus(str, Enum):
    PENDING = "pending"
    SEGMENTING = "segmenting"
    PROCESSING = "processing"
    ASSEMBLING = "assembling"
    COMPLETED = "completed"
    FAILED = "failed"


class SegmentResult(BaseModel):
    segment_id: int
    start: str
    end: str
    original_text: str
    translated_text: str
    synthesized_audio: str
    status: str = "completed"


class DubJobResponse(BaseModel):
    job_id: str
    status: JobStatus
    output_audio: Optional[str] = None
    total_segments: int = 0
    completed_segments: int = 0
    failed_segments: int = 0
    target_language: str
    processing_time: Optional[float] = None
    error: Optional[str] = None


class DubStatus(BaseModel):
    job_id: str
    status: JobStatus
    output_audio: Optional[str] = None
    total_segments: int
    completed_segments: int
    failed_segments: int
    target_language: str
    processing_time: Optional[float] = None
    error: Optional[str] = None
