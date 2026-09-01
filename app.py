"""Local browser UI for direct uploads using an Infrai presigned PUT URL."""

import base64
import hashlib
import json
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen


API_BASE = "https://api.infrai.cc"
BUCKET = os.environ.get("INFRAI_UPLOAD_BUCKET", "devtools-assets-demo")
PORT = int(os.environ.get("PORT", "8000"))


class InfraiError(RuntimeError):
    pass


class Api:
    def __init__(self, api_key):
        self.api_key = api_key

    def post(self, path, body, idempotency_key=None):
        payload = json.dumps(body).encode("utf-8")
        headers = {
            "Authorization": "Bearer " + self.api_key,
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        for attempt in range(4):
            request = Request(API_BASE + path, data=payload, headers=headers, method="POST")
            try:
                with urlopen(request, timeout=20) as response:
                    envelope = json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                if error.code == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                details = error.read().decode("utf-8", errors="replace")
                raise InfraiError("request failed: " + details) from error

            if not envelope.get("ok"):
                raise InfraiError(str(envelope.get("error", "request was rejected")))
            return envelope.get("data")

        raise InfraiError("request retry limit reached")


class BucketApi:
    def __init__(self, api):
        self.api = api

    def create(self, bucket):
        return self.api.post(
            "/v1/storage/bucket/create",
            {"name": bucket},
            idempotency_key="bucket-" + hashlib.sha256(bucket.encode()).hexdigest(),
        )


class ObjectApi:
    def __init__(self, api):
        self.api = api

    def presign(self, op, bucket, key, expires_in):
        return self.api.post(
            "/v1/storage/object/presign/%s/%s" % (bucket, key),
            {"op": op, "expires_seconds": expires_in},
        )


class StorageApi:
    def __init__(self, api):
        self.bucket = BucketApi(api)
        self.object = ObjectApi(api)


class Infrai:
    def __init__(self, api_key):
        api = Api(api_key)
        self.storage = StorageApi(api)


KEY = os.environ.get("INFRAI_API_KEY")
if not KEY:
    raise SystemExit("Set INFRAI_API_KEY before starting the example.")

infrai = Infrai(KEY)


PAGE = b"""<!doctype html>
<html lang=\"en\"><meta charset=\"utf-8\"><title>Devtools asset upload</title>
<body><main><h1>Upload a developer-tool asset</h1><input id=\"file\" type=\"file\"><button id=\"send\">Upload</button><pre id=\"result\"></pre></main>
<script>
const output = document.getElementById('result');
document.getElementById('send').onclick = async () => {
  const file = document.getElementById('file').files[0];
  if (!file) return;
  const key = `assets/${crypto.randomUUID()}-${file.name}`;
  const signed = await fetch('/upload-url', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key})});
  const {url} = await signed.json();
  const uploaded = await fetch(url, {method: 'PUT', body: file});
  output.textContent = uploaded.ok ? `Uploaded ${key}` : 'Upload did not complete.';
};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, value):
        encoded = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def do_POST(self):
        if self.path != "/upload-url":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            request = json.loads(self.rfile.read(size).decode("utf-8"))
            key = request["key"]
            if not isinstance(key, str) or not key or key.startswith("/"):
                raise ValueError("key must be a relative object name")
            signed = infrai.storage.object.presign("put", BUCKET, key, 600)
            self.send_json(200, {"url": signed["url"], "key": key})
        except (KeyError, ValueError, InfraiError) as error:
            self.send_json(400, {"error": str(error)})

    def log_message(self, format, *args):
        return


def main():
    infrai.storage.bucket.create(BUCKET)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("Open http://127.0.0.1:%d" % PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
