from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RawArticle(BaseModel):
    url: str
    title: str
    summary: str            # plain text — article excerpt or video transcript
    source_name: str
    content_type: Literal["article", "video"]
    published_at: datetime | None = None


class ScoredArticle(RawArticle):
    relevance_score: float  # 0–10


class DigestOutput(BaseModel):
    html: str
    plain: str
