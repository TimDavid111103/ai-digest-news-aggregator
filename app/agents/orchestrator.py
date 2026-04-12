from __future__ import annotations

import logging

from app.config import AppConfig, load_config
from app.models import DigestOutput
from app.services.scraper import ScraperService
from app.agents.scorer import ScorerAgent
from app.agents.writer import WriterAgent
from app.email.sender import send_email

logger = logging.getLogger(__name__)


async def run_pipeline(config: AppConfig | None = None) -> DigestOutput:
    """
    Full digest pipeline:
      ScraperService → ScorerAgent → filter → WriterAgent → EmailSender

    Returns the DigestOutput so callers (e.g. /trigger route) can inspect it.
    """
    if config is None:
        config = load_config()

    # 1. Scrape
    logger.info("Pipeline: starting scrape")
    articles = await ScraperService().run(config)
    logger.info("Pipeline: scraped %d articles", len(articles))

    # 2. Score
    logger.info("Pipeline: scoring articles")
    scored = await ScorerAgent().run(articles, config)

    # 3. Filter — keep articles above min_score, take top max_articles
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

    # 4. Write digest
    logger.info("Pipeline: generating digest")
    digest = await WriterAgent().run(filtered, config)

    # 5. Send email
    logger.info("Pipeline: sending email to %s", config.user.email)
    send_email(
        to=config.user.email,
        subject=config.digest.subject,
        html=digest.html,
        plain=digest.plain,
    )
    logger.info("Pipeline: complete")

    return digest
