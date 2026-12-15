"""End-to-end smoke tests against a running server (empty store expected)."""
import json
import sys

from client import req

B = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
fails = 0


def check(cond, msg):
    global fails
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


def ids(bundle, mode="match"):
    return sorted(e["resource"]["resourceType"] + "/" + e["resource"]["id"]
                  for e in bundle.get("entry", []) if e.get("search", {}).get("mode", "match") == mode)


P, PR, PRAC, ENDP, OBS, COND, PROV, ORG, ENC, MED = ["urn:uuid:%08d-0000-4000-8000-000000000000" % i
                                                       for i in range(10)]
tx = {"resourceType": "Bundle", "type": "transaction", "entry": [
    {"fullUrl": P, "request": {"method": "POST", "url": "Patient"}, "resource": {
        "resourceType": "Patient", "identifier": [{"system": "urn:mrn", "value": "MRN-1"}],
        "name": [{"family": "Núñez", "given": ["Zoë", "Q"]}], "gender": "female", "birthDate": "1970-05-06",
        "managingOrganization": {"reference": ORG}}},
    {"fullUrl": ORG, "request": {"method": "POST", "url": "Organization"}, "resource": {
        "resourceType": "Organization", "name": "Good Health Clinic",
        "address": [{"line": ["1 Main St"], "city": "Springfield", "state": "IL", "postalCode": "62701"}]}},
    {"fullUrl": PRAC, "request": {"method": "POST", "url": "Practitioner"}, "resource": {
        "resourceType": "Practitioner", "identifier": [{"system": "http://hl7.org/fhir/sid/us-npi", "value": "123"}],
        "name": [{"family": "Careful", "given": ["Adam"]}]}},
    {"fullUrl": ENDP, "request": {"method": "POST", "url": "Endpoint"}, "resource": {
        "resourceType": "Endpoint", "status": "active", "address": "https://x.example/direct",
        "connectionType": {"system": "http://terminology.hl7.org/CodeSystem/endpoint-connection-type",
                           "code": "direct-project"},
        "payloadType": [{"text": "any"}]}},
    {"fullUrl": PR, "request": {"method": "POST", "url": "PractitionerRole"}, "resource": {
        "resourceType": "PractitionerRole", "practitioner": {"reference": PRAC},
        "organization": {"reference": ORG}, "endpoint": [{"reference": ENDP}],
        "specialty": [{"coding": [{"system": "http://nucc.org/provider-taxonomy", "code": "208D00000X"}]}]}},
    {"fullUrl": ENC, "request": {"method": "POST", "url": "Encounter"}, "resource": {
        "resourceType": "Encounter", "status": "finished",
        "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"},
        "subject": {"reference": P}, "period": {"start": "2023-01-10T09:00:00-05:00", "end": "2023-01-10T10:00:00-05:00"},
        "identifier": [{"system": "urn:enc", "value": "E1"}]}},
    {"fullUrl": OBS, "request": {"method": "POST", "url": "Observation"}, "resource": {
        "resourceType": "Observation", "status": "final",
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                  "code": "laboratory"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "2339-0", "display": "Glucose"}]},
        "subject": {"reference": P}, "encounter": {"reference": ENC},
        "effectiveDateTime": "2023-01-10T09:30:00-05:00",
        "valueQuantity": {"value": 95, "unit": "mg/dL", "system": "http://unitsofmeasure.org", "code": "mg/dL"}}},
    {"fullUrl": COND, "request": {"method": "POST", "url": "Condition"}, "resource": {
        "resourceType": "Condition",
        "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                       "code": "active"}]},
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category",
                                  "code": "problem-list-item"}]}],
        "code": {"coding": [{"system": "http://snomed.info/sct", "code": "44054006"}]},
        "subject": {"reference": P}, "onsetDateTime": "2015-03", "recordedDate": "2015-04-01",
        "extension": [{"url": "http://hl7.org/fhir/StructureDefinition/condition-assertedDate",
                       "valueDateTime": "2015-02-01"}]}},
    {"fullUrl": PROV, "request": {"method": "POST", "url": "Provenance"}, "resource": {
        "resourceType": "Provenance", "target": [{"reference": COND}, {"reference": OBS}],
        "recorded": "2023-01-10T10:00:00Z",
        "agent": [{"who": {"reference": PRAC}, "onBehalfOf": {"reference": ORG}}]}},
]}
st, b, _ = req(B, "POST", "/", tx)
check(st == 200 and b["type"] == "transaction-response", "transaction accepted (%s)" % st)
if st != 200:
    print(json.dumps(b, indent=1))
    sys.exit(1)
loc = {e["response"]["location"].split("/_history")[0] for e in b["entry"]}
check(all(e["response"]["status"].startswith("201") for e in b["entry"]), "all entries 201")
pid = [l for l in loc if l.startswith("Patient/")][0].split("/")[1]
oid = [l for l in loc if l.startswith("Observation/")][0].split("/")[1]
cid = [l for l in loc if l.startswith("Condition/")][0].split("/")[1]

