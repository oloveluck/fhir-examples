# cql against fhir4ds: quality measures, correctness and speed

Two engines that evaluate published quality measures written in CQL:

- **cql** (this family's): CQL translated to ELM, held to the reference translator's ELM, and the
  ELM run by its own evaluator in a Racket process.
- **fhir4ds** (`fhir4ds-v2` 0.0.27 on PyPI, 2026-12-01, AGPL-3.0, Montavon Informatics): CQL
  translated to SQL and run in DuckDB 2.0, helped by its C++ DuckDB extensions.

## The material

`cql/tests/vendor/qicore-2024` (cqframework/ecqm-content-qicore-2024, CC0): four 2024 eCQMs
written against QI-Core 4.1.1 — Breast Cancer Screening, Cervical Cancer Screening, Controlling
High Blood Pressure, Diabetes Glycemic Status > 9% — each with its MADiE test cases (190 in all,
one patient each, with the individual MeasureReport MADiE expects), the CQL of every library the
measures include, and the 47 value sets they declare, with expansions.

fhir4ds reports 47/47 on the 2025 edition of the same repository (ecqm-content-qicore-2025); this
set is the 2024 edition, which neither engine was developed against in this comparison.
cql's own test holds it at 188 of 190.

## Correctness

Each engine is given, for each case: the case's resource files as published (the
MeasureReport left out), the measure's library and its includes from the corpus, the 47 value
sets, and the Measurement Period the case's MeasureReport states. Each answers the case's
populations under its own proportion-scoring rules (cql: `measure-populations`; fhir4ds: its
MeasureReport, `to_measure_report`). A case is right when every population count equals the
expected report's. Scoring is `compare.rkt`; `run_fhir4ds.py` only calls fhir4ds and writes what
it answered.

Known before the run: two Diabetes cases describe a 9.1% result but export the value as a SNOMED
concept (their expected reports follow the description). Found in the first run: twelve Cervical
cases have resources that reference `Patient/Patient-1` (MADiE's id before export) instead of the
case's patient. MADiE evaluates every resource of a case for the case's patient; given the files
as published, fhir4ds scoped them to nobody and left 11 of those cases out of every population,
while cql's own test treats a case's resources as the patient's. So both engines are given each
case with its references to another patient made references to its own patient (`own_patient`,
`own-patient`), and both scope resources to patients strictly. The run on the files as published
is reported beside it.

## Speed

One process per engine, the data read from disk before timing; on one machine, one after the
other, nothing else running.

- **Compile**: each measure's library and includes to the engine's executable form, once.
- **Per case**: a case's data given to the engine and its populations computed, the compiled
  measure reused (cql: data, link, populations; fhir4ds: load into DuckDB, evaluate, report; the
  connection kept per measure and emptied between cases).
- **At scale**: every case of a measure copied N times, each copy's ids and references given a
  suffix naming the case and the copy (`-c3k7`: ids repeat across cases), all copies in one population evaluated at once (fhir4ds: one table, one
  evaluation; cql: the records sorted to their patients once, each patient evaluated). Each
  copy must answer what its original case answered by the same engine. cql is timed twice: on
  one thread, and through `cql/population` on four worker processes (their start, and each one
  translating the libraries and reading the value sets, inside the time).

## Running it

```sh
# fhir4ds in its own environment
python3 -m venv env && env/bin/pip install "fhir4ds-v2[measures]==0.0.27"
env/bin/python run_fhir4ds.py <cql>/tests/vendor/qicore-2024 cases > out/fhir4ds-cases.json
env/bin/python run_fhir4ds.py <cql>/tests/vendor/qicore-2024 scale 20 > out/fhir4ds-scale-20.json
racket compare.rkt <cql>/tests/vendor/qicore-2024 out 20
```
