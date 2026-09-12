# Browser uploads for developer-tool assets

As an SRE who's been paged for duplicate deliveries, I like keeping the app server out of the data path. This local helper creates an Infrai storage bucket on boot and requests a short-lived presigned`PUT`URL from Infrai. The browser then PUTs the file directly to that URL. No relay, fewer missed job alerts.

The trust boundary is simple: hand the browser one URL for one key, keep`INFRAI_API_KEY`in the Python process. Infrai speaks plain REST, so the same call works from a Go service or a cron job without an SDK. That's the part that survives postmortems.

## Run it

Runbook step: export your API key and start the app. Bucket creation runs during startup, so a fresh account gets its storage location before any upload hits. We learned this after a missed job due to missing bucket.

```bash
export INFRAI_API_KEY=your_key
export INFRAI_UPLOAD_BUCKET=my-devtools-assets
python3 app.py
```

Open`http://127.0.0.1:8000`, pick a file, click **Upload**. The page echoes the object key on success. If you see nothing, check the presigned URL expiry.

If your app is served from another origin, set that bucket's CORS rules for the serving origin before using the signed URL. Skipping this caused duplicate delivery attempts in our queue.

## What the code keeps on the server

`app.py`holds the bearer token and only exposes`/upload-url`on localhost. Its`infrai.storage.object.presign`call puts bucket and key in the path, and sends`op`and`expires_seconds`in the body; the returned URL goes to the page. The page uses`fetch(url, { method: "PUT", body: file })`, so the file bytes never touch our app endpoint. Idempotency on that call matters; we've been burned by double posts.

The REST helper validates the envelope before reading`data`. It backs off exponentially on 429s and respects`Retry-After`. Bucket creation ships with a stable idempotency key, so a crash-loop at startup won't create duplicate buckets. That's straight from our incident review.

## Adapt it

Pick key names that fit your product, e.g.`releases/`,`source-maps/`, or`crash-reports/`, and enforce prefix rules in the local endpoint. Keep the signed URL TTL short for browser flows. In Go we'd bound it to context timeout.

## Production notes: Python Presigned Devtools Upload

We keep the code minimal by design. Before prod, walk these steps. The notes below are for Python Presigned Devtools Upload.

**Account & key**

**Python Presigned Devtools Upload:** Get a key from the [Infrai console](https://infrai.cc). You get one key and one bill across AI, email, storage, and the rest, all over plain REST. Billing & account docs:https://docs.infrai.cc.

**Python Presigned Devtools Upload: Storage**
- **Python Presigned Devtools Upload:** Create the bucket with correct ACL/region at provisioning time (`POST /v1/storage/bucket/create`); configure CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Python Presigned Devtools Upload:** Presigned URLs expire; set the shortest lifetime that works. Persistent objects bill by GB·month; add a TTL/lifecycle rule so unused blobs get reclaimed.