from __future__ import annotations

import logging
import os

from anthropic import AsyncAnthropic

from app.config import AppConfig
from app.models import ScoredArticle, DigestOutput

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"


# ---------------------------------------------------------------------------
# WriterAgent
# ---------------------------------------------------------------------------

class WriterAgent:
    """
    Single Claude call that turns the top scored articles into a formatted
    HTML + plain-text email digest.
    """

    def __init__(self) -> None:
        self._client = AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    async def run(self, articles: list[ScoredArticle], config: AppConfig) -> DigestOutput:
        if not articles:
            return DigestOutput(
                html="<p>No articles found for today's digest.</p>",
                plain="No articles found for today's digest.",
            )

        topics = ", ".join(config.interests.topics)
        articles_block = "\n\n".join(
            f"[{i+1}] {a.title}\n"
            f"Source: {a.source_name} | Score: {a.relevance_score:.1f}/10\n"
            f"URL: {a.url}\n"
            f"Summary: {a.summary[:400] or '(no summary)'}"
            for i, a in enumerate(articles)
        )

        prompt = f"""You are writing a daily AI news digest email for {config.user.name}.

Their interests: {topics}

Today's top articles (ranked by relevance):

{articles_block}

Write the digest as clean HTML suitable for an email body. Requirements:
- A short, punchy intro sentence (1 line)
- Each article as a card/section: title as a hyperlink, source name, and a 2–3 sentence takeaway written for someone interested in {topics}
- End with a simple sign-off line
- No <html>, <head>, or <body> tags — just the inner content
- Use inline styles for basic formatting (max-width 600px, readable font)

After the HTML, write "---PLAIN---" then a plain-text version of the same digest (no HTML tags)."""

        response = await self._client.messages.create(
            model=MODEL,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )

        full_text = response.content[0].text
        if "---PLAIN---" in full_text:
            html_part, plain_part = full_text.split("---PLAIN---", 1)
        else:
            html_part = full_text
            plain_part = _strip_tags(full_text)

        logger.info("WriterAgent: digest generated (%d chars HTML)", len(html_part))
        return DigestOutput(html=html_part.strip(), plain=plain_part.strip())


def _strip_tags(html: str) -> str:
    """Minimal HTML tag stripper for plain-text fallback."""
    import re
    return re.sub(r"<[^>]+>", "", html).strip()
