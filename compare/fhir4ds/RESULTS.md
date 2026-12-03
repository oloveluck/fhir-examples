# cql against fhir4ds: results (2026-12-03)

Method: README.md. Every number below is printed by `compare.rkt` (`results/2026-12-03/`:
`compare-20.txt`, `compare-200.txt`, fhir4ds's answers as `run_fhir4ds.py` wrote them). One
machine, 4 cores; Racket 9.3 CS; fhir4ds-v2 0.0.27 with DuckDB 2.0.0, Python 3.13.

## Correctness: 190 MADiE cases of four QI-Core 2024 eCQMs

| measure | cases | cql | fhir4ds |
|---|---|---|---|
| Breast Cancer Screening | 58 | 58 | 58 |
| Cervical Cancer Screening | 29 | 29 | 29 |
| Controlling High Blood Pressure | 60 | 60 | 0 |
| Diabetes Glycemic Status > 9% | 43 | 41 | 41 |
| **all** | **190** | **188** | **128** |

- **Controlling High Blood Pressure**: fhir4ds does not compile the measure — `Unknown FHIR resource
  type 'observation-bp' in retrieve [observation-bp]`. The library retrieves QI-Core 4.1.1's
  blood-pressure profile by its class name, `["observation-bp"]`; fhir4ds ships a QI-Core 4.1.1
  schema but its translator does not know that class. Every case of the measure is counted wrong.
- **Diabetes**: both engines miss the same two cases, the two known before the run (their data
  export the HbA1c or GMI as a SNOMED concept where the case describes 9.1%).
- On every other case the two engines agree with MADiE and with each other.
- **As published** (before references to `Patient/Patient-1` were made the case's patient's, see
  README): fhir4ds 117 of 190 — the 11 further misses are Cervical cases whose encounters name
  `Patient/Patient-1`, which fhir4ds, scoping strictly, gives to no one.

## Speed

Compile (each measure's library and its includes, once; cql translates its includes the first
time any measure includes them, so the first measure carries them), and per case (data given,
populations computed, compiled measure reused), seconds:

| measure | cql compile | fhir4ds compile | cql per case (median) | fhir4ds per case (median) |
|---|---|---|---|---|
| Breast | 0.25 | 2.69 | 0.0007 | 1.03 |
| Cervical | 0.01 | 0.65 | 0.0006 | 0.46 |
| Blood pressure | 0.01 | failed | 0.0010 | — |
| Diabetes | 0.01 | 2.21 | 0.0009 | 1.07 |

At scale: every case copied N times under new ids into one population, evaluated at once (fhir4ds:
loaded into DuckDB and one evaluation; cql: records sorted to their patients once, then each
patient evaluated, one thread), seconds. Every copy answered what its case answered, in both
engines, at both sizes.

| measure | patients (N=20) | cql | fhir4ds | patients (N=200) | cql | fhir4ds |
|---|---|---|---|---|---|---|
| Breast | 1,160 | 0.71 | 2.39 | 11,600 | 6.63 | 4.28 |
| Cervical | 580 | 0.26 | 1.06 | 5,800 | 2.52 | 1.96 |
| Blood pressure | 1,200 | 1.04 | failed | 12,000 | 9.88 | failed |
| Diabetes | 860 | 0.64 | 2.55 | 8,600 | 6.12 | 4.96 |

Read: fhir4ds pays about a second for each evaluation whatever its size (a case of one patient
takes 0.5 to 1 s), then little per patient — on Breast, (4.28 − 2.39) s over 10,440 more patients
is 0.18 ms a patient; cql pays almost nothing up front and 0.57 ms a patient. They cross at a few
thousand patients; past that fhir4ds is faster, by about 1.5 times at 10,000. fhir4ds's DuckDB
uses the four cores; cql evaluated patients on one thread.

## What this does and does not say

- One corpus, four measures, 190 cases, one machine, one run each. The 2024 QI-Core content was
  new to fhir4ds here (its own claim, 47/47, is on the 2025 edition); cql's test suite has held
  this corpus at 188 of 190 since 2026-11-08, so it was not new to cql.
- On the measures fhir4ds compiles, the two engines give the same populations on all 130 cases.
  The difference in correctness is one measure fhir4ds cannot compile.
- Found on the way, in this comparison's own method (fixed before the numbers above): copies
  must be renamed per case as well as per copy (ids repeat across cases), and a case's references
  to MADiE's pre-export patient id must be given to the case's patient for strict scoping.
