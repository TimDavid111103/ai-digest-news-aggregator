from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urljoin, urlparse

import feedparser
import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, HttpUrl

from app.config import AppConfig, RssSource, WebsiteSource, YouTubeSource

logger = logging.getLogger(__name__)

YOUTUBE_RSS_BASE = "https://www.youtube.com/feeds/videos.xml?channel_id="


# ---------------------------------------------------------------------------
# Data model that flows through the pipeline
# ---------------------------------------------------------------------------

class RawArticle(BaseModel):
    url: str
    title: str
    summary: str            # plain text — article excerpt or video transcript
    source_name: str
    content_type: Literal["article", "video"]
    published_at: datetime | None = None


# ---------------------------------------------------------------------------
# RSS Scraper
# ---------------------------------------------------------------------------

class RssScraper:
    """Fetches any RSS or Atom feed via feedparser."""

    async def fetch(self, source: RssSource) -> list[RawArticle]:
        loop = asyncio.get_running_loop()
        feed = await loop.run_in_executor(None, feedparser.parse, source.url)

        if feed.bozo and not feed.entries:
            logger.warning("RSS parse error for '%s' (%s): %s", source.name, source.url, feed.bozo_exception)
            return []

        articles: list[RawArticle] = []
        for entry in feed.entries[: source.max_items]:
            url = entry.get("link", "")
            if not url:
                continue
            articles.append(
                RawArticle(
                    url=url,
                    title=entry.get("title", "Untitled"),
                    summary=_extract_text(entry),
                    source_name=source.name,
                    content_type="article",
                    published_at=_parse_date(entry),
                )
            )

        logger.debug("RSS '%s': fetched %d articles", source.name, len(articles))
        return articles


# ---------------------------------------------------------------------------
# YouTube Scraper
# ---------------------------------------------------------------------------

class YouTubeScraper:
    """
    Fetches recent videos from a YouTube channel via its public RSS feed,
    then retrieves transcripts using youtube-transcript-api.

    The channel RSS feed URL format:
      https://www.youtube.com/feeds/videos.xml?channel_id=<CHANNEL_ID>

    To find a channel's ID: open the channel page, view-source, search for
    "channelId" — it looks like UCxxxxxxxxxxxxxxxxxxxxxx.
    """

    async def fetch(self, source: YouTubeSource) -> list[RawArticle]:
        feed_url = f"{YOUTUBE_RSS_BASE}{source.channel_id}"
        loop = asyncio.get_running_loop()
        feed = await loop.run_in_executor(None, feedparser.parse, feed_url)

        if not feed.entries:
            logger.warning("No videos found for YouTube channel '%s' (id: %s)", source.name, source.channel_id)
            return []

        # Fetch transcripts concurrently for the requested number of videos
        async with asyncio.TaskGroup() as tg:
            tasks = [
                tg.create_task(self._build_article(entry, source.name))
                for entry in feed.entries[: source.max_videos]
            ]

        articles = [t.result() for t in tasks if t.result() is not None]
        logger.debug("YouTube '%s': fetched %d videos", source.name, len(articles))
        return articles

    async def _build_article(self, entry: feedparser.FeedParserDict, source_name: str) -> RawArticle | None:
        video_id = entry.get("yt_videoid", "")
        url = entry.get("link", "")
        if not url:
            return None

        transcript = await self._get_transcript(video_id) if video_id else ""

        return RawArticle(
            url=url,
            title=entry.get("title", "Untitled"),
            summary=transcript or entry.get("summary", ""),
            source_name=source_name,
            content_type="video",
            published_at=_parse_date(entry),
        )

    async def _get_transcript(self, video_id: str) -> str:
        loop = asyncio.get_running_loop()
        try:
            from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
            chunks = await loop.run_in_executor(
                None, YouTubeTranscriptApi.get_transcript, video_id
            )
            return " ".join(c["text"] for c in chunks)
        except Exception as exc:
            logger.debug("No transcript for video %s: %s", video_id, exc)
            return ""


# ---------------------------------------------------------------------------
# Website Scraper
# ---------------------------------------------------------------------------

class WebScraper:
    """
    Scrapes arbitrary websites.

    Strategy:
    1. Fetch the page HTML.
    2. Look for a linked RSS/Atom feed in <link rel="alternate"> tags.
       If found, delegate to RssScraper — this handles most modern sites.
    3. Fall back to extracting article links directly from the HTML using
       BeautifulSoup (<article> tags, then prominent <a> links).
    """

    async def fetch(self, source: WebsiteSource) -> list[RawArticle]:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
            try:
                response = await client.get(
                    source.url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; DigestBot/1.0)"},
                )
                response.raise_for_status()
            except Exception as exc:
                logger.warning("Failed to fetch '%s' (%s): %s", source.name, source.url, exc)
                return []

        soup = BeautifulSoup(response.text, "html.parser")

        rss_url = _discover_rss(soup, source.url)
        if rss_url:
            logger.debug("Auto-discovered RSS for '%s': %s", source.name, rss_url)
            rss_source = RssSource(name=source.name, url=rss_url, max_items=source.max_items)
            return await RssScraper().fetch(rss_source)

        logger.debug("No RSS found for '%s', falling back to HTML scraping", source.name)
        return _scrape_article_links(soup, source)