st, obs, h = req(B, "GET", "Observation/" + oid)
check(obs["subject"]["reference"] == "Patient/" + pid, "urn:uuid reference resolved: " + obs["subject"]["reference"])
check(h.get("ETag") == 'W/"1"', "ETag on read")
st, prov, _ = req(B, "GET", "Provenance?target=Condition/" + cid)
check(prov["total"] == 1, "Provenance target search")

st, s, _ = req(B, "GET", "Condition?patient=%s&_revinclude=Provenance:target" % pid)
check(len(ids(s, "include")) == 1 and ids(s, "include")[0].startswith("Provenance/"), "_revinclude Provenance")
st, s, _ = req(B, "GET", "PractitionerRole?practitioner.identifier=http://hl7.org/fhir/sid/us-npi|123"
                         "&_include=PractitionerRole:practitioner&_include=PractitionerRole:endpoint")
check(s["total"] == 1 and len(ids(s, "include")) == 2, "chain practitioner.identifier + includes")
st, s, _ = req(B, "GET", "PractitionerRole?practitioner.name=careful")
check(s["total"] == 1, "chain practitioner.name")
st, s, _ = req(B, "GET", "PractitionerRole?specialty=208D00000X")
check(s["total"] == 1, "PractitionerRole specialty")
st, s, _ = req(B, "GET", "Patient?name=nunez")
check(s["total"] == 1, "accent-insensitive name search")
st, s, _ = req(B, "GET", "Patient?name:exact=N%C3%BA%C3%B1ez")
check(s["total"] == 1, "name:exact")
st, s, _ = req(B, "GET", "Patient?identifier=urn:mrn|MRN-1")
check(s["total"] == 1, "identifier system|value")
st, s, _ = req(B, "GET", "Patient?birthdate=1970-05-06&name=Zoe")
check(s["total"] == 1, "birthdate+name")
st, s, _ = req(B, "GET", "Patient?organization.name=Good")
check(s["total"] == 1, "chain organization.name without explicit target")
for q, exp in [("gt2015-02-28", 1), ("ge2015-03", 1), ("lt2015-03-01", 0), ("le2015-03-31", 1),
               ("lt2015-04-01", 1), ("gt2015-03-31", 0), ("2015-03", 1), ("2015", 1)]:
    st, s, _ = req(B, "GET", "Condition?patient=%s&onset-date=%s" % (pid, q))
    check(s.get("total") == exp, "Condition onset-date=%s -> %s (got %s)" % (q, exp, s.get("total")))
st, s, _ = req(B, "GET", "Condition?patient=%s&asserted-date=2015-02-01" % pid)
check(s["total"] == 1, "asserted-date extension search")
st, s, _ = req(B, "GET", "Condition?patient=%s&recorded-date=gt2015-03-15" % pid)
check(s["total"] == 1, "recorded-date gt")
st, s, _ = req(B, "GET", "Encounter?patient=%s&date=2023-01-10" % pid)
check(s["total"] == 1, "Encounter date by day")
st, s, _ = req(B, "GET", "Encounter?date=ge2023-01-10T14:00:00Z&patient=" + pid)
check(s["total"] == 1, "Encounter date ge instant within period (UTC conversion)")
st, s, _ = req(B, "GET", "Encounter?date=gt2023-01-10T15:00:01Z&patient=" + pid)
check(s["total"] == 0, "Encounter date gt after end")
st, s, _ = req(B, "GET", "Encounter?identifier=urn:enc|E1")
check(s["total"] == 1, "Encounter identifier")
st, s, _ = req(B, "GET", "Encounter?class=AMB&patient=" + pid)
check(s["total"] == 1, "Encounter class")
st, s, _ = req(B, "GET", "Observation?patient=%s&code=http://loinc.org|2339-0&date=ge2023-01-10" % pid)
check(s["total"] == 1, "Observation code+date")
st, s, _ = req(B, "GET", "Observation?patient=%s&value-quantity=gt90" % pid)
check(s["total"] == 1, "value-quantity gt")
st, s, _ = req(B, "GET", "Observation?patient=%s&_lastUpdated=gt2000-01-01&category=laboratory" % pid)
check(s["total"] == 1, "_lastUpdated")

# POST search
st, s, _ = req(B, "POST", "Observation/_search", ("patient=%s&category=laboratory" % pid).encode(),
               headers={"Content-Type": "application/x-www-form-urlencoded"})
check(st == 200 and s["total"] == 1, "POST _search")

# update / vread / history / delete
st, p, h = req(B, "GET", "Patient/" + pid)
p["gender"] = "other"
st, p2, h = req(B, "PUT", "Patient/" + pid, p, headers={"If-Match": 'W/"1"'})
check(st == 200 and p2["meta"]["versionId"] == "2", "update -> v2")
st, _, _ = req(B, "PUT", "Patient/" + pid, p, headers={"If-Match": 'W/"1"'})
check(st == 412, "stale If-Match -> 412")
st, v1, _ = req(B, "GET", "Patient/%s/_history/1" % pid)
check(st == 200 and v1["gender"] == "female", "vread v1")
st, hist, _ = req(B, "GET", "Patient/%s/_history" % pid)
check(hist["type"] == "history" and hist["total"] == 2, "history-instance")
st, hist, _ = req(B, "GET", "Patient/_history")
check(hist["total"] >= 2, "history-type")
st, pp, _ = req(B, "PATCH", "Patient/" + pid, json.dumps([{"op": "replace", "path": "/gender", "value": "male"}]).encode(),
                headers={"Content-Type": "application/json-patch+json"})
