# AI Digest News Aggregator — Implementation Plan

## Context
Building a personal AI-powered news aggregator from scratch. The tool polls RSS/Atom feeds daily, scores articles against user-defined interests using Claude, generates a personalized digest, and emails it via Gmail SMTP. The backend is a FastAPI service hosted on Render, with PostgreSQL (Docker) for persistence. A multi-agent system (orchestrator + specialists) handles the content pipeline.

---

## Tech Stack

| Layer | Choice | Reason |
|---|---|---|
| Language | Python 3.12 | Already set in `.python-version` |
| Backend | FastAPI | Async, easy Render deploy, great for background tasks |
| AI | Claude API (`anthropic` SDK) | All agents powered by Claude |
| Database | PostgreSQL | Structured storage for articles, digests |
| Local infra | Docker Compose | Runs Postgres locally |
| ORM | SQLAlchemy 2.x + Alembic | Migrations, async support |
| RSS parsing | `feedparser` | De-facto standard Python RSS library |
| Scheduling | APScheduler | In-process cron, simple Render deploy |
| Email | `smtplib` (stdlib) | Gmail app password, no extra service |
| Validation | Pydantic v2 | Data models for all pipeline objects (`RawArticle`, scored articles, digest output) and config parsing |
| Config | YAML (`pyyaml`) | User preferences file |
| Deployment | Render (web service + managed Postgres) | Hosted backend requirement |

---

## Project Structure

```
ai-digest-news-aggregator/
├── app/
│   ├── agents/                 # Claude-powered agents only
│   │   ├── orchestrator.py     # Coordinates the full pipeline
│   │   ├── scorer.py           # Claude: relevance scoring per article
│   │   └── writer.py           # Claude: generates final digest HTML/text
│   ├── services/               # Pure I/O services (no AI)
│   │   └── scraper.py          # RSS, YouTube, and website scraping
│   ├── api/
│   │   ├── main.py             # FastAPI app factory + lifespan
│   │   └── routes.py           # /health, /trigger, /digests
│   ├── db/
│   │   ├── models.py           # SQLAlchemy models
│   │   ├── session.py          # DB engine + session factory
│   │   └── migrations/         # Alembic migration files
│   ├── email/
│   │   └── sender.py           # SMTP send via Gmail app password
│   └── scheduler/
│       └── jobs.py             # APScheduler daily job setup
├── config/
│   ├── preferences.example.yaml # Committed template (no personal info)
│   └── preferences.yaml        # Your real config — gitignored
├── docker/
│   └── docker-compose.yml      # Postgres + optional pgAdmin
├── Dockerfile                  # For Render deployment
├── render.yaml                 # Render infrastructure-as-code
├── pyproject.toml              # Dependencies
└── plan.md                     # This file
```

---

## Multi-Agent Architecture

### Agent Roles

```
Orchestrator
    │
    ├── ScraperService    → Fetches RSS/YouTube/websites, returns list[RawArticle] (Pydantic)
    │
    ├── ScorerAgent       → Claude call: scores each article 0–10 against user interests
    │
    └── WriterAgent       → Claude call: takes top-N articles, writes digest HTML
```

All data passed between steps is validated via Pydantic models (`RawArticle`, `ScoredArticle`, `DigestOutput`).

### Orchestrator Flow

1. Load `config/preferences.yaml`
2. Call `ScraperService.run(sources)` → list of raw articles
3. Filter already-seen URLs from DB (deduplication)
4. Call `ScorerAgent.run(articles, interests)` → articles with relevance scores
5. Select top-N articles (configurable, default 10, min score threshold configurable)
6. Call `WriterAgent.run(top_articles, user_prefs)` → digest HTML string
7. Persist digest + articles to Postgres
8. Call `EmailSender.send(digest_html)`

Each agent is a Python class with an async `run()` method. Claude is called via the Anthropic SDK; agents return structured data (Pydantic models or dicts).

---

## Database Schema

### `articles`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| url | TEXT UNIQUE | Deduplication key |
| title | TEXT | |
| summary | TEXT | Raw feed summary |
| source_name | TEXT | Feed name from config |
| published_at | TIMESTAMPTZ | From feed |
| fetched_at | TIMESTAMPTZ | When ingested |
| relevance_score | FLOAT | From ScorerAgent (null if unscored) |

### `digests`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| created_at | TIMESTAMPTZ | |
| sent_at | TIMESTAMPTZ | Null if not yet sent |
| html_content | TEXT | Full email HTML |
| article_count | INT | |

