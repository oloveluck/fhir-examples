"""Load all US Core example resources into a running server with one transaction Bundle (PUTs)."""
import glob
import json
import os
import sys

from client import req

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
ex_dir = os.path.join(os.path.dirname(__file__), "..", "us-core", "package", "example")
entries = []
for f in sorted(glob.glob(os.path.join(ex_dir, "*.json"))):
    res = json.load(open(f))
    rt = res["resourceType"]
    entries.append({"fullUrl": "http://example.org/fhir/%s/%s" % (rt, res["id"]), "resource": res,
                    "request": {"method": "PUT", "url": "%s/%s" % (rt, res["id"])}})
bundle = {"resourceType": "Bundle", "type": "transaction", "entry": entries}
st, body, _ = req(base, "POST", "/", bundle, headers={"Prefer": "return=minimal"})
print(st, body["resourceType"], len(body.get("entry", [])) if isinstance(body, dict) else body)
if st != 200:
    print(json.dumps(body, indent=1)[:2000])
    sys.exit(1)
bad = [e for e in body["entry"] if not e["response"]["status"].startswith("20")]
print("non-2xx entries:", len(bad))
