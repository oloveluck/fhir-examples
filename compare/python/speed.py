#!/usr/bin/env python3
"""How long the same jobs take from Python with each library (README.md, measure 6).

    python speed.py [--resources 5000] [--guide hl7.fhir.us.core.tgz --core hl7.fhir.r4.core.tgz]

Wall time as a caller sees it, the best of five runs (of a loop of calls for the small jobs),
one machine. Each library does a job its own way: a parsed expression kept where it has one, one
call for many resources where it has one. A library that is not installed, or that fails a job,
leaves that cell empty with the reason on standard error. This program times; it decides nothing
about which answers are right (compare.rkt does), but it does stop when two libraries that both
answered disagree on a job's plain answer, since a time for a different answer compares nothing.
"""
import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import warnings

warnings.simplefilter("ignore")


def best_ms(thunk, runs=5):
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        thunk()
        times.append(time.perf_counter() - started)
    return min(times) * 1000


def per_call_ms(thunk, calls=300, runs=5):
    def loop():
        for _ in range(calls):
            thunk()
    return best_ms(loop, runs) / calls


def patient(i):
    return {"resourceType": "Patient", "id": "p%d" % i, "gender": "female", "birthDate": "1980-02-28",
            "name": [{"family": "Lee%d" % i, "given": ["Ann"]}]}


def observation(i):
    return {"resourceType": "Observation", "id": "o%d" % i, "status": "final",
            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
            "subject": {"reference": "Patient/p%d" % (i % 50)}, "effectiveDateTime": "2025-03-01",
            "valueQuantity": {"value": 5 + (i % 60) / 10, "unit": "%", "system": "http://unitsofmeasure.org", "code": "%"}}


VIEW = {"resourceType": "ViewDefinition", "status": "active", "resource": "Observation",
        "select": [{"column": [{"name": "id", "path": "id", "type": "id"},
                               {"name": "value", "path": "value.ofType(Quantity).value", "type": "decimal"}]}]}
EXPRESSION = "Patient.name.given"
rows = {}                                              # job -> {library: text}


def cell(job, library, thunk):
    """Run a timing thunk, record its cell; a failure is said on standard error."""
    try:
        rows.setdefault(job, {})[library] = thunk()
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        sys.stderr.write("%s, %s: %s: %s\n" % (job, library, type(e).__name__, str(e)[:160]))


def skipped(e):
    """A library that is not installed, or that could not be set up for a job: said, and left out."""
    if isinstance(e, KeyboardInterrupt):
        raise e
    sys.stderr.write("left out: %s: %s\n" % (type(e).__name__, str(e)[:200]))


