# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Dev Commands

```bash
uv sync                                                        # install dependencies
docker compose -f docker/docker-compose.yml up -d             # start local Postgres (optional)
uv run alembic upgrade head                                    # run DB migrations (if using Postgres)
uv run python run_digest.py                                    # run full pipeline once
```

## Architecture

This is a personal AI news digest pipeline. Every day it scrapes configured sources, scores articles with Claude, generates an HTML digest with Claude, and emails it via Gmail SMTP.

**Pipeline flow (orchestrator-driven):**
```
ScraperService → ScorerAgent → WriterAgent → EmailSender
```
All inter-stage data is typed with Pydantic models: `RawArticle` → `ScoredArticle` → `DigestOutput`.

**Key separation:**
- `app/services/` — pure I/O, no AI (scraping)
- `app/agents/` — Claude API calls only (scoring, writing, orchestration)
- `app/models.py` — all shared Pydantic pipeline models
- `app/config.py` — single source of truth; reads `config/preferences.yaml` into `AppConfig`

**Config system:** User preferences live in `config/preferences.yaml` (gitignored). The example template is `config/preferences.example.yaml`. `load_config()` in `app/config.py` falls back to the example if the real file doesn't exist, then overrides `user.email` from `GMAIL_ADDRESS` env var if set (used on Render).

**Scraper (`app/services/scraper.py`):** `ScraperService.run(config)` fans out concurrently across three scraper types: `RssScraper` (feedparser), `YouTubeScraper` (channel RSS feed + youtube-transcript-api), `WebScraper` (auto-discovers RSS from `<link>` tags, falls back to HTML link extraction). Results are deduplicated by URL before returning.

**Email (`app/email/sender.py`):** `send_email(to, subject, html, plain)` — reads `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD` from env, sends via `smtplib.SMTP_SSL` on port 465. Recipient address comes from `config.user.email`.

**Database (optional):** `DATABASE_URL` is optional. If set, the orchestrator deduplicates scraped URLs against the `articles` table and saves scored articles after each run. If absent, dedup is skipped and the pipeline runs without persistence.

**Scheduler (`app/scheduler/jobs.py`):** APScheduler `AsyncIOScheduler` for running a persistent local process. On Render, scheduling is handled by the cron job service — `run_digest.py` is the entry point.

## Environment

Credentials live in `.env` (gitignored). Required: `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`. Optional: `DATABASE_URL` (enables deduplication). `python-dotenv` loads them automatically — call `load_dotenv()` at the top of any standalone script.

## Implementation Status

Fully implemented: config loader, scraper service, scorer agent, writer agent, orchestrator, email sender, DB models/session, Alembic migrations, scheduler, `run_digest.py`, Render cron deploy.

## Documentation

**Keep this file up to date as the code changes.** After any of the following, update the relevant section above:
- A stub is implemented → move it to "Fully implemented"
- A new module or script is added → add it to the architecture section
- The pipeline flow changes → update the flow diagram
- A new env var is required → add it to the Environment section
