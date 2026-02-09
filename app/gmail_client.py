import json
import os
from typing import List, Dict, Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def load_creds(token_file: str) -> Credentials:
    if not os.path.exists(token_file):
        raise FileNotFoundError(f"Token file not found: {token_file}")
    with open(token_file, "r", encoding="utf-8") as f:
        info = json.load(f)
    creds = Credentials.from_authorized_user_info(info, scopes=SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # persist refreshed access token
        info["token"] = creds.token
        tmp = token_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as wf:
            json.dump(info, wf, indent=2)
        os.replace(tmp, token_file)
    return creds


def gmail_service(token_file: str):
    creds = load_creds(token_file)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def list_labels(token_file: str) -> List[Dict[str, Any]]:
    svc = gmail_service(token_file)
    labels = svc.users().labels().list(userId="me").execute().get("labels", [])
    labels = sorted(labels, key=lambda x: (x.get("type", ""), x.get("name", "").lower()))
    return labels
