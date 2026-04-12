from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator


# ---------------------------------------------------------------------------
# Source models
# ---------------------------------------------------------------------------

class RssSource(BaseModel):
    name: str
    url: str
    max_items: int = 20


class YouTubeSource(BaseModel):
    name: str
    channel_id: str
    max_videos: int = 5


class WebsiteSource(BaseModel):
    name: str
    url: str
    max_items: int = 10


class Sources(BaseModel):
    rss: list[RssSource] = []
    youtube: list[YouTubeSource] = []
    websites: list[WebsiteSource] = []

    @field_validator("rss", "youtube", "websites", mode="before")
    @classmethod
    def coerce_none(cls, v: object) -> object:
        return v or []


# ---------------------------------------------------------------------------
# Top-level config models
# ---------------------------------------------------------------------------

class UserConfig(BaseModel):
    name: str
    email: str


class Interests(BaseModel):
    topics: list[str] = []
    keywords: list[str] = []


class DigestConfig(BaseModel):
    schedule_cron: str = "0 7 * * *"
    max_articles: int = 10
    min_score: float = 5.0
    subject: str = "Your Daily AI Digest"


class AgentsConfig(BaseModel):
    scorer_model: str = "claude-haiku-4-5-20251001"
    writer_model: str = "claude-haiku-4-5-20251001"


class AppConfig(BaseModel):
    user: UserConfig
    interests: Interests
    sources: Sources
    digest: DigestConfig
    agents: AgentsConfig = AgentsConfig()


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).parent.parent

def load_config(path: str | Path | None = None) -> AppConfig:
    if path is None:
        local = _PROJECT_ROOT / "config/preferences.yaml"
        path = local if local.exists() else _PROJECT_ROOT / "config/preferences.example.yaml"
    with open(path) as f:
        data = yaml.safe_load(f)

    # Allow env vars to override user fields — required on Render where preferences.yaml
    # is gitignored and the fallback example file has placeholder values.
    if email := os.environ.get("DIGEST_TO_EMAIL"):
        data.setdefault("user", {})["email"] = email
    if name := os.environ.get("DIGEST_USER_NAME"):
        data.setdefault("user", {})["name"] = name

    return AppConfig.model_validate(data)
