# Digest archive

When the user replies "save", archive the latest files from `data/out/` into `data/archive/`.

Current files:
- `data/out/digest_payload.json`
- `data/out/digest_raw.md`

Archive destination:
- `data/archive/digest_raw_<timestamp>.md`
- `data/archive/digest_payload_<timestamp>.json`

Command (run inside compose):

```bash
docker compose exec gmail-sync-worker python /app/save_digest.py
```