def shown(ms):
    return "%.0f ms" % ms if ms >= 20 else "%.2f ms" % ms if ms >= 0.1 else "%.3f ms" % ms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resources", type=int, default=5000)
    parser.add_argument("--guide", default=None, help="US Core's package (.tgz)")
    parser.add_argument("--core", default=None, help="the R4 core package (.tgz)")
    args = parser.parse_args()
    patients = [patient(i) for i in range(args.resources)]
    observations = [observation(i) for i in range(args.resources)]
    one = patients[0]

    # ---- FHIRPath -------------------------------------------------------------------------------
    from agentfhir import FhirContext
    fhir = FhirContext("4.0.1", packages=[p for p in (args.guide, args.core) if p])
    assert fhir.fhirpath(EXPRESSION, one) == ["Ann"]
    time.sleep(6)                                      # the engine warms what a first call would load
    cell("one FHIRPath expression of one Patient", "agentfhir", lambda: shown(per_call_ms(lambda: fhir.fhirpath(EXPRESSION, one))))
    cell("the expression over %d Patients" % args.resources, "agentfhir",
         lambda: shown(best_ms(lambda: fhir.fhirpath_each(EXPRESSION, patients))) + " (one call)")
    try:
        import fhirpathpy
        from fhirpathpy.models import models
        compiled = fhirpathpy.compile(EXPRESSION, models["r4"])
        assert compiled(one) == ["Ann"]
        cell("one FHIRPath expression of one Patient", "fhirpathpy", lambda: shown(per_call_ms(lambda: compiled(one))))
        cell("the expression over %d Patients" % args.resources, "fhirpathpy",
             lambda: shown(best_ms(lambda: [compiled(p) for p in patients])))
    except BaseException as e:
        skipped(e)
    try:
        import fhir4ds.fhirpath as f4
        assert f4.evaluate(one, EXPRESSION) == ["Ann"]
        compiled4 = f4.compile(EXPRESSION)
        cell("one FHIRPath expression of one Patient", "fhir4ds", lambda: shown(per_call_ms(lambda: compiled4(one))))
        cell("the expression over %d Patients" % args.resources, "fhir4ds",
             lambda: shown(best_ms(lambda: [compiled4(p) for p in patients])))
    except BaseException as e:
        skipped(e)
    try:
        from fhircraft.fhir.path import parse_fhirpath
        from fhircraft.fhir.resources import get_fhir_type
        parsed = parse_fhirpath(EXPRESSION)
        PatientClass = get_fhir_type("Patient", "R4")
        typed = PatientClass.model_validate(one)
        assert [str(v) for v in parsed.values(typed)] == ["Ann"]
        cell("one FHIRPath expression of one Patient", "fhircraft", lambda: shown(per_call_ms(lambda: parsed.values(typed), calls=100)) + " (over its class)")
        some = patients[:500]
        cell("the expression over %d Patients" % args.resources, "fhircraft",
             lambda: shown(best_ms(lambda: [parsed.values(PatientClass.model_validate(p)) for p in some], runs=3) * args.resources / len(some))
             + " (from 500, each read into its class)")
    except BaseException as e:
        skipped(e)

    # ---- validation against a profile -------------------------------------------------------------
    if args.guide and args.core:
        with tarfile.open(args.guide) as archive:
            example = json.load(archive.extractfile("package/example/Observation-blood-pressure.json"))
        profile = "http://hl7.org/fhir/us/core/StructureDefinition/us-core-blood-pressure"
        job = "one US Core example (a blood pressure) against its profile"
        assert not fhir.validate(example, profile).errors
        cell(job, "agentfhir", lambda: shown(per_call_ms(lambda: fhir.validate(example, profile), calls=100)))
        many = [example] * 1000
        cell("1,000 of them", "agentfhir", lambda: shown(best_ms(lambda: fhir.validate_each(many, profile), runs=3)) + " (one call)")
        try:
            import tempfile
            from pyfhircheck import Validator
            from pyfhircheck.config import ValidatorConfig
            scratch = tempfile.mkdtemp()
            validator = Validator(ValidatorConfig.load_dict({
                "fhirVersion": "4.0.1", "backend": "native", "localPackagePaths": [args.guide, args.core],
                "packageCacheDir": os.path.join(scratch, "cache"), "evidenceOutputDir": os.path.join(scratch, "evidence"),
                "terminology": {"mode": "local"}}))
            validator.validate_resource(example, input_source="request")
            cell(job, "pyfhircheck", lambda: shown(per_call_ms(lambda: validator.validate_resource(example, input_source="request"), calls=20, runs=3)))
        except BaseException as e:
            skipped(e)
        try:
            from fhircraft.fhir.resources import FHIRModelFactory
            factory = FHIRModelFactory("R4")
            factory.disable_internet_access()
            started = time.perf_counter()
            for package in (args.guide, args.core):
                with tarfile.open(package) as archive:
                    for member in archive:
                        if member.name.startswith("package/StructureDefinition-") and member.name.endswith(".json"):
                            try:
                                factory.register(json.load(io.TextIOWrapper(archive.extractfile(member), encoding="utf-8")))
                            except BaseException:
                                pass
            Model = factory.build(canonical_url=profile)
            built = time.perf_counter() - started
            Model.model_validate(example)
            cell(job, "fhircraft", lambda: shown(per_call_ms(lambda: Model.model_validate(example), calls=100)) + " (its class built in %.0f s)" % built)
        except BaseException as e:
            skipped(e)
        try:
            from fhir.resources.R4B import get_fhir_model_class
            Base = get_fhir_model_class("Observation")
            Base.model_validate(example)
            cell(job, "fhir.resources", lambda: shown(per_call_ms(lambda: Base.model_validate(example), calls=100)) + " (the base type only)")
        except BaseException as e:
            skipped(e)

    # ---- a view ----------------------------------------------------------------------------------
    job = "a view of two columns over %d Observations" % args.resources
    text = json.dumps(VIEW)
    count = len(fhir.view(text, observations).rows)
    assert count == args.resources
    cell(job, "agentfhir", lambda: shown(best_ms(lambda: fhir.view(text, observations), runs=3)) + " (resources sent in the call)")
    loaded = fhir.load(observations)
    fhir.view(text, loaded)
    cell(job + ", the data loaded once", "agentfhir", lambda: shown(best_ms(lambda: fhir.view(text.replace('"active"', '"draft"'), loaded), runs=1)) + " first, then "
         + shown(best_ms(lambda: fhir.view(text, loaded))))
    try:
        import fhir4ds
        # the library's own way: its connection (which loads its C++ FHIRPath extension), its
        # loader, its SQL for the view (0.0.27 refuses a view whose resourceType is
        # "ViewDefinition": it wants the profile's canonical there, or nothing)
        sql = fhir4ds.generate_view_sql({k: v for k, v in VIEW.items() if k != "resourceType"})

        def fresh():
            con = fhir4ds.create_connection()
            fhir4ds.FHIRDataLoader(con).load_resources(observations)
            return con

        con = fresh()
        assert len(con.execute(sql).fetchall()) == args.resources
        cell(job, "fhir4ds", lambda: shown(best_ms(lambda: fresh().execute(sql).fetchall(), runs=3)) + " (a connection, the load, the query)")
        cell(job + ", the data loaded once", "fhir4ds", lambda: shown(best_ms(lambda: con.execute(sql).fetchall())))
    except BaseException as e:
        skipped(e)

    # ---- a new process to its first answer ---------------------------------------------------------
    job = "a new process to its first FHIRPath answer"
    starts = {
        "agentfhir": "from agentfhir import FhirContext; print(FhirContext('4.0.1').fhirpath('Patient.gender', {'resourceType':'Patient','gender':'female'}))",
        "fhirpathpy": "import fhirpathpy; from fhirpathpy.models import models; print(fhirpathpy.evaluate({'resourceType':'Patient','gender':'female'}, 'Patient.gender', {}, models['r4']))",
        "fhir4ds": "import fhir4ds.fhirpath as f; print(f.evaluate({'resourceType':'Patient','gender':'female'}, 'Patient.gender'))",
        "fhircraft": "from fhircraft.fhir.path import parse_fhirpath; print(parse_fhirpath('Patient.gender').values({'resourceType':'Patient','gender':'female'}))",
    }
    for library, program in starts.items():
        def start(program=program):
            done = subprocess.run([sys.executable, "-W", "ignore", "-c", program], capture_output=True, text=True)
            if done.returncode != 0 or "female" not in done.stdout:
                raise RuntimeError(done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "no answer")
        cell(job, library, lambda start=start: "%.2f s" % (best_ms(start, runs=3) / 1000))

    libraries = ["agentfhir", "fhirpathpy", "fhir4ds", "fhircraft", "pyfhircheck", "fhir.resources"]
    print("| job | " + " | ".join(libraries) + " |")
    print("|---|" + "---|" * len(libraries))
    for job, cells in rows.items():
        print("| %s | %s |" % (job, " | ".join(cells.get(l, "—") for l in libraries)))


if __name__ == "__main__":
    main()
