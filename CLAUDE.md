# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Run (native):**
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python setup.py          # first-time only: creates dirs, DB, admin user
python -m uvicorn app:app --host 127.0.0.1 --port 7000
```

**Run (macOS/Apple Silicon shortcut):**
```bash
./start-macos.sh         # binds to http://127.0.0.1:7860
```

**Run (Docker):**
```bash
cp .env.example .env
docker compose up -d --build
```

**Tests:**
```bash
mkdir -p data
python -m pytest -q
# single test file:
python -m pytest tests/test_auth.py -q
```

**Syntax check (what CI runs):**
```bash
python -m compileall -q app.py core routes src services scripts tests
node --check static/js/<file>.js
```

## Architecture

Odysseus is a self-hosted AI workspace. `app.py` is the thin entry point: it loads `.env`, configures FastAPI, attaches `SecurityHeadersMiddleware` + `RequestTimeoutMiddleware` + auth middleware, and registers all route modules.

### Layers

**`core/`** — infrastructure primitives:
- `auth.py` — `AuthManager`: bcrypt + TOTP multi-user auth backed by `data/auth.json`
- `database.py` — SQLAlchemy engine/session + `init_db()` startup hardening (permissions, Fernet key)
- `middleware.py` — `SecurityHeadersMiddleware` (CSP nonces, security headers), `require_admin()`, `INTERNAL_TOOL_TOKEN`
- `atomic_io.py` — atomic JSON/text file writes with `0o600` permissions
- `constants.py` — `BASE_DIR`, `SESSIONS_FILE`, `REQUEST_TIMEOUT`, shared paths

**`routes/`** — HTTP handlers, one file per feature area. Each file exports a `setup_*_routes()` function that returns an `APIRouter`. Auth gating uses `require_admin(request)` or `_require_user(request)` (scoped to the route file). The `INTERNAL_TOOL_TOKEN` in `core/middleware.py` lets the agent loopback call admin-gated routes internally.

**`src/`** — business logic:
- `llm_core.py` — unified LLM call layer (OpenAI-compat + Anthropic SDK, streaming, tool calls)
- `agent_loop.py` + `agent_tools.py` — agentic execution loop with MCP tool dispatch
- `deep_research.py` + `research_handler.py` — multi-step research pipeline
- `memory.py` / `memory_vector.py` / `chroma_client.py` — persistent ChromaDB vector memory
- `tool_execution.py` + `tool_security.py` — MCP + built-in tool execution and sandboxing
- `settings.py` — persistent settings via `data/settings.json`
- `task_scheduler.py` + `bg_jobs.py` — background task scheduling
- `visual_report.py` — self-contained HTML report renderer (used by research)
- `url_safety.py` — SSRF protection (`check_outbound_url()`) — call this before any user-supplied URL is fetched or passed to a subprocess
- `secret_storage.py` — Fernet encrypt/decrypt (`encrypt()`/`decrypt()`) for secrets at rest; key lives at `data/.app_key`
- `rate_limiter.py` — in-memory sliding-window `RateLimiter(max_requests, window_seconds)`

**`services/`** — standalone service helpers (search, memory extraction, TTS/STT, research, etc.)

**`mcp_servers/`** — built-in MCP servers (`email_server.py`, `memory_server.py`, `rag_server.py`, `image_gen_server.py`)

**`static/`** — PWA frontend: `index.html` shell + `app.js` bundle + `js/` ES modules (one per feature). No build step — vanilla JS served directly.

**`scripts/`** — CLI entry points (`odysseus-mail`, `odysseus-notes`, `odysseus-memory`, etc.) and maintenance scripts.

**`tests/`** — pytest suite; `conftest.py` + `tests/helpers/` provide DB stubs and import-state helpers.

### Data persistence

| Store | Path | Notes |
|-------|------|-------|
| Auth / sessions | `data/auth.json`, `data/sessions.json` | Written via `atomic_write_json` |
| SQLite | `data/app.db` | SQLAlchemy, schema created by `init_db()` |
| Vector store | `data/chroma/` | ChromaDB client |
| Secrets | `data/.app_key` (Fernet key), `data/vault.json` | `0o600`; session field Fernet-encrypted |
| Settings | `data/settings.json` | Via `src/settings.py` |

All JSON config files must be written through `atomic_write_json` (not plain `open`/`write`).

### Security conventions

- Secrets at rest go through `src/secret_storage.encrypt()` / `decrypt()`.
- All user-supplied outbound URLs must pass `src/url_safety.check_outbound_url()` before use.
- Unauthenticated endpoints (e.g. webhook callbacks) must have a `RateLimiter` check.
- File path containment checks use `Path.is_relative_to()`, not `os.path.commonpath`.
- Per-request CSP nonces are set on `request.state.csp_nonce` by `SecurityHeadersMiddleware` before `call_next` — route handlers can read this to embed nonces into generated HTML.

### Frontend conventions

- No Unicode emoji — use inline SVG icons.
- Font: `Fira Code` (monospace).
- Reuse CSS variables: `--fg`, `--bg`, `--card`, `--border`, `--red` — no new color values.
- Dark theme default; light mode via the existing theme system.
- Extend existing widgets; do not create parallel components.

## Branch model

All PRs target `dev`. `main` is the stable branch, fast-forwarded at release.
