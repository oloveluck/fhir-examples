# cql arm — tuning notes

## Iteration 1
Baseline (iter-0): 15/15 right, 4.8 calls, ~20k input tokens/task. Waste came from `describe data/Observation`
(~5k chars re-read every later call) and CQL parse-error retries (c02: `let` placement, `x not in {…}`;
c04/c10: several exploratory queries).

Changed:
- `prepared/Clinic.cql`: a library that applies every convention. Measurement lists (`Clinic."HbA1c"`,
  `"LDL"`, `"BP"`, …) of rows `Tuple{id, taken, issued, value, sys, dia}`, value already in the clinic unit
  (unit detected by substring of unit|code: 'mol', 'g/L', 'lb'); any coding matches (local code first);
  entered-in-error/cancelled dropped; effectivePeriod → start; `Dedup` drops a row if another has the same
  `taken` and a later `issued`. `Rx(codes)`, `Visits(codes)`, `Diagnoses(codes)`, `Plain(codes)`.
  Selectors `OnOrBefore`, `Between` (Arizona days via DateTime(...,-7)), `Latest` (sort by taken, issued),
  `Days` (distinct AZ days via ms since an AZ-midnight anchor).
- `prompt.md`: tells the agent to skip describe and write one query with a single `Answer` define, with
  patterns for each question shape seen, plus the engine's syntax traps.
- Verified: every dev task answered 15/15 by a one-line `Answer` (checked with truth embedded in CQL,
  reading the population summary, since `./try describe` paging ignores offset).

Engine quirks found (they are in the prompt):
- A function call as a query source needs its own parentheses: `(F(x)) R where …`. `F(x) R` = parse error.
- String `contains` is list membership → "In: not a list or interval". Use `PositionOf(part, s) >= 0`.
- A library that fails to translate shows up as "library X not found" on include.

`prepared/T.cql` is a leftover test library (deleting it needed approval I didn't get); it's harmless, so delete it if you can.

Untested (no dev data): Visits/Diagnoses (Encounter status set finished/in-progress/arrived/onleave;
Condition verificationStatus confirmed, recordedDate), medicationReference (not handled), lb/g/L conversion
(code path exists, no data), Dedup (no same-moment duplicates in dev data).
