#!/usr/bin/env python3
"""A mapping-language engine asked one transform at a time, for compare.rkt.

    python3 map_bridge.py agentfhir | fhircraft

It decides nothing: each line of standard input is a job {"id", "map": the map's text,
"structures": [StructureDefinition, ...] (the logical models the map uses), "source"}; each line
written is {"id", "result": the first target's JSON} or {"id", "error": message}.
"""
import json
import sys
import warnings

ENGINE = sys.argv[1]
out = sys.stdout
sys.stdout = sys.stderr
warnings.simplefilter("ignore")

if ENGINE == "agentfhir":
    from agentfhir import FhirContext
    fhir = FhirContext.r4()

    def run(text, structures, source):
        files = {"the.map": text}
        for sd in structures:
            files["StructureDefinition-%s.json" % sd["id"]] = json.dumps(sd)
        return fhir.transform(text, source, project=files)

elif ENGINE == "fhircraft":
    from fhircraft.fhir.mapper import FHIRStructureMapper

    def run(text, structures, source):
        mapper = FHIRStructureMapper("R4")          # a new one a job: a step's models replace the last step's
        mapper.disable_internet_access()
        for sd in structures:
            mapper.register_definition(sd)
        first = mapper.map(text, source)[0]
        return first.model_dump(mode="json", exclude_none=True, by_alias=True) if hasattr(first, "model_dump") else first

else:
    raise SystemExit("unknown engine %s" % ENGINE)

for line in sys.stdin:
    job = json.loads(line)
    try:
        answer = {"id": job["id"], "result": run(job["map"], job["structures"], job["source"])}
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        answer = {"id": job["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:300])}
    out.write(json.dumps(answer, default=str) + "\n")
    out.flush()
