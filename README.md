# Focacceria back office (Python + FastAPI)

The Dashboard, PriceCheck and the Telegram bot. The web pages (`web/`) have the new warm design, but every button, tab
and form works exactly as before. The server behind them is Python (FastAPI): every tab has its own router in `app/routers/`,
and the work is done in `app/services/`.

It runs as three containers:

| Container | What it does |
|---|---|
| `frontend` | Caddy: serves the pages, passes `/api`, `/telegram-webhook` and `/wa/` to the backend; https on the server |
| `backend` | the FastAPI app (and the timers when `RUN_JOBS=true`) |
| `db` | PostgreSQL 18; its data lives in the `pgdata` volume |

## Run it on this computer (with Docker)

1. Copy `.env.example` to `.env` and fill in the values (the same names as the Cloudflare secrets).
   Keep `RUN_JOBS=false` while the old Cloudflare site is still the live one.
2. Start Docker Desktop, then in this folder:

   ```powershell
   docker compose up -d --build
   ```

3. Open http://localhost:8080 and choose **დირექტორი** (CEO). The old shared password works once and must then be changed.
   With an empty or forgotten password, send `/password` in the CEO's Telegram chat, or type a new one here:

   ```powershell
   docker compose exec backend python -m app.tools.ceo_password
   ```

4. pgAdmin: host `localhost`, port **5434**, database and user `focacceria`, password `focacceria`
   (or `POSTGRES_PASSWORD` from `.env`). Port 5432 stays your installed PostgreSQL.

Stop with `docker compose down` (the data stays).

## From GitHub to the server

- **CI** (`.github/workflows/ci.yml`) runs on every push. It does code checks, all tests, and checks that the pages parse.
  On `main` it also builds the two images and puts them in ghcr.io.
- **Deploy** (`.github/workflows/deploy.yml`) only runs when you click **Actions → Deploy → Run workflow**. That click is
  the approval. It starts the new version on the droplet, where database upgrades run on their own, and then checks the site.
- How to set up the server once: [docs/server-setup.md](docs/server-setup.md).

## Copy the live data once

Put `CF_ACCOUNT_ID`, `CF_KV_NAMESPACE_ID` and `CF_API_TOKEN` (a token with only "Workers KV Storage: Read") into `.env`, then:

```powershell
uv run python -m app.tools.import_kv --dry-run
```

```powershell
uv run python -m app.tools.import_kv
```

It only reads from Cloudflare. Delete the three values from `.env` afterwards.

## Run without Docker (for development)

```powershell
uv run uvicorn app.main:app --reload
```

## Tests

```powershell
uv run pytest -q
```

Many tests run the OLD JavaScript server code (kept unchanged in `tests/reference_js`, through Node) and the new Python
code on the same made-up data, and check that the answers are identical.

## Where things are

| Folder | What is in it |
|---|---|
| `app/routers/` | one file per tab: the web addresses (`/api/...`), the same as the old Worker's |
| `app/services/` | the work: debts, menu, bank, documents, storage, the Telegram bot … |
| `app/integrations/` | talking to Syrve and rs.ge |
| `app/jobs/scheduler.py` | the timers (every 15 minutes, and hourly at :07) |
| `app/tools/` | `import_kv`: the one-time copy of the live data; `ceo_password`: set the CEO's password |
| `alembic/` | database upgrades (run by the backend on every start) |
| `web/` | the web pages. Edit them here: `make_web.py` in Claude_focacceria is no longer used and would overwrite these files |
| `frontend/` | the frontend container: Caddy and its settings |
| `deploy/` | the server's compose file and its `.env` example |
| `.github/workflows/` | CI and Deploy |
| `tests/` | the tests, and the old JavaScript they compare with |

## Changed on purpose (from the error report)

- **3** — `/api/telegram-setup` needs the login, and the webhook always points to `PUBLIC_URL`.
- **5** — the CEO is only the chat in `CEO_CHAT_ID`. `/start` no longer makes the first person who writes it the CEO;
  it answers with the person's Chat ID so the owner can copy it into `.env`.
- **Phase 0 of [docs/ai-agents-task.md](docs/ai-agents-task.md)** — two personal logins (CEO and manager, table `users`); the bot
  only answers the group in `GROUP_CHAT_ID`, the CEO and the people in `TELEGRAM_STAFF_IDS`; a waybill number counts once;
  a page with an older copy of a list can't overwrite a newer one (409 `conflict`); `/api/status` needs the login and the API
  documentation pages are closed.
- **6** — saves that happen at the same moment no longer overwrite each other (each key is changed under a lock).

## The assistant

- Guide for the CEO and the manager, in Georgian: [docs/assistant-guide-ka.md](docs/assistant-guide-ka.md). What is sent to Google and Anthropic: [docs/ai-data-sent.md](docs/ai-data-sent.md).
- New laws: [knowledge/inbox/README.md](knowledge/inbox/README.md).
- Contracts for the Lawyer are private: they go only into the app's own database, never into this repository.
  `uv run python -m app.tools.contract_import "C:/path/rent.docx" --title "იჯარის ხელშეკრულება"` (also `--list` and `--remove --title "…"`).
- Exams with real models, run by hand: `python -m app.ai.evals`, `evals_route`, `evals_analysis`, `evals_finance`, `evals_accountant`, `evals_stock`, `evals_team`, `evals_last`.
