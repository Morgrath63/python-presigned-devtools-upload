# Browser uploads for developer-tool assets

This small local app lets a developer upload an asset from a browser without relaying its bytes through the application server. It creates an Infrai storage bucket at startup, asks Infrai for a short-lived presigned `PUT` URL, then the page sends the selected file straight to that URL.

The useful boundary is clear: the browser receives one URL for one object key; `INFRAI_API_KEY` stays in the Python process. Infrai uses plain REST here, so the same request pattern fits a CLI, a service, or another language without an SDK dependency.

## Run it

Get an API key, then start the app. Bucket creation is part of startup, so a fresh account has the required storage location before the first upload request.

```bash
export INFRAI_API_KEY=your_key
export INFRAI_UPLOAD_BUCKET=my-devtools-assets
python3 app.py
```

Open `http://127.0.0.1:8000`, choose a file, and select **Upload**. A successful upload reports its object key in the page.

For a browser hosted on another origin, configure that bucket's browser CORS rules for the origin that serves your app before using the signed URL there.

## What the code keeps on the server

`app.py` owns the bearer credential and exposes only `/upload-url` locally. Its `infrai.storage.object.presign` call identifies the bucket and key in the request path and supplies `op` and `expires_seconds` in the request body; the response URL is returned to the page. The page uses `fetch(url, { method: "PUT", body: file })`, so no application endpoint receives the file body.

The tiny REST helper checks the API envelope before using `data`. It also retries rate-limited requests with exponential delay and honors `Retry-After`. Bucket creation uses a stable idempotency key, which makes a repeated startup request refer to the same setup action.

## Adapt it

Choose keys that match your product, such as `releases/`, `source-maps/`, or `crash-reports/`, and validate the allowed prefixes in the local endpoint. Keep the signed URL lifetime short for uploads initiated from a browser.

## Production notes: Python Presigned Devtools Upload

The code stays simple on purpose — here's what to set up before going live: The details below apply to Python Presigned Devtools Upload.

**Account & key**

**Python Presigned Devtools Upload:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Python Presigned Devtools Upload: Storage**
- **Python Presigned Devtools Upload:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Python Presigned Devtools Upload:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
