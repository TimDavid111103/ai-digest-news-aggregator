"""
Quick test: scrape all configured sources and email the titles to the user.
Run with: uv run python test_email.py
"""
import asyncio
from dotenv import load_dotenv

load_dotenv()

from app.config import load_config
from app.services.scraper import ScraperService
from app.email.sender import send_email


async def main() -> None:
    cfg = load_config()
    print("Scraping sources...")
    articles = await ScraperService().run(cfg)
    print(f"  Got {len(articles)} articles")

    # Build a simple plain-text + HTML list of titles
    lines_plain = []
    lines_html = ["<h2>Scrape Test — Article Titles</h2><ul>"]
    for a in articles:
        lines_plain.append(f"[{a.source_name}] {a.title}")
        lines_html.append(f'<li><b>{a.source_name}</b> — <a href="{a.url}">{a.title}</a></li>')
    lines_html.append("</ul>")

    plain = "\n".join(lines_plain)
    html = "\n".join(lines_html)

    print(f"Sending email to {cfg.user.email}...")
    send_email(
        to=cfg.user.email,
        subject="[Test] Scrape Results",
        html=html,
        plain=plain,
    )
    print("Done — check your inbox.")


asyncio.run(main())
