import json
import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse, JSONResponse
from google_auth_oauthlib.flow import Flow

from gmail_client import list_labels

app = FastAPI()

SECRETS_DIR = os.environ.get("GMAIL_SYNC_SECRETS_DIR", "/secrets")
CLIENT_FILE = os.environ.get(
    "GMAIL_SYNC_CLIENT_FILE", os.path.join(SECRETS_DIR, "gmail_oauth_client.json")
)
TOKEN_FILE = os.environ.get(
    "GMAIL_SYNC_TOKEN_FILE", os.path.join(SECRETS_DIR, "gmail_token.json")
)
BASE_URL = os.environ.get("GMAIL_SYNC_BASE_URL", "https://gmail-sync.marsrag.com")

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _load_client_config():
    with open(CLIENT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _flow(state: str | None = None):
    flow = Flow.from_client_config(
        _load_client_config(),
        scopes=SCOPES,
        state=state,
        redirect_uri=f"{BASE_URL}/oauth/callback",
    )
    return flow


@app.get("/", response_class=HTMLResponse)
def index():
    has_token = os.path.exists(TOKEN_FILE)
    status = "✅ Connected" if has_token else "❌ Not connected"
    html = f"""
    <html><body style='font-family: -apple-system, system-ui, sans-serif; max-width: 720px; margin: 40px auto;'>
      <h1>Gmail Sync</h1>
      <p>Status: <b>{status}</b></p>
      <p><a href='/connect'>Connect / Reconnect Gmail</a></p>
      <p><a href='/labels'>List Gmail labels</a></p>
      <p style='color:#666'>Scope: gmail.readonly</p>
    </body></html>
    """
    return HTMLResponse(html)


@app.get("/connect")
def connect():
    flow = _flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return RedirectResponse(auth_url)


@app.get("/oauth/callback")
def oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    if error:
        return PlainTextResponse(f"OAuth error: {error}", status_code=400)
    if not code:
        return PlainTextResponse("Missing code", status_code=400)

    flow = _flow(state=state)
    flow.fetch_token(code=code)

    creds = flow.credentials
    payload = {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or []),
    }

    os.makedirs(SECRETS_DIR, exist_ok=True)
    tmp = TOKEN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, TOKEN_FILE)

    return RedirectResponse("/")


@app.get("/labels")
def labels():
    try:
        labels = list_labels(TOKEN_FILE)
    except FileNotFoundError:
        return PlainTextResponse("Not connected. Visit /connect first.", status_code=400)
    return JSONResponse({"count": len(labels), "labels": labels})


@app.get("/health")
def health():
    return {"ok": True}
