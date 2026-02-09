# gmail-sync

Self-hosted Gmail API worker + OAuth web UI.

What it does:
- One-time OAuth connect (stores refresh token locally)
- Generates a daily digest payload (JSON + optional raw Markdown)
- Designed to be embedded into a Docker stack (e.g. behind Caddy/Traefik)

## Components
- `app/web.py` — FastAPI web UI:
  - `/` status
  - `/connect` starts OAuth
  - `/oauth/callback` receives code and writes `gmail_token.json`
  - `/labels` lists Gmail labels (read-only)
- `app/worker.py` — scheduled worker that writes digest payload files

## Secrets / local state
This repo intentionally does **not** include secrets.

Expected runtime mounts (example paths):
- `/secrets/gmail_oauth_client.json`
- `/secrets/gmail_token.json` (created after OAuth)
- `/data/` (SQLite/state + digest outputs)

## Deployment
This repo is meant to be used via Docker (recommended for portability).

- Build the image from `app/Dockerfile`
- Run one container for the web UI (uvicorn)
- Run one container for the worker (`python -u worker.py`)
- Put a reverse proxy in front (Caddy example: `reverse_proxy gmail-sync-web:8000`)

## Notes
- Scope is `gmail.readonly` (no label/apply actions).
- Digest output file (default): `out/digest_payload.json`
