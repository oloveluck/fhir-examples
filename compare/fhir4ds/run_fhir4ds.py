"""Run fhir4ds over the QI-Core 2024 measures' MADiE cases and write what it answered.

    python run_fhir4ds.py <qicore-2024 dir> cases          > fhir4ds-cases.json
    python run_fhir4ds.py <qicore-2024 dir> scale <N>      > fhir4ds-scale-<N>.json

This program only calls fhir4ds and records its answers and timings; whether an answer is right
is decided in compare.rkt. `cases`: each case evaluated on its own (one DuckDB connection per
measure, emptied between cases, the compiled measure reused). `scale N`: every case of a measure
copied N times with every id and reference suffixed by case and copy ("-c3k7"), all of them loaded into one table and
the measure evaluated once.
"""
import json
import logging
import pathlib
import re
import sys
import time

import fhir4ds
from fhir4ds.cql.loader.fhir_loader import FHIRDataLoader
from fhir4ds.dqm import MeasureEvaluator

logging.disable(logging.WARNING)

LIBRARIES = "elm-corpus/ecqm-content-qicore-2024"


def cases_of(root, measure):
    """[(case id, [resources], expected MeasureReport)] in case-id order."""
    out = []
    for d in sorted(p for p in (root / "tests" / measure).iterdir() if p.is_dir()):
        resources, report = [], None
        for f in sorted(d.iterdir()):
            if f.suffix != ".json":
                continue
            r = json.loads(f.read_text())
            if r.get("resourceType") == "MeasureReport":
                report = r
            else:
                resources.append(r)
        out.append((d.name, own_patient(resources), report))
    return out


def own_patient(resources):
    """The case's references to another patient made references to its own (README: MADiE
    evaluates every resource of a case for the case's patient; some name `Patient/Patient-1`)."""
    pid = next(r["id"] for r in resources if r.get("resourceType") == "Patient")
    other = re.compile(r'("reference"\s*:\s*"Patient/)(?!' + re.escape(pid) + r'")[^"]+(")')
    return [json.loads(other.sub(lambda m: m.group(1) + pid + m.group(2), json.dumps(r))) for r in resources]


def populations(report):
    """{population code: count} of a MeasureReport's first group."""
    group = (report.get("group") or [{}])[0]
    return {p["code"]["coding"][0]["code"]: p.get("count", 0) for p in group.get("population", [])}


def compiled(ev, root, measure_name, measure, period):
    lib = root / LIBRARIES
    return ev.compile_measure(
        measure_bundle=measure,
        cql_library_path=str(lib / f"{measure_name}.cql"),
        parameters={"Measurement Period": period},
        include_paths=[str(lib)],
        valueset_paths=[str(root / "valueset")],
    )


def raw_row(frame, rec):
    """A patient's row of the evaluation's table: each population define's value, as a boolean."""
    def truth(v):
        try:
            return bool(v is True or v == True)  # numpy booleans; None, NaN and NA are not true
        except (TypeError, ValueError):
            return False
    return {c: truth(rec[c]) for c in frame.columns if c != "patient_id"}


def report_of(ev, result, period, kind="summary"):
    return ev.to_measure_report(result, period_start=period[0], period_end=period[1], report_type=kind)


