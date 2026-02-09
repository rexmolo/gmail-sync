#!/usr/bin/env bash
set -euo pipefail

# Lists Gmail labels using the running worker container.
cd "$(dirname "$0")/../.."  # -> marsrag/

docker compose exec gmail-sync-worker python - <<'PY'
import json
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

TOKEN_FILE = '/secrets/gmail_token.json'
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

with open(TOKEN_FILE, 'r', encoding='utf-8') as f:
    info = json.load(f)

creds = Credentials.from_authorized_user_info(info, scopes=SCOPES)
svc = build('gmail', 'v1', credentials=creds, cache_discovery=False)
labels = svc.users().labels().list(userId='me').execute().get('labels', [])
labels = sorted(labels, key=lambda x: (x.get('type',''), x.get('name','').lower()))
print('Total labels:', len(labels))
for l in labels:
    print(f"- {l['name']}  ({l['id']}, {l.get('type')})")
PY
