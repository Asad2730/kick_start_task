# Automated Book Generation System

Modular pipeline: **input → gated outline → per-chapter generation with summary chaining → gated final compile**, with **SMTP / MS Teams** notifications and optional **web research** snippets. Postgres schema lives under `supabase/migrations` for Supabase Cloud or Docker.

## Security

- **Never put real API keys in `.env.example`** or commit them to git. Use **`.env`** only (it is gitignored).
- If keys were ever committed or pasted into a shared example file, **rotate** them in OpenAI / Supabase / Teams.

## How to run (step by step)

### A. One-time setup

1. **Clone / open** this repo on your machine.
2. Ensure **Docker Desktop** (or Docker Engine + Compose v2) is installed.
3. **Environment file**
   - If you do not have `.env` yet: copy `.env.example` to `.env` and fill in values.
   - **`OPENAI_API_KEY`** is required for generation endpoints.
   - **`SUPABASE_URL`**: use the project **base** URL only, e.g. `https://YOUR_PROJECT.supabase.co` (no `/rest/v1` suffix — it is stripped automatically if present).
4. **Optional**: set `NOTIFICATION_TEAMS_WEBHOOK`, SMTP variables, `ENABLE_RESEARCH`, `BRAVE_SEARCH_API_KEY` / `SERPAPI_KEY`.

### B. Start the stack (recommended)

From the **project root** (where `docker-compose.yml` is):

```powershell
docker compose up --build
```

- **API (Swagger):** http://localhost:8000/docs  
- **Next.js UI:** http://localhost:3000  
- **Database GUI (Adminer):** http://localhost:8080 — System: **PostgreSQL**, Server: **`db`**, Username **`postgres`**, Password **`postgres`**, Database **`books`**.

**Data persistence:** Postgres files live in the Docker volume **`db_data`**. `docker compose down` **keeps** your data; only `docker compose down -v` **deletes** the volume and wipes the DB.

**Portainer (`https://localhost:9443`):** often slow or awkward on Windows (HTTPS cert, socket). Use **Docker Desktop** for container management and **Adminer** (above) for browsing tables.

Compose loads **`.env`** via `env_file` for `backend` and `web`, and substitutes `${VAR}` from `.env` for the backend `environment` block.

### C. First-time vs existing database

- Migrations under `supabase/migrations` run when the **Postgres data directory is empty** (first `docker compose up`).
- If you change SQL and need a clean DB: `docker compose down -v` (removes volume **`db_data`**) — **destroys local data**.

### D. Local Python API only (no Docker UI)

```powershell
pip install -r requirements.txt
$env:PYTHONPATH = "src"
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

Point `POSTGRES_*` in `.env` at a running Postgres instance.

### E. Batch CSV / Excel

```powershell
$env:PYTHONPATH = "src"
python scripts/process_input.py path\to\input.csv
```

Required columns include **`title`** and **`notes_on_outline_before`**.

---

## Complete stack (submission)

| Layer | Choice |
|--------|--------|
| Automation / API | Python 3.11, FastAPI, Uvicorn (`src/api`) |
| Orchestration scripts | `scripts/process_input.py` (CSV/Excel → DB + outline) |
| Database | **PostgreSQL 15** in Docker; schema compatible with **Supabase** (`supabase/migrations`) |
| Supabase client | `supabase-py` when `SUPABASE_URL` + `SUPABASE_KEY` are set; else SQLAlchemy → Postgres |
| AI | OpenAI Chat Completions (`OPENAI_MODEL`, default `gpt-4o-mini`) |
| Research (optional) | Brave Search and/or SerpAPI → prompt prefix “use only the following sources…” |
| Frontend | **Next.js 14** (`apps/web`) — editor dashboard calling the API |
| Notifications | Email via SMTP + Microsoft Teams incoming webhook |
| Outputs | `.docx` / `.txt` download via `GET /titles/{id}/compile?fmt=docx|txt`; rows track `book_output_status` |

## Repository layout

```
├── docker-compose.yml       # db + backend + Next.js
├── Dockerfile               # FastAPI backend
├── supabase/migrations/     # canonical SQL (also mounted into Postgres on first boot)
├── src/
│   ├── api/main.py          # REST API + workflow gates + compile
│   └── app/                 # config, LLM, repo, notifications, research
├── apps/web/                # Next.js editor UI
└── scripts/process_input.py # batch ingest from CSV/Excel
```

## Workflow rules (implemented)

**Outline**

- Outline is generated only if `notes_on_outline_before` is non-empty.
- After generation, `status_outline_notes` drives notifications: `yes` → wait; `no_notes_needed` → proceed signal; `no` or empty → pause.
- `POST /titles/{id}/regenerate_outline` uses `notes_on_outline_after` and logs prior text into `outline_notes`.

**Chapters**

- `POST /titles/{id}/create_chapters` is allowed only when outline status is not waiting/paused (see API errors).
- Each chapter row uses `chapter_notes_status` with the same **yes** / **no_notes_needed** / **no or empty** semantics before `POST .../generate`.
- Before chapter *N*, summaries for chapters `1..N-1` are concatenated and passed to the model; each summary is stored in `chapter_summaries`.

**Final compile**

- Allowed when `final_review_notes_status == no_notes_needed` **or** `final_review_notes` is non-empty, **at least one chapter row exists**, every chapter has body text, and document build succeeds.
- Sets `book_output_status` to `ready` or `paused` on failure.

## Optional Supabase Cloud

1. Create a Supabase project and run the same SQL as `supabase/migrations/20240513000000_init.sql`.
2. Set `SUPABASE_URL` and `SUPABASE_KEY` in `.env` for scripts using `SupabaseRepo`.
3. In `apps/web`, you can set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` for direct browser reads (UI currently uses the FastAPI backend for all mutations).

## Better approaches (brief)

- **Queue workers** (Celery / RQ / n8n) for long LLM calls and retries instead of synchronous API calls.
- **Row-level state machine** (explicit `workflow_state` column) instead of inferring from multiple status fields.
- **Versioned outlines/chapters** for audit trails and safer regeneration.
- **Supabase Storage** for compiled binaries instead of streaming only.
