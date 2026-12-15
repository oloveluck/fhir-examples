"""Tiny FHIR client helpers for local testing."""
import json
import urllib.error
import urllib.request

TOKEN = "test-token"


def req(base, method, path, body=None, headers=None, raw=False):
    url = path if path.startswith("http") else base + "/" + path.lstrip("/")
    data = None
    h = {"Authorization": "Bearer " + TOKEN, "Accept": "application/fhir+json"}
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        h["Content-Type"] = "application/fhir+json"
    if headers:
        h.update(headers)
    r = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r) as resp:
            txt = resp.read()
            status, hdrs = resp.status, dict(resp.headers)
    except urllib.error.HTTPError as e:
        txt = e.read()
        status, hdrs = e.code, dict(e.headers)
    if raw:
        return status, txt, hdrs
    return status, (json.loads(txt) if txt else None), hdrs