# ---------------------------------------------------------------------------
# ScraperAgent — coordinates all scrapers
# ---------------------------------------------------------------------------

class ScraperAgent:
    """
    Runs all configured scrapers concurrently and returns a deduplicated
    list of RawArticle objects ready for scoring.
    """

    def __init__(self) -> None:
        self._rss = RssScraper()
        self._yt = YouTubeScraper()
        self._web = WebScraper()

    async def run(self, config: AppConfig) -> list[RawArticle]:
        async with asyncio.TaskGroup() as tg:
            rss_tasks = [tg.create_task(self._rss.fetch(s)) for s in config.sources.rss]
            yt_tasks  = [tg.create_task(self._yt.fetch(s))  for s in config.sources.youtube]
            web_tasks = [tg.create_task(self._web.fetch(s)) for s in config.sources.websites]

        articles: list[RawArticle] = []
        for task in rss_tasks + yt_tasks + web_tasks:
            articles.extend(task.result())

        # Deduplicate by URL
        seen: set[str] = set()
        unique: list[RawArticle] = []
        for article in articles:
            if article.url and article.url not in seen:
                seen.add(article.url)
                unique.append(article)

        logger.info("ScraperAgent: collected %d unique items from %d sources",
                    len(unique),
                    len(config.sources.rss) + len(config.sources.youtube) + len(config.sources.websites))
        return unique


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extract_text(entry: feedparser.FeedParserDict) -> str:
    """Return plain-text summary from a feed entry, stripping HTML tags."""
    raw = ""
    if "content" in entry:
        raw = entry.content[0].get("value", "")
    elif "summary" in entry:
        raw = entry.summary

    if raw:
        text = BeautifulSoup(raw, "html.parser").get_text(separator=" ", strip=True)
        return text[:2000]   # cap at 2 000 chars — enough context for scoring
    return ""


def _parse_date(entry: feedparser.FeedParserDict) -> datetime | None:
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if struct:
        try:
            return datetime(*struct[:6], tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def _discover_rss(soup: BeautifulSoup, base_url: str) -> str | None:
    """Look for <link rel="alternate" type="application/rss+xml"> in <head>."""
    for tag in soup.find_all("link", rel="alternate"):
        link_type = tag.get("type", "")
        if "rss" in link_type or "atom" in link_type:
            href = tag.get("href", "")
            if href:
                return urljoin(base_url, href)
    return None


def _scrape_article_links(soup: BeautifulSoup, source: WebsiteSource) -> list[RawArticle]:
    """
    Best-effort HTML scraping fallback.
    Prefers <article> tags; falls back to scanning all <a> links on the page
    and keeping those that look like article links (same domain, meaningful title).
    """
    base_netloc = urlparse(source.url).netloc
    base_scheme = urlparse(source.url).scheme

    articles: list[RawArticle] = []
    seen_urls: set[str] = set()

    # Try <article> elements first (semantic HTML)
    article_tags = soup.find_all("article")
    candidates = article_tags if article_tags else soup.find_all("a", href=True)

    for tag in candidates:
        if tag.name == "article":
            link_tag = tag.find("a", href=True)
            title_tag = tag.find(["h1", "h2", "h3"])
        else:
            link_tag = tag
            title_tag = tag

        if not link_tag:
            continue

        href = link_tag.get("href", "")
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue

        # Resolve relative URLs
        if href.startswith("//"):
            url = f"{base_scheme}:{href}"
        elif href.startswith("/"):
            url = f"{base_scheme}://{base_netloc}{href}"
        elif not href.startswith("http"):
            url = urljoin(source.url, href)
        else:
            url = href

        # Only keep links on the same domain
        if urlparse(url).netloc != base_netloc:
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)

        title = title_tag.get_text(strip=True) if title_tag else link_tag.get_text(strip=True)
        if not title or len(title) < 10:
            continue

        articles.append(
            RawArticle(
                url=url,
                title=title,
                summary="",
                source_name=source.name,
                content_type="article",
            )
        )
        if len(articles) >= source.max_items:
            break

    return articles


if __name__ == "__main__":
    import nest_asyncio
    from app.config import load_config

    nest_asyncio.apply()

    async def _main() -> None:
        cfg = load_config()
        agent = ScraperAgent()
        articles = await agent.run(cfg)
        for a in articles:
            print(f"[{a.content_type:<7}] {a.source_name:<20} {a.title[:60]}")
        print(f"\n{len(articles)} items total")

    asyncio.run(_main())