def run_cases(root):
    out = []
    for mfile in sorted((root / "measure").iterdir()):
        name = mfile.stem
        measure = json.loads(mfile.read_text())
        cases = cases_of(root, name)
        con = fhir4ds.create_connection()
        loader = FHIRDataLoader(con)
        ev = MeasureEvaluator(con)
        compiled_by_period, compile_seconds = {}, []
        for case, resources, expected in cases:
            period = (expected["period"]["start"], expected["period"]["end"])
            row = {"measure": name, "case": case}
            try:
                if period not in compiled_by_period:
                    t = time.perf_counter()
                    compiled_by_period[period] = compiled(ev, root, name, measure, period)
                    compile_seconds.append(time.perf_counter() - t)
                loader.clear()
                t0 = time.perf_counter()
                loader.load_resources(resources)
                t1 = time.perf_counter()
                result = ev.execute_compiled_measure(compiled_by_period[period])
                report = report_of(ev, result, period)
                t2 = time.perf_counter()
                frame = result.dataframe
                raw = [raw_row(frame, rec) for _, rec in frame.iterrows()]
                row.update(actual=populations(report), raw=raw[0] if len(raw) == 1 else raw,
                           load_seconds=t1 - t0, evaluate_seconds=t2 - t1)
            except Exception as exc:  # an engine failure is an answer: recorded, scored as wrong
                row.update(error=f"{type(exc).__name__}: {exc}"[:500])
            out.append(row)
        out.append({"measure": name, "compile_seconds": compile_seconds})
        con.close()
    return out


SUFFIXED = re.compile(r'("(?:id|reference)"\s*:\s*")([^"]+)(")')


def copy_of(resources, tag):
    """The resources with every id and every reference suffixed '-<tag>' (absolute urls aside).

    A tag names the case and the copy (`c3k7`): ids repeat across cases (many have an
    `Encounter-6`), so a suffix of the copy alone would make two cases' resources one."""
    def step(m):
        value = m.group(2)
        return m.group(1) + (value if value.startswith(("http", "urn:")) else f"{value}-{tag}") + m.group(3)
    return [json.loads(SUFFIXED.sub(step, json.dumps(r))) for r in resources]


def run_scale(root, n):
    out = []
    for mfile in sorted((root / "measure").iterdir()):
        name = mfile.stem
        measure = json.loads(mfile.read_text())
        cases = cases_of(root, name)
        periods = {(c[2]["period"]["start"], c[2]["period"]["end"]) for c in cases}
        if len(periods) != 1:
            out.append({"measure": name, "error": f"cases name {len(periods)} periods"})
            continue
        period = periods.pop()
        rows, patient_case = [], {}
        for i, (case, resources, _) in enumerate(cases):
            for k in range(n):
                copied = copy_of(resources, f"c{i}k{k}")
                for r in copied:
                    if r.get("resourceType") == "Patient":
                        patient_case[r["id"]] = case
                rows.extend(copied)
        con = fhir4ds.create_connection()
        loader = FHIRDataLoader(con)
        ev = MeasureEvaluator(con)
        t0 = time.perf_counter()
        try:
            comp = compiled(ev, root, name, measure, period)
        except Exception as exc:  # recorded as the engine's answer for the measure
            out.append({"measure": name, "error": f"{type(exc).__name__}: {exc}"[:500]})
            con.close()
            continue
        t1 = time.perf_counter()
        loader.load_resources(rows)
        t2 = time.perf_counter()
        result = ev.execute_compiled_measure(comp)
        t3 = time.perf_counter()
        report = report_of(ev, result, period, "subject-list")
        t4 = time.perf_counter()
        # each patient's populations, from the evaluation's own table and the measure's mapping
        frame = result.dataframe
        per_patient = {}
        for _, rec in frame.iterrows():
            per_patient[rec["patient_id"]] = raw_row(frame, rec)
        out.append({"measure": name, "copies": n, "patients": len(patient_case),
                    "resources": len(rows), "compile_seconds": t1 - t0, "load_seconds": t2 - t1,
                    "evaluate_seconds": t3 - t2, "report_seconds": t4 - t3,
                    "summary": populations(report), "patient_case": patient_case,
                    "raw": per_patient})
        con.close()
    return out


def main(argv):
    root = pathlib.Path(argv[1])
    if argv[2] == "cases":
        rows = run_cases(root)
    elif argv[2] == "scale":
        rows = run_scale(root, int(argv[3]))
    else:
        raise SystemExit(__doc__)
    from importlib.metadata import version
    json.dump({"engine": "fhir4ds", "version": version("fhir4ds-v2"), "rows": rows}, sys.stdout)


if __name__ == "__main__":
    main(sys.argv)
