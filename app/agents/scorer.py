from __future__ import annotations

import logging
import os

from anthropic import AsyncAnthropic
from pydantic import BaseModel

from app.config import AppConfig
from app.models import RawArticle, ScoredArticle

logger = logging.getLogger(__name__)

MODEL = "claude-haiku-4-5-20251001"


# ---------------------------------------------------------------------------
# Scorer response schema (parsed directly by the SDK)
# ---------------------------------------------------------------------------

class _ArticleScore(BaseModel):
    url: str
    score: float


class _ScoringResult(BaseModel):
    scores: list[_ArticleScore]


# ---------------------------------------------------------------------------
# ScorerAgent
# ---------------------------------------------------------------------------

class ScorerAgent:
    """
    Single Claude call that scores all articles in one batch.
    Uses claude-haiku for speed and cost efficiency.
    """

    def __init__(self) -> None:
        self._client = AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    async def run(self, articles: list[RawArticle], config: AppConfig) -> list[ScoredArticle]:
        if not articles:
            return []

        topics = ", ".join(config.interests.topics) or "general"
        keywords = ", ".join(config.interests.keywords) or "none"

        articles_text = "\n".join(
            f"{i+1}. URL: {a.url}\n   Title: {a.title}\n   Source: {a.source_name}\n   Summary: {a.summary[:300] or '(no summary)'}"
            for i, a in enumerate(articles)
        )

        prompt = f"""Score each article for relevance to the reader's interests. Return a score 0–10 for every article.

Reader interests:
- Topics: {topics}
- Keywords: {keywords}

Scoring guide:
- 9–10: Directly about the reader's topics/keywords
- 6–8: Closely related or adjacent
- 3–5: Tangentially related
- 0–2: Unrelated

Articles:
{articles_text}

Return scores for all {len(articles)} articles using their exact URLs."""

        response = await self._client.messages.parse(
            model=MODEL,
            max_tokens=2048,
            output_format=_ScoringResult,
            messages=[{"role": "user", "content": prompt}],
        )

        score_map: dict[str, float] = {
            s.url: max(0.0, min(10.0, s.score))
            for s in response.parsed_output.scores
        }

        scored: list[ScoredArticle] = []
        for article in articles:
            score = score_map.get(article.url, 0.0)
            scored.append(ScoredArticle(**article.model_dump(), relevance_score=score))

        logger.info(
            "ScorerAgent: scored %d articles (avg %.1f)",
            len(scored),
            sum(a.relevance_score for a in scored) / len(scored),
        )
        return scored
