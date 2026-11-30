# cql arm — notes

## Iteration 1
Baseline (iter-0): 15/15 right, about 22k input tokens and 4.9 calls per task. Every agent began with `describe data/...` (about 3k tokens),
and a lot of tasks needed 1–3 retries for CQL errors (FHIR.string vs String, `sort by` alias, naming `r2`).
Some of the right answers were luck: agents kept only status in {final,amended,corrected}, ignored effectivePeriod,
and compared DateTimes at mixed precision.

Changes:
- `prepared/Clinic.cql` (include as `include Clinic version '1' called C`) does all the conventions: code lists,
  Valid (not entered-in-error/cancelled), Moment (effectiveDateTime, else Period.start, else instant), AZDate
  (shift to -07:00, then take the date), ObsIn/ObsUpTo compared by **Arizona Date** (not DateTime bounds:
  `@...T07:00:00Z in [DateTime(...,0,0,0,0,-7) ...)` gives null because of the precision mismatch), Latest/Earliest
  (sort by moment, then issued), unit converters (use Quantity.code first, then unit), Comp for BP components,
  Rx/RxIn, Visits/VisitsIn, Dx/DxIn/DxUpTo, AgeOn.
- prompt.md: the API, the patterns for each task kind, and "no describe; one query; finish".
- With the library, every dev task is right for every patient (checked with scripts/check.py, which adds a truth
  define to the query and counts misses from the summary).

Not testable on dev data (no Encounter/Condition/Medication resources): Visits status set
(finished, in-progress, arrived, onleave, triaged), Dx needs verificationStatus 'confirmed' (a missing status
does not count), and Rx reads only medicationCodeableConcept (medicationReference is not handled). If the sealed
tasks include these, check the sessions for misses.

CQL engine gotchas: a function call used as a query source needs parentheses `(C.Obs(x)) O`; `sort by` cannot
see the alias (return a Tuple and sort by its fields); `(expr) hours` is invalid (use `n * 1 minute`); decimal
literals can have at most 8 fractional digits; result names `r<digits>` are reserved.

Tools in ../scripts (not part of the arm): q.py runs a .cql file, check.py scores a file on a task, mk.py
rebuilds and scores all 15 reference queries. (Gone in iteration 2.)

## Iteration 2
Iter-1 result: 15/15 right, ~10.2k input tokens, 3 model calls per task (query → read 10 rows → finish).
Every agent's first query was right, so the call spent reading the result was pure cost.

Changes:
- prompt.md: the agent sends `query` (name "a") AND `finish` (name "a", column "A") in ONE message. If finish
  errors (e.g. a CQL compile error → no result "a"), it fixes the query and sends both again. Expected: 1–2 model calls,
  about half the tokens. Risk: no chance to look at the summary before finishing, so a runtime error in cells would be
  finished as is. (`finish` cannot be tested with ./try: it crashes with "cannot re-define a constant", so how it
  handles error cells is unknown. Check the iter-2 sessions: did the finish in the same message see result "a"? How
  many calls per task?)
- prompt.md trimmed; added patterns for latest-in-period (BP systolic), Max/Min/Avg, and Count of Rx.
- Clinic.cql: `Comp` uses `First` instead of `singleton from` (a duplicated component would have raised an error).
- Re-checked c04, c09 and c14 against truth with the new Comp and patterns: every patient right.

Testing: the sandbox blocks inline JSON with braces in ./try, so I used a small python driver outside arm/
(../tcql/cmp.py <task> <file.cql> <column>: appends a truth `case` define and prints OK counts).
Library edge cases checked: a date-only dateTime → that day; the engine takes a time without offset as offset 0.
If iter-2 shows the parallel finish failing (e.g. the calls run concurrently), go back to query-then-finish but keep the trim.

## Iteration 3
Iter-2 result: 15/15 right, 464/464 patients, ~4.6k input tokens per task, ONE model message per task
(query + finish in the same message worked: finish saw result "a"). Every first query was right.
No changes to prompt.md or Clinic.cql: nothing was wrong, and trimming the ~1k-token prompt would save only a few
percent while risking the sealed tasks' other kinds.
Checked with ./try (c09) that patterns no dev task uses compile and give sane values: Avg+Round(…,1) on LDL,
Earliest + Comp Diastolic, Min eGFR < 60 inside Coalesce, Count(distinct Rx days), AgeOn.
Dev data has only Observation/MedicationRequest/Patient (every Rx uses medicationCodeableConcept, intent 'order').
Units seen: mmol/L, umol/L (unit µmol/L), mmol/mol, kg, mg/g, and all are handled. lb, g/L and mg/mmol never appear in dev.
Testing: the sandbox blocks inline JSON in ./try. What works is a python driver (scratch/run.py <task> <file.cql>)
that builds the JSON from a .cql file and calls ./try through subprocess.

## Iteration 4
Iter-3 result (arm unchanged from iter-2): 15/15, 464/464 patients, ~4.6k input tokens. Each agent sent query+finish
in its first message, and its first query was right. No changes again: there were no misses to fix, and trimming the
prompt would put the sealed tasks at risk to save a few hundred tokens.
Ideas I left untried because no dev data can test them: Rx via medicationReference (a [Medication] lookup in Patient
context may return nothing on this engine), and Observations with no value (dataAbsentReason) picked as Latest → null.

## Iteration 5
Iter-4 result (arm unchanged since iter-2): 15/15, 464/464 patients, ~4.6k input tokens, query+finish in one message,
every first query right. Re-read the library against CONVENTIONS.md: the mg/mmol, lb and g/L conversions are there.
The Encounter, Condition and medicationReference gaps still can't be tested on dev data. No changes: nothing needed
fixing, and the prompt has a pattern for every dev task kind (latest value, threshold on latest, any in a period,
count, count with a threshold, distinct days, Rx exists/count).
