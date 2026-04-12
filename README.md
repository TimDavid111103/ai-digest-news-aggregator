# AI Digest News Aggregator

A personal AI-powered news aggregator that polls RSS feeds, YouTube channels, and websites daily, scores articles against your interests using Claude, and emails you a curated digest.

---

## What It Does

1. **Scrapes** configured RSS/Atom feeds, YouTube channels (with transcripts), and arbitrary websites
2. **Scores** each article 0–10 against your interests using Claude
3. **Writes** a formatted HTML digest of the top articles using Claude
4. **Emails** the digest to you daily via Gmail SMTP
5. **Persists** all articles and digests to PostgreSQL for deduplication and history

---

## Tech Stack

| Layer | Choice |
|---|---|
| Language | Python 3.12 |
| Backend | FastAPI |
| AI | Claude API (`anthropic` SDK) |
| Database | PostgreSQL (Docker locally, Render managed in prod) |
| ORM | SQLAlchemy 2.x async + Alembic |
| RSS parsing | `feedparser` |
| Web scraping | `httpx` + `BeautifulSoup4` |
| YouTube | `youtube-transcript-api` |
| Scheduling | APScheduler |
| Email | `smtplib` (stdlib) — Gmail app password |
| Config | YAML (`pyyaml`) + Pydantic v2 |
| Deployment | Render (web service + managed Postgres) |

---

## Project Structure

```
ai-digest-news-aggregator/
├── app/
│   ├── agents/
│   │   ├── orchestrator.py     # Coordinates the full pipeline
│   │   ├── scorer.py           # Claude: relevance scoring per article (0–10)
│   │   └── writer.py           # Claude: generates final digest HTML
│   ├── services/
│   │   └── scraper.py          # RSS, YouTube, and website scraping
│   ├── api/
│   │   ├── main.py             # FastAPI app factory + lifespan
│   │   └── routes.py           # /health, /trigger, /digests
│   ├── db/
│   │   ├── models.py           # SQLAlchemy models (Article, Digest, DigestArticle)
│   │   ├── session.py          # Async engine + session factory
│   │   └── migrations/         # Alembic migration files
│   ├── email/
│   │   └── sender.py           # Gmail SMTP sender
│   ├── scheduler/
│   │   └── jobs.py             # APScheduler daily cron job
│   └── config.py               # Pydantic config models + YAML loader
├── config/
│   ├── preferences.example.yaml  # Committed template — copy to preferences.yaml
│   └── preferences.yaml          # Your personal config — gitignored
├── docker/
│   └── docker-compose.yml        # PostgreSQL + optional pgAdmin
├── Dockerfile                    # Render deployment
├── render.yaml                   # Render infrastructure-as-code
├── pyproject.toml
└── plan.md                       # Full architecture & implementation notes
```

---

## Multi-Agent Architecture

```
Orchestrator
    │
    ├── ScraperAgent    → RSS / YouTube / Website → list[RawArticle]
    │
    ├── ScorerAgent     → Claude: scores each article 0–10 against interests
    │
    └── WriterAgent     → Claude: takes top-N articles, writes digest HTML
```

All data flowing between stages is typed with Pydantic models (`RawArticle`, `ScoredArticle`, `DigestOutput`).

---

## Setup

### 1. Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) package manager
- Docker (for local Postgres)

### 2. Install dependencies

```bash
uv sync
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env — fill in DATABASE_URL, ANTHROPIC_API_KEY, GMAIL_ADDRESS, GMAIL_APP_PASSWORD
```

### 4. Configure your preferences

```bash
cp config/preferences.example.yaml config/preferences.yaml
# Edit config/preferences.yaml — add your name, email, interests, and sources
```

### 5. Start Postgres

```bash
docker compose -f docker/docker-compose.yml up -d
```

### 6. Run migrations

```bash
uv run alembic upgrade head
```

### 7. Start the server

```bash
uv run uvicorn app.api.main:app --reload
```

---

## Configuration (`config/preferences.yaml`)

```yaml
user:
  name: Tim
  email: you@gmail.com     # Where the digest is sent

interests:
  topics:
    - artificial intelligence
    - software engineering
    - startups
  keywords:
    - LLM
    - Claude
    - Python

sources:
  rss:
    - name: Hacker News
      url: https://hnrss.org/frontpage
      max_items: 30
  youtube:
    - name: Channel Name
      channel_id: UCxxxxxxxxxxxxxxxxxxxxxxxxx
      max_videos: 3
  websites:
    - name: Paul Graham Essays
      url: https://paulgraham.com/articles.html

digest:
  schedule_cron: "0 7 * * *"   # 7am UTC daily
  max_articles: 10
  min_score: 5.0                # Only articles scoring >= 5/10 are included
  subject: "Your Daily AI Digest"
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/trigger` | Manually run the digest pipeline |
| `GET` | `/digests` | List past digests |
| `GET` | `/digests/{id}` | Fetch a specific digest's HTML |

---

## Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | Postgres connection string (e.g. `postgresql+asyncpg://...`) |
| `ANTHROPIC_API_KEY` | Claude API key — get one at console.anthropic.com |
| `GMAIL_ADDRESS` | Your Gmail address |
| `GMAIL_APP_PASSWORD` | Gmail app password (not your account password) |

To generate a Gmail app password: Google Account → Security → 2-Step Verification → App passwords.

---

## Deployment (Render)

The `render.yaml` at the project root defines a web service and a managed Postgres database. To deploy:

1. Push to GitHub
2. Connect the repo in the Render dashboard
3. Set the four env vars above under Environment in Render
4. Render auto-deploys on every push to `main`

---

## Implementation Status

| Step | Component | Status |
|---|---|---|
| 1 | Scaffold (pyproject.toml, dirs, .env.example) | Done |
| 2 | Docker Compose (Postgres) | Done |
| 3 | Database models + Alembic setup | Stub |
| 4 | Config loader (`app/config.py`) | Done |
| 5 | ScraperAgent (`app/services/scraper.py`) | Done |
| 6 | ScorerAgent — Claude scoring | Stub |
| 7 | WriterAgent — Claude digest HTML | Stub |
| 8 | EmailSender — Gmail SMTP | Stub |
| 9 | Orchestrator — pipeline wiring | Stub |
| 10 | Scheduler — APScheduler cron | Stub |
| 11 | FastAPI app + routes | Stub |
| 12 | Dockerfile + render.yaml | Done |
| 13 | End-to-end test | Pending |
