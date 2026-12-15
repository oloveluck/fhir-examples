import sys, time, uuid
from client import req
B = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
NP, NO = int(sys.argv[2]) if len(sys.argv) > 2 else 100, 200
t0 = time.time()
pids = []
for p in range(NP):
    pu = "urn:uuid:" + str(uuid.uuid4())
    entries = [{"fullUrl": pu, "request": {"method": "POST", "url": "Patient"},
                "resource": {"resourceType": "Patient", "name": [{"family": "Fam%d" % p, "given": ["G"]}],
                             "identifier": [{"system": "urn:perf", "value": str(p)}]}}]
    for o in range(NO):
        entries.append({"fullUrl": "urn:uuid:" + str(uuid.uuid4()), "request": {"method": "POST", "url": "Observation"},
                        "resource": {"resourceType": "Observation", "status": "final",
                                     "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "laboratory" if o % 2 else "vital-signs"}]}],
                                     "code": {"coding": [{"system": "http://loinc.org", "code": "1234-%d" % (o % 20)}]},
                                     "subject": {"reference": pu}, "effectiveDateTime": "2020-01-%02dT10:00:00Z" % (o % 28 + 1),
                                     "valueQuantity": {"value": o}}})
    st, b, _ = req(B, "POST", "/", {"resourceType": "Bundle", "type": "transaction", "entry": entries})
    assert st == 200, b
    pids.append(b["entry"][0]["response"]["location"].split("/")[1])
print("load %.2fs" % (time.time() - t0))
t0 = time.time()
for pid in pids[:50]:
    st, s, _ = req(B, "GET", "Observation?patient=%s&category=laboratory&date=ge2020-01-10" % pid)
    assert st == 200
print("50 patient searches %.2fs (last total %s)" % (time.time() - t0, s["total"]))
t0 = time.time()
st, s, _ = req(B, "GET", "Observation?code=http://loinc.org|1234-3&_count=10")
print("unindexed code search %.2fs total %s" % (time.time() - t0, s["total"]))
t0 = time.time()
st, s, _ = req(B, "GET", "Patient?_has:Observation:patient:code=1234-3&_count=5")
print("_has search %.2fs total %s" % (time.time() - t0, s["total"]))
