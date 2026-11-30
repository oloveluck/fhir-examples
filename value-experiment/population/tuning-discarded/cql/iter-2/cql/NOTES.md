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

## Iteration 2
Iter-1 result: 15/15, 3.0 model calls, ~10.15k input tokens/task (query, finish, empty final turn).
Model calls = tool calls + 1 always, so 3 is the floor for sequential query → finish.

Changed:
- `prompt.md`: the agent now sends `query` (name `a1`) AND `finish` (`a1`, `Answer`) together in its first
  reply (parallel tool calls) → expected 2 model calls (~6.5k tokens). Safe because finish
  (value-experiment/population/tools.rkt) only overwrites answer.json and *refuses* (does not end the task)
  when the named result doesn't exist; a failing query → agent fixes and re-sends query a2 + finish a2.
  Trimmed the prompt ~25%; added `>`/`<=` threshold wording.
- T.cql still there (rm needs approval again). Harmless.
- `./try … finish` crashes (racket re-define error), so finish can't be tested locally.

Check next: did agents issue both calls in one turn, and did finish ever run before query? (If it raced,
the agent just re-calls finish → 3 calls, rightness unaffected.)
Dev data holds only Patient, Observation, MedicationRequest; all times carry offsets (Z / -07:00).
Date-only times would compare null against DayStart → row dropped (untested, none in dev).

Untested (no dev data): Visits/Diagnoses (Encounter status set finished/in-progress/arrived/onleave;
Condition verificationStatus confirmed, recordedDate), medicationReference (not handled), lb/g/L conversion
(code path exists, no data), Dedup (no same-moment duplicates in dev data).