### `digest_articles` (join table)
| Column | Type |
|---|---|
| digest_id | UUID FK → digests.id |
| article_id | UUID FK → articles.id |

---

## Preferences Config (`config/preferences.yaml`)

```yaml
user:
  name: Tim
  email: your@gmail.com

interests:
  topics:
    - artificial intelligence
    - software engineering
    - startups
  keywords:
    - LLM
    - Claude
    - Python
    - open source

sources:
  - name: Hacker News
    url: https://hnrss.org/frontpage
  - name: The Verge AI
    url: https://www.theverge.com/rss/ai-artificial-intelligence/index.xml
  # Add more RSS/Atom feed URLs here

digest:
  schedule_cron: "0 7 * * *"   # 7am daily
  max_articles: 10
  min_score: 5.0                # Only include articles scoring >= 5/10
  subject: "Your Daily AI Digest"
```

---

## Email Setup (Gmail SMTP)

- Uses `smtplib.SMTP_SSL('smtp.gmail.com', 465)`
- Credentials from env vars: `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`
- Generate app password: Google Account → Security → 2-Step Verification → App passwords
- Sends both `text/plain` and `text/html` MIME parts

---

## Scheduling

- APScheduler `AsyncIOScheduler` started in FastAPI `lifespan` context
- Cron expression read from `preferences.yaml` (`digest.schedule_cron`)
- Manual trigger via `POST /trigger` endpoint for testing

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness check |
| POST | `/trigger` | Manually run the digest pipeline now |
| GET | `/digests` | List past digests (id, created_at, article_count) |
| GET | `/digests/{id}` | Fetch full digest HTML |

---

## Dependencies (`pyproject.toml`)

```toml
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "anthropic>=0.28",
  "feedparser>=6.0",
  "sqlalchemy[asyncio]>=2.0",
  "asyncpg>=0.30",
  "alembic>=1.13",
  "apscheduler>=3.10",
  "pyyaml>=6.0",
  "httpx>=0.27",
  "python-dotenv>=1.0",
  "jinja2>=3.1",
  "pydantic-settings>=2.0",
]
```

---

## Deployment

### Local Dev

```bash
docker compose -f docker/docker-compose.yml up -d   # Start Postgres
uv run alembic upgrade head                          # Run migrations
uv run uvicorn app.api.main:app --reload             # Start server
```

### Render (`render.yaml`)

```yaml
services:
  - type: web
    name: ai-digest-news-aggregator
    env: python
    buildCommand: pip install uv && uv sync
    startCommand: uvicorn app.api.main:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: ANTHROPIC_API_KEY
        sync: false
      - key: GMAIL_ADDRESS
        sync: false
      - key: GMAIL_APP_PASSWORD
        sync: false
      - key: DATABASE_URL
        fromDatabase:
          name: digest-db
          property: connectionString

databases:
  - name: digest-db
    databaseName: digest
    plan: free
```

### Required Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | Postgres connection string |
| `ANTHROPIC_API_KEY` | Claude API key |
| `GMAIL_ADDRESS` | Your Gmail address |
| `GMAIL_APP_PASSWORD` | Gmail app password (not your account password) |

---

## Implementation Order

1. **Scaffold** — update `pyproject.toml` deps, create directory structure, `.env.example`
2. **Docker** — `docker-compose.yml` for Postgres
3. **Database** — SQLAlchemy models, Alembic setup + initial migration
4. **Config loader** — parse `preferences.yaml` into a Pydantic settings model
5. **ScraperService** — `feedparser` RSS fetch, dedup check against DB
6. **ScorerAgent** — Claude API call, return articles with scores
7. **WriterAgent** — Claude API call, return digest HTML (Jinja2 template)
8. **EmailSender** — SMTP send with MIME multipart
9. **Orchestrator** — wire all agents together
10. **Scheduler** — APScheduler daily cron job
11. **FastAPI app** — lifespan, routes, manual `/trigger` endpoint
12. **Dockerfile + render.yaml** — production deploy config
13. **End-to-end test** — trigger manually, verify DB populated, email arrives

---

## Verification

1. `docker compose up -d` → Postgres healthy
2. `alembic upgrade head` → all tables created
3. `POST /trigger` → logs show each agent running in sequence
4. Check DB: `articles` and `digests` tables populated
5. Check Gmail inbox for formatted digest email
6. Deploy to Render, set env vars, verify `GET /health` returns 200
7. Wait for 7am scheduled run or re-trigger via `POST /trigger`
