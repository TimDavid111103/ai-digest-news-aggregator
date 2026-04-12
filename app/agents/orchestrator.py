from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import AppConfig, load_config
from app.models import DigestOutput, RawArticle
from app.services.scraper import ScraperService
from app.agents.scorer import ScorerAgent
from app.agents.writer import WriterAgent
from app.email.sender import send_email
from app.db.session import AsyncSessionLocal
from app.db.models import Article

logger = logging.getLogger(__name__)

_db_available = AsyncSessionLocal is not None


async def run_pipeline(config: AppConfig | None = None) -> DigestOutput:
    """
    Full digest pipeline:
      ScraperService → (dedup if DB available) → ScorerAgent → filter → WriterAgent → EmailSender → (save if DB available)

    DATABASE_URL is optional. If not set, deduplication and persistence are skipped.
    """
    if config is None:
        config = load_config()

    # 1. Scrape
    logger.info("Pipeline: starting scrape")
    articles = await ScraperService().run(config)
    logger.info("Pipeline: scraped %d articles", len(articles))

    # 2. Deduplicate against DB (skipped if DB unavailable)
    if _db_available:
        new_articles = await _filter_seen(articles)
        logger.info(
            "Pipeline: %d new articles after deduplication (%d already seen)",
            len(new_articles),
            len(articles) - len(new_articles),
        )
        if not new_articles:
            logger.info("Pipeline: no new articles, skipping digest")
            return DigestOutput(html="<p>No new articles today.</p>", plain="No new articles today.")
    else:
        logger.info("Pipeline: DB unavailable, skipping deduplication")
        new_articles = articles

    # 3. Score
    logger.info("Pipeline: scoring %d articles", len(new_articles))
    scored = await ScorerAgent().run(new_articles, config)

    # 4. Filter — keep articles above min_score, take top max_articles
    filtered = sorted(
        [a for a in scored if a.relevance_score >= config.digest.min_score],
        key=lambda a: a.relevance_score,
        reverse=True,
    )[: config.digest.max_articles]

    logger.info(
        "Pipeline: %d articles passed score threshold (%.1f), using top %d",
        len([a for a in scored if a.relevance_score >= config.digest.min_score]),
        config.digest.min_score,
        len(filtered),
    )

    # 5. Write digest
    logger.info("Pipeline: generating digest")
    digest = await WriterAgent().run(filtered, config)

    # 6. Send email
    logger.info("Pipeline: sending email to %s", config.user.email)
    send_email(
        to=config.user.email,
        subject=config.digest.subject,
        html=digest.html,
        plain=digest.plain,
    )

    # 7. Persist scored articles (skipped if DB unavailable)
    if _db_available:
        await _save_articles(scored)
        logger.info("Pipeline: saved %d articles to DB", len(scored))

    logger.info("Pipeline: complete")
    return digest


async def _filter_seen(articles: list[RawArticle]) -> list[RawArticle]:
    """Return only articles whose URLs are not already in the DB."""
    urls = [a.url for a in articles]
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Article.url).where(Article.url.in_(urls))
        )
        seen = {row[0] for row in result}
    return [a for a in articles if a.url not in seen]


async def _save_articles(scored) -> None:
    """Insert scored articles, ignoring any URL conflicts (safe to call multiple times)."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        for article in scored:
            stmt = (
                insert(Article)
                .values(
                    id=uuid.uuid4(),
                    url=article.url,
                    title=article.title,
                    source_name=article.source_name,
                    content_type=article.content_type,
                    published_at=article.published_at,
                    fetched_at=now,
                    relevance_score=article.relevance_score,
                )
                .on_conflict_do_nothing(index_elements=["url"])
            )
            await session.execute(stmt)
        await session.commit()