check(st == 200 and pp["gender"] == "male" and pp["meta"]["versionId"] == "3", "JSON patch")
st, _, _ = req(B, "DELETE", "Observation/" + oid)
check(st in (200, 204), "delete")
st, _, _ = req(B, "GET", "Observation/" + oid)
check(st == 410, "read deleted -> 410")
st, _, _ = req(B, "GET", "Observation/does-not-exist")
check(st == 404, "read missing -> 404")
st, _, _ = req(B, "GET", "Observation?patient=%s&code=2339-0" % pid)
st, s, _ = req(B, "GET", "Observation?patient=" + pid)
check(s["total"] == 0, "deleted not in search")

# create + conditional create
st, c, h = req(B, "POST", "DiagnosticReport", {
    "resourceType": "DiagnosticReport", "status": "final",
    "category": [{"coding": [{"system": "http://loinc.org", "code": "LP29684-5"}]}],
    "code": {"coding": [{"system": "http://loinc.org", "code": "18748-4"}]},
    "subject": {"reference": "Patient/" + pid}, "effectiveDateTime": "2023-02-01",
    "identifier": [{"system": "urn:dr", "value": "1"}]})
check(st == 201 and "Location" in h, "create DiagnosticReport 201 + Location")
st, c2, _ = req(B, "POST", "DiagnosticReport", {
    "resourceType": "DiagnosticReport", "status": "final", "code": {"text": "x"},
    "identifier": [{"system": "urn:dr", "value": "1"}]}, headers={"If-None-Exist": "identifier=urn:dr|1"})
check(st == 200 and c2["id"] == c["id"], "conditional create matched")
st, s, _ = req(B, "GET", "DiagnosticReport?patient=%s&category=LP29684-5&date=ge2023-01-01" % pid)
check(s["total"] == 1, "DiagnosticReport patient+category+date")
st, s, _ = req(B, "GET", "DiagnosticReport?patient=%s&status=final,preliminary" % pid)
check(s["total"] == 1, "DiagnosticReport status multipleOr")

# paging
req(B, "POST", "Patient", {"resourceType": "Patient", "name": [{"family": "Second"}]})
st, s, _ = req(B, "GET", "Patient?_count=1")
nxt = [l["url"] for l in s["link"] if l["relation"] == "next"]
check(len(s["entry"]) == 1 and nxt, "paging next link")
if nxt:
    st, s2, _ = req(B, "GET", nxt[0])
    check(st == 200 and len(s2["entry"]) == 1 and s2["entry"][0]["resource"]["id"] != s["entry"][0]["resource"]["id"],
          "follow next link")

# xml
st, x, h = req(B, "GET", "Patient/%s?_format=xml" % pid, raw=True)
check(st == 200 and x.startswith(b"<?xml") and b'<Patient xmlns="http://hl7.org/fhir">' in x, "XML output")

# expand
st, vs, _ = req(B, "GET", "ValueSet/$expand?url=http://hl7.org/fhir/us/core/ValueSet/us-core-narrative-status")
check(st == 200 and vs["expansion"]["total"] == 2, "ValueSet $expand")

# docref
st, d, _ = req(B, "GET", "DocumentReference/$docref")
check(st == 400, "$docref without patient -> 400")

# batch with an error entry
batch = {"resourceType": "Bundle", "type": "batch", "entry": [
    {"request": {"method": "GET", "url": "Patient/" + pid}},
    {"request": {"method": "GET", "url": "Patient/nope"}},
    {"request": {"method": "PUT", "url": "Patient/fixed-id"}, "resource": {"resourceType": "Patient", "id": "fixed-id"}},
]}
st, b, _ = req(B, "POST", "/", batch)
check(st == 200 and [e["response"]["status"][:3] for e in b["entry"]] == ["200", "404", "201"],
      "batch statuses %s" % [e["response"]["status"] for e in b["entry"]])

# failing transaction rolls back
bad = {"resourceType": "Bundle", "type": "transaction", "entry": [
    {"request": {"method": "PUT", "url": "Patient/rollback-me"}, "resource": {"resourceType": "Patient"}},
    {"request": {"method": "PUT", "url": "Patient/x"}, "resource": {"resourceType": "Observation"}},
]}
st, b, _ = req(B, "POST", "/", bad)
st2, _, _ = req(B, "GET", "Patient/rollback-me")
check(st == 400 and st2 == 404, "failed transaction rolled back (%s, %s)" % (st, st2))

st, _, _ = req(B, "GET", "Patient", headers={"Authorization": ""})
check(st == 401, "no token -> 401")
print("FAILURES:", fails)
