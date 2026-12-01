#!/usr/bin/env python3
"""Check that the conforming cases of each version use every code of every
list, give and leave out every optional item, and that the faulty cases
break every requirement the judge in make_cases.py knows."""
import json
import os

import make_cases as M

here = os.path.dirname(os.path.abspath(__file__))


def walk(x, used):
    if isinstance(x, dict):
        if "system" in x and "code" in x:
            used.add((x["system"], x["code"]))
        for y in x.values():
            walk(y, used)
    elif isinstance(x, list):
        for y in x:
            walk(y, used)


for v in (1, 2, 3):
    cs = json.load(open(os.path.join(here, "v%d" % v, "cases.json")))
    ok = [c["resource"] for c in cs if c["conforms"]]
    used = set()
    for r in ok:
        walk(r, used)
    lists = {"blood-group": M.BLOOD_GROUP, "screening-type": M.SCREENING_TYPE,
             "screening-outcome": M.SCREENING_OUTCOME, "deferral-reason": M.deferral_list(v),
             "donation-type": M.DONATION_TYPE, "donor-reaction": M.DONOR_REACTION}
    miss = [(n, c) for n, l in lists.items() for c, _ in l if (M.CS + n, c) not in used]
    P = [r for r in ok if r["resourceType"] == "Patient"]
    O = [r for r in ok if r["resourceType"] == "Observation"]
    S = [r for r in ok if r["resourceType"] == "Procedure"]
    opt = {
        "national id": [any(i["system"] == M.NAT_ID for i in r["identifier"]) for r in P],
        "telecom": ["telecom" in r for r in P],
        "blood group": ["extension" in r for r in P],
        "given": ["given" in r["name"][0] for r in P],
        "deferral reason": ["extension" in r for r in O],
        "temperature": [len(r["component"]) == 5 for r in O],
        "statusReason": ["statusReason" in r for r in S],
        "complication": ["complication" in r for r in S],
    }
    bad_opt = [k for k, x in opt.items() if not (any(x) and not all(x))]
    faults = [M.judge(c["resource"], v)[0] for c in cs if not c["conforms"]]
    print("v%d: codes not used: %s; optional items not both ways: %s; %d distinct requirements broken"
          % (v, miss or "none", bad_opt or "none", len(set(faults))))
