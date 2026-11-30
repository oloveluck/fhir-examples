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

## Iteration 2
iter-1 result: 15/15, exactly 2 tool calls (3 model calls: the harness counts one after `finish`,
unavoidable), ~9.8k input tokens/task. Nothing was wrong, so tables in `prepared/` unchanged.
Dev data profile (all 15 tasks): only Patient/Observation/MedicationRequest; units seen %,
mmol/mol, mg/dL, mmol/L, umol/L, kg, mg/g, /min, mL/min/{1.73_m2}; effectiveDateTime + a few
effectivePeriod; local code first on 8 obs; statuses final/entered-in-error/cancelled; rx all
medicationCodeableConcept, intent order. lb / g/L / mg/mmol not seen but handled in results.sql.

Changed: `prompt.md` trimmed (dropped raw-view list, unused columns, repetition) to cut the
per-call prompt; fixed name "a" for the query; threshold-side line extended (`>`, `<=`).
visits/dx still untested against truth (no Encounter/Condition in dev data).
Ideas not tried: emitting query+finish in one model turn (unknown whether harness allows it).

## Iteration 3
iter-2 result: 15/15, 3 model calls, ~6.9k input tokens/task. Per task it was either ~4.3k or
~9.2k with the same prompt and calls, which looks like caching on the harness side and not
something the prompt controls. Tables unchanged. Re-checked dev data: the only units are %, mmol/mol,
mg/dL, mmol/L, umol/L, kg, mg/g, /min, mL/min/{1.73_m2}. lb ([lb_av]), g/L and mg/mmol are converted
in results.sql but have not been seen in the data.

Changed: prompt.md now asks for `query` and `finish` in the SAME first response (parallel tool
calls), so 2 model calls instead of 3. This has NOT been tested: `./try` only runs one call at a time.
Check the iter-3 runs:
- if calls = 2 and still 15/15, keep it.
- if finish failed because it ran before or alongside the query ("no result a"), or answers were
  wrong or empty, go back to the iter-2 wording: "Make exactly two tool calls: one `query` ...,
  then `finish` ...".

## Iteration 4
iter-3 result: 15/15, ~4.3k input tokens/task on every task (iter-2 was a mix of 4.3k and 9.2k).
So the parallel query+finish wording works: the 4.3k tasks in iter-2 were probably the agents that
already made both calls in one turn. "calls of the model" still shows 3, so the harness counts it that way.
Keep the parallel wording.

Changed: prompt.md trimmed again (2626 → 2049 chars) with the same content: shorter intro, table
notes merged, "order by at DESC, issued DESC" put in the table header. Tables unchanged.
Check iter-4: if still 15/15 and tokens are below 4.3k, keep it. If any task is wrong, diff it
against the iter-3 wording; the text removed was only wording, no rules.
Not done: visits/dx are still untested (no Encounter/Condition in dev data); Encounter R5 status
'completed' and NULL answer cells have never been tried.

## Iteration 5
iter-4 result: 15/15, 464/464 patients, ~4.08k input tokens/task (down from 4.3k), 3 model calls.
The trimmed prompt held, so prompt.md and the tables are unchanged this iteration. This is the final
iteration and no edit was worth the risk.
Checked:
- The server is FHIR R4 (`Encounter.actualPeriod` fails to compile), so the `visits` status 'finished' is right.
- The task.json "mess" ids 1–5 all appear in dev and are all handled (time offsets, local code first,
  void statuses, mmol units, Period start).
- `results` grouped by measurement and unit on c05: values come out in clinic units, and conversions
  are applied only where needed.
Still untested: visits/dx against truth (dev data holds no Encounter/Condition), and lb / g/L / mg/mmol inputs.
Possible next step: trim the prompt wording further. The conventions text is fixed and makes up most of the 4k.
