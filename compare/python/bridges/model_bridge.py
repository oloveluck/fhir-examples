#!/usr/bin/env python3
"""A library's class for a profile asked to read a resource and write it back, for compare.rkt.

    python3 model_bridge.py agentfhir | fhircraft | fhir.resources  PACKAGE.tgz ...

It decides nothing: each line of standard input is a job {"id", "profile": canonical, "resource"};
each line written is {"id", "written": the JSON the object writes} or {"id", "error": message,
"stage": "class" | "read" | "write"} (the class did not build, it refused the resource, or the
object did not write).
"""
import io
import json
import sys
import tarfile
import warnings

LIBRARY, PACKAGES = sys.argv[1], sys.argv[2:]
out = sys.stdout
sys.stdout = sys.stderr
warnings.simplefilter("ignore")

if LIBRARY == "agentfhir":
    from agentfhir import FhirContext
    fhir = FhirContext("4.0.1", packages=PACKAGES)

    def make(profile, resource):
        return fhir.model(profile, validate=False)   # the class alone: the engine's validation is measure 3

    def write(obj):
        return obj.model_dump()

elif LIBRARY == "fhircraft":
    from fhircraft.fhir.resources import FHIRModelFactory
    factory = FHIRModelFactory("R4")
    factory.disable_internet_access()
    for package in PACKAGES:
        with tarfile.open(package) as archive:
            for member in archive:
                if member.name.startswith("package/StructureDefinition-") and member.name.endswith(".json"):
                    try:
                        factory.register(json.load(io.TextIOWrapper(archive.extractfile(member), encoding="utf-8")))
                    except BaseException as e:
                        sys.stderr.write("fhircraft: %s not registered (%s)\n" % (member.name, type(e).__name__))

    def make(profile, resource):
        return factory.build(canonical_url=profile)

    def write(obj):
        return json.loads(obj.model_dump_json(exclude_none=True, by_alias=True))

elif LIBRARY == "fhir.resources":
    from fhir.resources.R4B import get_fhir_model_class

    def make(profile, resource):
        return get_fhir_model_class(resource["resourceType"])

    def write(obj):
        return json.loads(obj.model_dump_json(exclude_none=True))

else:
    raise SystemExit("unknown library %s" % LIBRARY)

classes = {}
for line in sys.stdin:
    job = json.loads(line)
    stage = "class"
    try:
        key = (job["profile"], job["resource"]["resourceType"])
        if key not in classes:
            try:
                classes[key] = make(job["profile"], job["resource"])
            except BaseException as e:
                classes[key] = e
        if isinstance(classes[key], BaseException):
            raise classes[key]
        stage = "read"
        obj = classes[key].model_validate(job["resource"])
        stage = "write"
        answer = {"id": job["id"], "written": write(obj)}
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        answer = {"id": job["id"], "stage": stage, "error": "%s: %s" % (type(e).__name__, str(e)[:300])}
    out.write(json.dumps(answer, default=str) + "\n")
    out.flush()
