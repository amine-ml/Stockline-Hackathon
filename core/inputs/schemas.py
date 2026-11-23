"""Models shared by input ingestion and the order extraction module."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DetectedLanguage = Literal["fr", "en", "mixed"]
SourceType = Literal["audio", "text", "image"]


class RawTranscription(BaseModel):
    text: str
    language: str | None = None
    audio_duration_s: float | None = Field(default=None, ge=0)
    confidence_hint: float | None = Field(default=None, ge=0, le=1)
    warnings: list[str] = Field(default_factory=list)


class NormalizedInput(BaseModel):
    message_id: str
    received_at: datetime
    source_type: SourceType
    raw_text: str
    cleaned_text: str
    language: DetectedLanguage
    provider: str
    audio_duration_s: float | None = Field(default=None, ge=0)
    confidence_hint: float | None = Field(default=None, ge=0, le=1)
    warnings: list[str] = Field(default_factory=list)


class BatchInputResult(BaseModel):
    items: list[NormalizedInput]
    combined_transcript: str
    language: DetectedLanguage
    source_message_ids: list[str]
    warnings: list[str] = Field(default_factory=list)
