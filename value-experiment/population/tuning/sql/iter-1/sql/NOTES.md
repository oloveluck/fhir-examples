# sql arm — notes

## Iteration 1
Baseline (iter-0): 15/15 right, ~6 calls, ~23.5k input tokens/task. Calls went to describe,
hand-written views (one hit "expected a singleton" on code.coding.code), unit checks, retries.

Changed:
- `prepared/` now holds views + SQL tables that apply all conventions up front:
  - `fhir_obs.sof` (one row per Observation coding), `results.sql`: LOINC→measurement map from the
    conventions table (any coding, not just first), void statuses dropped, `value` converted to
    clinic unit (mmol/mol, mmol/L, umol/L, mg/mmol, g/L, lb), `day`/`at` in Arizona time
    (strftime(..., '-7 hours') after SQLite parses the offset; date-only kept as-is),
    effectivePeriod.start used, `issued` for ties. DISTINCT on (id, measurement) so a result with
    two codes of one measurement counts once.
  - `fhir_bp.sof` + `bp.sql`: one row per BP panel (85354-9/55284-4), systolic/diastolic from components.
  - `fhir_rx.sof` + `rx.sql`: MedicationRequest, one row per coding (count DISTINCT id), authoredOn day.
  - `fhir_enc.sof`/`visits.sql`, `fhir_cond.sof`/`dx.sql`: for visit / diagnosis questions — NOT in dev
    data, so untested against truth (they compile and return 0 rows).
    MedicationRequest.medicationReference is not handled (dev data has none).
  - `patients.sof`: all patient ids.
- `prompt.md`: table schemas + SQL templates; aim is 2 calls (query, finish).
- Checked with `scr/check.py` (outside arm): the template query for each of c01–c15 matches truth
  exactly over all patients.

Findings: a patient left out of the finish result scores as false / 0 / none (iter-0 agents
omitted patients and were right). NULL cells were never tried, so the prompt says to drop NULL rows.
Booleans as 1/0 are accepted.
