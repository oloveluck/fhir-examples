#!/usr/bin/env python3
"""A validator asked one resource at a time, for compare.rkt.

    python3 validate_bridge.py agentfhir | pyfhircheck | fhircraft | fhir.resources  PACKAGE.tgz ...

The packages are the guide's and what it depends on, the guide first. It decides nothing: each
line of standard input is a job {"id", "profile": canonical, "resource"} (the resource claims the
profile in meta.profile); each line written is {"id", "valid": true|false} — whether the library
reported no error — or {"id", "error": message} when it could not be asked at all.
"""
import io
import json
import os
import sys
import tarfile
import tempfile
import warnings

LIBRARY, PACKAGES = sys.argv[1], sys.argv[2:]
out = sys.stdout
sys.stdout = sys.stderr
warnings.simplefilter("ignore")


class NoVerdict(Exception):
    """The library could not be asked (a class that does not build), which is no verdict."""


if LIBRARY == "agentfhir":
    from agentfhir import FhirContext
    fhir = FhirContext("4.0.1", packages=PACKAGES)

    def valid(profile, resource):
        return not fhir.validate(resource, profile).errors

elif LIBRARY == "pyfhircheck":
    from pyfhircheck import Validator
    from pyfhircheck.config import ValidatorConfig
    scratch = tempfile.mkdtemp()
    validator = Validator(ValidatorConfig.load_dict({
        "fhirVersion": "4.0.1", "backend": "native", "localPackagePaths": PACKAGES,
        "packageCacheDir": os.path.join(scratch, "cache"), "evidenceOutputDir": os.path.join(scratch, "evidence"),
        "terminology": {"mode": "local"}}))

    def valid(profile, resource):
        return not list(validator.validate_resource(resource, input_source="request").errors)

elif LIBRARY == "fhircraft":
    import pydantic
    from fhircraft.fhir.resources import FHIRModelFactory
    factory = FHIRModelFactory("R4")
    factory.disable_internet_access()
    # Every StructureDefinition of the guide and of what it depends on, from the local packages.
    # (The library's own loader, register_package("hl7.fhir.us.core", "9.0.0"), was tried first:
    # it downloads the guide and stops in its own check of one of its definitions.)
    for package in PACKAGES:
        with tarfile.open(package) as archive:
            for member in archive:
                if member.name.startswith("package/StructureDefinition-") and member.name.endswith(".json"):
                    try:
                        factory.register(json.load(io.TextIOWrapper(archive.extractfile(member), encoding="utf-8")))
                    except BaseException as e:
                        sys.stderr.write("fhircraft: %s not registered (%s)\n" % (member.name, type(e).__name__))
    classes = {}

    def valid(profile, resource):
        if profile not in classes:
            try:
                classes[profile] = factory.build(canonical_url=profile)
            except BaseException as e:
                classes[profile] = NoVerdict("the class of %s does not build: %s: %s" % (profile, type(e).__name__, str(e)[:200]))
        model = classes[profile]
        if isinstance(model, NoVerdict):
            raise model
        try:
            model.model_validate(resource)
            return True
        except pydantic.ValidationError:
            return False

elif LIBRARY == "fhir.resources":
    import pydantic
    from fhir.resources.R4B import get_fhir_model_class     # its R4 classes are R4B's (4.3.0)

    def valid(profile, resource):
        try:
            get_fhir_model_class(resource["resourceType"]).model_validate(resource)
            return True
        except pydantic.ValidationError:
            return False

else:
    raise SystemExit("unknown library %s" % LIBRARY)

for line in sys.stdin:
    job = json.loads(line)
    try:
        answer = {"id": job["id"], "valid": bool(valid(job["profile"], job["resource"]))}
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        answer = {"id": job["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:300])}
    out.write(json.dumps(answer) + "\n")
    out.flush()
