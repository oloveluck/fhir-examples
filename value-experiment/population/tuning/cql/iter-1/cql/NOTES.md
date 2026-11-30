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
rebuilds and scores all 15 reference queries.
