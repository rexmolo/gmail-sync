import base64
import datetime as dt
import json
import os
import sqlite3
import time
from email.utils import parsedate_to_datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from dateutil import tz
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SECRETS_DIR = os.environ.get("GMAIL_SYNC_SECRETS_DIR", "/secrets")
TOKEN_FILE = os.environ.get("GMAIL_SYNC_TOKEN_FILE", os.path.join(SECRETS_DIR, "gmail_token.json"))
DATA_DIR = os.environ.get("GMAIL_SYNC_DATA_DIR", "/data")
DB_PATH = os.environ.get("GMAIL_SYNC_DB_PATH", os.path.join(DATA_DIR, "state.db"))
OUT_DIR = os.environ.get("GMAIL_SYNC_OUT_DIR", os.path.join(DATA_DIR, "out"))

TIMEZONE = os.environ.get("GMAIL_SYNC_TIMEZONE", "Europe/Berlin")
DIGEST_HOUR = int(os.environ.get("GMAIL_SYNC_DIGEST_HOUR", "18"))
DIGEST_MINUTE = int(os.environ.get("GMAIL_SYNC_DIGEST_MINUTE", "0"))

EXCLUDE_LABELS = set((os.environ.get("GMAIL_SYNC_EXCLUDE_LABELS", "CATEGORY_PROMOTIONS").split(",")))

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS kv (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        )
        """
    )
    return conn


def kv_get(conn, key: str, default=None):
    cur = conn.execute("SELECT value FROM kv WHERE key=?", (key,))
    row = cur.fetchone()
    return json.loads(row[0]) if row else default


def kv_set(conn, key: str, value):
    conn.execute(
        "INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
    conn.commit()


def _load_creds():
    if not os.path.exists(TOKEN_FILE):
        raise RuntimeError(f"Missing token file: {TOKEN_FILE}. Visit /connect first.")
    with open(TOKEN_FILE, "r", encoding="utf-8") as f:
        info = json.load(f)
    creds = Credentials.from_authorized_user_info(info, scopes=SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # persist refreshed access token
        info["token"] = creds.token
        tmp = TOKEN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as wf:
            json.dump(info, wf, indent=2)
        os.replace(tmp, TOKEN_FILE)
    return creds


def _service():
    creds = _load_creds()
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _get_header(headers, name):
    name_l = name.lower()
    for h in headers or []:
        if h.get("name", "").lower() == name_l:
            return h.get("value", "")
    return ""


def _extract_text(payload):
    # Prefer text/plain
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        data = payload["body"]["data"]
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    for part in payload.get("parts", []) or []:
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            data = part["body"]["data"]
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    # Fallback: recurse
    for part in payload.get("parts", []) or []:
        t = _extract_text(part)
        if t:
            return t

    # Last resort: snippet only (empty here; caller can use snippet)
    return ""


def _list_messages_for_digest(svc, after: dt.datetime, before: dt.datetime):
    # Gmail search is easier for daily digest than historyId, and robust enough.
    # We exclude promotions at the label stage after fetch.
    q = f"after:{int(after.timestamp())} before:{int(before.timestamp())} in:inbox"
    msgs = []
    page_token = None
    while True:
        res = (
            svc.users()
            .messages()
            .list(userId="me", q=q, maxResults=200, pageToken=page_token)
            .execute()
        )
        msgs.extend(res.get("messages", []) or [])
        page_token = res.get("nextPageToken")
        if not page_token:
            break
    return msgs


def _fetch_message(svc, msg_id: str):
    return svc.users().messages().get(userId="me", id=msg_id, format="full").execute()


def build_digest_markdown(now_local: dt.datetime):
    svc = _service()

    local_tz = tz.gettz(TIMEZONE)
    start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now_local

    msgs = _list_messages_for_digest(svc, start.astimezone(dt.timezone.utc), end.astimezone(dt.timezone.utc))

    items = []
    for m in msgs:
        msg = _fetch_message(svc, m["id"])
        label_ids = set(msg.get("labelIds", []) or [])
        if EXCLUDE_LABELS & label_ids:
            continue

        headers = msg.get("payload", {}).get("headers", [])
        subject = _get_header(headers, "Subject")
        frm = _get_header(headers, "From")
        date_s = _get_header(headers, "Date")
        try:
            date_dt = parsedate_to_datetime(date_s) if date_s else None
        except Exception:
            date_dt = None

        body = _extract_text(msg.get("payload", {}))
        snippet = msg.get("snippet", "")
        text = (body or snippet or "").strip()
        text = text[:4000]

        items.append(
            {
                "id": msg.get("id"),
                "threadId": msg.get("threadId"),
                "from": frm,
                "subject": subject,
                "date": date_dt.isoformat() if date_dt else date_s,
                "text": text,
                "labels": sorted(label_ids),
            }
        )

    # Write a machine-readable payload for OpenClaw to turn into a smart digest.
    os.makedirs(OUT_DIR, exist_ok=True)
    payload = {
        "generated_at": now_local.isoformat(),
        "timezone": TIMEZONE,
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "count": len(items),
        "items": items,
    }
    out_json = os.path.join(OUT_DIR, "digest_payload.json")
    tmp = out_json + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, out_json)

    # Also write a placeholder markdown file (optional)
    out_md = os.path.join(OUT_DIR, "digest_raw.md")
    md = [f"# Gmail Digest (raw)\n", f"Generated: {now_local.isoformat()} ({TIMEZONE})\n", "\n"]
    for it in items:
        md.append(f"## {it['subject'] or '(no subject)'}\n")
        md.append(f"- From: {it['from']}\n")
        md.append(f"- Date: {it['date']}\n")
        md.append(f"- Gmail: https://mail.google.com/mail/u/0/#inbox/{it['id']}\n\n")
        md.append(it["text"] + "\n\n")
    with open(out_md + ".tmp", "w", encoding="utf-8") as f:
        f.write("".join(md))
    os.replace(out_md + ".tmp", out_md)

    return payload


def job_generate_payload():
    local_tz = tz.gettz(TIMEZONE)
    now_local = dt.datetime.now(tz=local_tz)
    build_digest_markdown(now_local)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sched = BlockingScheduler(timezone=TIMEZONE)
    trigger = CronTrigger(hour=DIGEST_HOUR, minute=DIGEST_MINUTE)
    sched.add_job(job_generate_payload, trigger, id="daily-digest")

    # Also generate once shortly after start for smoke testing
    try:
        job_generate_payload()
    except Exception as e:
        # Don't crash; wait for token to be connected.
        print(f"Initial generate failed: {e}")

    print(f"Worker running. Daily payload at {DIGEST_HOUR:02d}:{DIGEST_MINUTE:02d} {TIMEZONE}. Excluding labels: {sorted(EXCLUDE_LABELS)}")
    sched.start()


if __name__ == "__main__":
    main()
