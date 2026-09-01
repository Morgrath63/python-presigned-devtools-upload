# Browser uploads for developer-tool assets

We run cron and queue infra, so we treat missed jobs and duplicate deliveries as outages. This local app follows the same discipline: a developer uploads an asset from a browser without streaming its bytes through the app server. At startup it creates an Infrai storage bucket and asks Infrai for a short-lived presigned `PUT` URL. The page then PUTs the selected file straight to that URL.

That boundary matters when you've been paged at 3am because a job double-delivered. The browser gets exactly one URL for one object key; `INFRAI_API_KEY` never leaves the Python process. Infrai speaks plain REST, so the same call works from a Go service or a shell script with no SDK to version.

## Run it

Grab your API key and start the app. Bucket creation runs during startup, so a fresh account already has its storage location before the first upload hits. We've seen missing buckets cause silent job failures; this avoids that.

```bash
export INFRAI_API_KEY=your_key
export INFRAI_UPLOAD_BUCKET=my-devtools-assets
python3 app.py
```

Open `http://127.0.0.1:8000`, pick a file, and click **Upload**. The page shows the object key after a successful put.

If the app is served from a different origin, set that bucket's browser CORS rules for the serving origin before you hand out the signed URL. Otherwise the browser blocks the request and you'll get a failed upload ticket.

## What the code keeps on the server

In our postmortems, leaked credentials are a top cause of incidents. Here, `app.py` holds the bearer credential and only exposes `/upload-url` on localhost. Its `infrai.storage.object.presign` call puts bucket and key in the request path and sends `op` and `expires_seconds` in the body; the returned URL goes to the page. The page uses `fetch(url, { method: "PUT", body: file })`, so the file body never touches an application endpoint. That's the idempotency-friendly boundary we want.

The small REST helper validates the API envelope before it trusts `data`. It retries 429s with exponential backoff and respects `Retry-After`. Bucket creation ships with a stable idempotency key, so a crashed-and-restarted startup won't duplicate the setup action. We've been burned by duplicate deliveries; this prevents that.

## Adapt it

Pick object keys that fit your product, e.g. `releases/`, `source-maps/`, or `crash-reports/`, and enforce the allowed prefixes in the local endpoint. For browser-initiated uploads, keep the signed URL lifetime short. Treat a long-lived signed URL like a cron job without a lock: it will eventually cause double writes.

## Production notes: Python Presigned Devtools Upload

We keep the code minimal on purpose. Before it goes live, run through this checklist. Details below are for Python Presigned Devtools Upload.

**Account & key**

**Python Presigned Devtools Upload:** Get a key from the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and everything else, all over plain REST. Billing and account docs: https://docs.infrai.cc.

**Python Presigned Devtools Upload: Storage**
- **Python Presigned Devtools Upload:** Create the bucket with correct ACL/region at deploy time (`POST /v1/storage/bucket/create`); configure CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Python Presigned Devtools Upload:** Presigned URLs expire; set the shortest lifetime that works. Stored objects cost by GB·month, so attach a TTL/lifecycle rule to reclaim unused blobs.