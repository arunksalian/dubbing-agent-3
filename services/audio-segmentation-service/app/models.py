from pydantic import BaseModel, field_validator
from typing import List
import re


class SegmentInfo(BaseModel):
    id: int
    start: str
    end: str
    file: str


class SegmentationResponse(BaseModel):
    segments: List[SegmentInfo]
    request_id: str
    processing_time: float
    total_segments: int


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
