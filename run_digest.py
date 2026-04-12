"""
Run the full digest pipeline once:
  ScraperService → ScorerAgent → WriterAgent → EmailSender

Usage:
    uv run python run_digest.py
"""
import asyncio
import logging

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)

from app.agents.orchestrator import run_pipeline


async def main() -> None:
    digest = await run_pipeline()
    print(f"\nDone — digest sent ({len(digest.html)} chars HTML).")


asyncio.run(main())
