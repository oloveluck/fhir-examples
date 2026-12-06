#!/usr/bin/env python3
"""A FHIRPath engine asked one expression at a time, for fhirpath-suite.rkt (the fhir repository).

    python3 fhirpath_bridge.py agentfhir | fhirpathpy | fhircraft | fhir4ds

It decides nothing: each line of standard input is a job {"id", "expression", "input"} (input: the
path of a JSON resource, or null); each line written is {"id", "values": [{"kind", "text"}, ...]} or
{"id", "error": message}. Which answers are right is the Racket program's to say.
"""
import decimal
import json
import sys

ENGINE = sys.argv[1]
out = sys.stdout
sys.stdout = sys.stderr                             # what a library prints (trace()) is no answer
resources = {}


def resource(path):
    if path is None:
        return None
    if path not in resources:
        with open(path, encoding="utf-8") as f:
            resources[path] = json.load(f)
    return resources[path]


def plain(value):
    """A Python value as its kind and text, as a FHIRPath literal would write it."""
    if isinstance(value, bool):
        return {"kind": "boolean", "text": "true" if value else "false"}
    if isinstance(value, int):
        return {"kind": "integer", "text": str(value)}
    if isinstance(value, (float, decimal.Decimal)):
        return {"kind": "decimal", "text": format(decimal.Decimal(str(value)), "f")}
    if isinstance(value, str):
        return {"kind": "string", "text": value}
    if isinstance(value, (dict, list)):
        return {"kind": "complex", "text": json.dumps(value, sort_keys=True, default=str)[:200]}
    return None


if ENGINE == "agentfhir":
    from agentfhir import FhirContext
    fhir = FhirContext.r4()
    NOTHING = {"resourceType": "Parameters"}        # the client asks for a resource: an empty one

    def evaluate(expression, res):
        return fhir.fhirpath(expression, res if res is not None else NOTHING)

    def shown(value):
        return plain(value) or {"kind": type(value).__name__, "text": str(value)}

elif ENGINE in ("fhirpathpy", "fhir4ds"):
    if ENGINE == "fhirpathpy":
        import fhirpathpy as engine
        from fhirpathpy.models import models
        MODEL = models["r4"]
    else:
        import fhir4ds.fhirpath as engine
        try:
            from fhir4ds.fhirpath.models import models
            MODEL = models["r4"]
        except IsADirectoryError:
            # 0.0.27 as pip installs it: its loader opens every entry of models/stu3 as a file and
            # pip leaves a __pycache__ there. The R4 model is read as that loader reads a folder.
            import os
            folder = os.path.join(os.path.dirname(engine.__file__), "models", "r4")
            MODEL = {}
            for name in os.listdir(folder):
                if name.endswith(".json"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        MODEL[name[:-5]] = json.load(f)

    def evaluate(expression, res):
        return engine.evaluate(res if res is not None else {}, expression, {}, MODEL)

    def shown(value):
        name = type(value).__name__
        kind = {"FP_DateTime": "temporal", "FP_Date": "temporal", "FP_Time": "time", "FP_Quantity": "quantity"}.get(name, name)
        return plain(value) or {"kind": kind, "text": str(value)}

elif ENGINE == "fhircraft":
    from fhircraft.fhir.path import parse_fhirpath

    from fhircraft.fhir.resources import get_fhir_type
    typed = {}                                       # id of a resource read -> its model, or the dict

    def as_model(res):
        """The resource as fhircraft's own class of its type (how the library is meant to be
        asked: over a plain dict it knows no types, so a choice element is not found); the dict
        itself when the class refuses the resource."""
        key = id(res)
        if key not in typed:
            try:
                typed[key] = get_fhir_type(res["resourceType"], "R4").model_validate(res)
            except BaseException as e:
                sys.stderr.write("fhircraft: %s read as a dict (%s)\n" % (res.get("resourceType"), type(e).__name__))
                typed[key] = res
        return typed[key]

    def evaluate(expression, res):
        return parse_fhirpath(expression).values(as_model(res) if res is not None else {})

    def two(n):
        return "%02d" % n

    def shown(value):
        simple = plain(value)
        if simple:
            return simple
        name = type(value).__name__
        d = getattr(value, "__dict__", {})
        if name == "Quantity":
            number = plain(d.get("value")) or {"text": str(d.get("value"))}
            return {"kind": "quantity", "text": "%s '%s'" % (number["text"], d.get("unit"))}
        if name in ("Date", "DateTime", "Time"):
            date = "-".join([str(d["year"])] + [two(d[k]) for k in ("month", "day") if d.get(k) is not None]) if d.get("year") is not None else ""
            parts = [two(d[k]) for k in ("hour", "minute") if d.get(k) is not None]
            if d.get("second") is not None:
                parts.append(two(d["second"]) if isinstance(d["second"], int) else ("%06.3f" % d["second"]))
            time = ":".join(parts)
            zone = ""
            if d.get("hour_shift") is not None:
                zone = "%+03d:%02d" % (d["hour_shift"], abs(d.get("minute_shift") or 0))
            if name == "Time":
                return {"kind": "time", "text": time + zone}
            return {"kind": "temporal", "text": date + (("T" + time + zone) if time else "")}
        if hasattr(value, "model_dump"):             # an element of its typed model: a primitive is its value
            dumped = value.model_dump(mode="json", exclude_none=True)
            return plain(dumped) or {"kind": name, "text": str(dumped)}
        return {"kind": name, "text": str(value)}

else:
    raise SystemExit("unknown engine %s" % ENGINE)

for line in sys.stdin:
    job = json.loads(line)
    try:
        values = evaluate(job["expression"], resource(job["input"]))
        answer = {"id": job["id"], "values": [shown(v) for v in values]}
    except BaseException as e:                       # a parse error, a function it lacks, a crash
        if isinstance(e, KeyboardInterrupt):
            raise
        answer = {"id": job["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:200])}
    out.write(json.dumps(answer) + "\n")
    out.flush()
