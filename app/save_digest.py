import datetime as dt
import os
import shutil

DATA_DIR = os.environ.get("GMAIL_SYNC_DATA_DIR", "/data")
OUT_DIR = os.environ.get("GMAIL_SYNC_OUT_DIR", os.path.join(DATA_DIR, "out"))
ARCHIVE_DIR = os.environ.get("GMAIL_SYNC_ARCHIVE_DIR", os.path.join(DATA_DIR, "archive"))
TIMEZONE = os.environ.get("GMAIL_SYNC_TIMEZONE", "Europe/Berlin")


def main():
    # Archive the latest raw digest markdown + payload json.
    raw_md = os.path.join(OUT_DIR, "digest_raw.md")
    payload = os.path.join(OUT_DIR, "digest_payload.json")
    if not os.path.exists(raw_md) and not os.path.exists(payload):
        raise SystemExit("No digest files found to archive.")

    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")

    if os.path.exists(raw_md):
        shutil.copy2(raw_md, os.path.join(ARCHIVE_DIR, f"digest_raw_{stamp}.md"))
    if os.path.exists(payload):
        shutil.copy2(payload, os.path.join(ARCHIVE_DIR, f"digest_payload_{stamp}.json"))

    print(f"Archived to {ARCHIVE_DIR} ({stamp})")


if __name__ == "__main__":
    main()
