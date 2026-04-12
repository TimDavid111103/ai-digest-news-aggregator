# AI News Digest

A personal AI assistant that reads the internet for you. Every morning it scans your favourite news sites, YouTube channels, and blogs, picks out the articles most relevant to your interests, and emails you a clean, readable summary — written by AI, delivered to your inbox.

---

## What It Does

Every day at 7am:

1. **Reads** your configured sources — RSS feeds, YouTube channels, websites
2. **Scores** each article against your interests using Claude AI (0–10 relevance)
3. **Writes** a digest of the top articles — summaries written in plain English
4. **Emails** it to you

You wake up to one email with everything worth reading. No doom-scrolling required.

---

## What You Can Configure

Everything lives in one file: `config/preferences.yaml`

```yaml
user:
  name: Tim
  email: you@gmail.com        # Where the digest is delivered

interests:
  topics:
    - artificial intelligence
    - software engineering
    - startups
  keywords:
    - LLM
    - Python

sources:
  rss:
    - name: Hacker News
      url: https://hnrss.org/frontpage
  youtube:
    - name: Fireship
      channel_id: UCsBjURrPoezykLs9EqgamOA
  websites:
    - name: Anthropic Engineering
      url: https://www.anthropic.com/engineering

digest:
  schedule_cron: "0 7 * * *"  # 7am UTC daily
  max_articles: 10             # Max articles per digest
  min_score: 5.0               # Only include articles scoring >= 5/10
  subject: "Your Daily AI Digest"

agents:
  scorer_model: claude-haiku-4-5-20251001
  writer_model: claude-haiku-4-5-20251001
```

Add as many sources as you like. The AI figures out what's relevant.

---

## Quick Start (Local)

**1. Install dependencies**
```bash
uv sync
```

**2. Set up credentials**
```bash
cp .env.example .env
# Fill in: ANTHROPIC_API_KEY, GMAIL_ADDRESS, GMAIL_APP_PASSWORD
```

To get a Gmail app password: Google Account → Security → 2-Step Verification → App passwords.

**3. Set up your preferences**
```bash
cp config/preferences.example.yaml config/preferences.yaml
# Edit with your name, email, interests, and sources
```

**4. Run it once**
```bash
uv run python run_digest.py
```

Check your inbox. That's it.

---

## Running with a Local Database (optional)

A local Postgres database enables deduplication — the same article won't appear in two digests. Without it, the pipeline works fine, just without that check.

```bash
docker compose -f docker/docker-compose.yml up -d
uv run alembic upgrade head
uv run python run_digest.py
```

---

## Deploying to Render (runs automatically every day)

Render's free cron job service runs the digest on a schedule without any machine staying on.

**Cost: ~$0.41/year** (billed per minute of runtime at $0.00016/min).

### Steps

1. Push this repo to GitHub
2. Go to [render.com](https://render.com) → **New +** → **Cron Job**
3. Connect your GitHub repo
4. Configure:
   - **Runtime:** Python 3
   - **Schedule:** `0 7 * * *`
   - **Build Command:** `pip install uv && uv sync --frozen`
   - **Start Command:** `uv run python run_digest.py`
5. Add environment variables:

   | Key | Value |
   |---|---|
   | `ANTHROPIC_API_KEY` | Your Claude API key |
   | `GMAIL_ADDRESS` | Your Gmail address |
   | `GMAIL_APP_PASSWORD` | Your Gmail app password |

6. Click **Create Cron Job**
7. Hit **Trigger Run** to test it

Done. It fires every morning at 7am UTC.

---

---

## Technical Documentation

### Architecture

The pipeline is orchestrator-driven. Each stage produces a typed Pydantic model consumed by the next.

```
ScraperService → ScorerAgent → WriterAgent → EmailSender
  RawArticle  →  ScoredArticle  →  DigestOutput  →  email
```

Deduplication against a Postgres database is optional — the pipeline runs cleanly without `DATABASE_URL` set, skipping dedup and persistence.

### Tech Stack

| Layer | Tool | Purpose |
|---|---|---|
| Language | Python 3.12 | |
| AI | Anthropic SDK (Claude) | Scoring and digest writing |
| Scraping | `feedparser`, `httpx`, `BeautifulSoup4` | RSS, website, YouTube |
| YouTube | `youtube-transcript-api` | Fetches video transcripts |
| Database | PostgreSQL + SQLAlchemy 2.x async | Optional article deduplication |
| Migrations | Alembic | DB schema management |
| Scheduling | APScheduler | Local persistent scheduler |
| Email | `smtplib` (stdlib) | Gmail SMTP via app password |
| Config | PyYAML + Pydantic v2 | `preferences.yaml` → `AppConfig` |
| Deployment | Render cron job | Free hosted scheduling |

### Project Structure

```
app/
├── agents/
│   ├── orchestrator.py   # Wires the full pipeline
│   ├── scorer.py         # Claude: scores articles 0–10
│   └── writer.py         # Claude: writes digest HTML + plain text
├── services/
│   └── scraper.py        # ScraperService: RSS, YouTube, website scrapers
├── db/
│   ├── models.py         # SQLAlchemy Article model
│   ├── session.py        # Async engine + session factory (optional)
│   └── migrations/       # Alembic migrations
├── email/
│   └── sender.py         # Gmail SMTP sender
├── scheduler/
│   └── jobs.py           # APScheduler entry point (local persistent mode)
├── models.py             # Shared Pydantic models: RawArticle, ScoredArticle, DigestOutput
└── config.py             # AppConfig loader

config/
├── preferences.yaml          # Your personal config — gitignored
└── preferences.example.yaml  # Committed template

run_digest.py             # Run the full pipeline once (used by Render cron)
```

### Key Design Decisions

**Services vs Agents:** `app/services/` contains pure I/O with no AI. `app/agents/` contains only Claude API calls. This keeps AI costs visible and makes each layer independently testable.

**Centralised models:** All pipeline data types (`RawArticle`, `ScoredArticle`, `DigestOutput`) live in `app/models.py`. Private SDK schemas (`_ScoringResult`) stay in the agent that uses them.

**Optional database:** `DATABASE_URL` is read with `os.environ.get()`. If absent, the orchestrator skips dedup and persistence entirely. The pipeline runs the same either way.

**Config as the single source of truth:** Everything user-configurable — sources, interests, schedule, model names — lives in `preferences.yaml`. No magic constants in code.

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Claude API key |
| `GMAIL_ADDRESS` | Yes | Gmail account used to send (and receive) the digest |
| `GMAIL_APP_PASSWORD` | Yes | Gmail app password — not your account password |
| `DATABASE_URL` | No | Postgres connection string — enables deduplication |
