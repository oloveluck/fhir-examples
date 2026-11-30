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

## Iteration 3
Iter-2 result: 15/15, 3 model calls (the harness always counts one after finish), ~4.53k input tokens/task.
That is down from 10.15k, so the parallel query+finish in the first reply works. The sql arm reached ~4.08k
with a ~1.9k-char prompt, so what's left to cut is prompt length.

Changed:
- `prompt.md` cut from ~3.3k to ~2.3k chars. It keeps the same rules, the same patterns (now in one code block) and
  the same traps; the explanatory prose is gone. Name "a1", redo as "a2".
- `Clinic.cql`: new `AZ(t)`. A date-only time (no hour) becomes midnight of that Arizona day (-07:00).
  Before, a date-only time compared as null against DayStart, so `Between` dropped the row silently. I tested
  this on literals. AZ is applied to Observation effective, authoredOn, Encounter start, and Condition recorded/onset.
  Dev data has no date-only times, so this only adds safety for the sealed tasks.
- `scr/check.py` (outside arm, doesn't count) runs the reference expression for each dev task with the truth
  embedded and compares them. All 15 match over every patient (compare decimals numerically, not as strings).
- T.cql: rm still needs approval; it's harmless.

Next: if still 15/15, think about trimming more. The conventions text is fixed and is most of the tokens.
Still untested: Visits/Diagnoses against truth (no Encounter/Condition in dev; they run and return 0/false),
medicationReference, and lb/g/L conversion.

## Iteration 4
Iter-3 result: 15/15, 3 calls, ~4.22k input tokens/task. The only lever left is prompt length, because 3 calls is the floor.

Changed:
- `prompt.md` cut from ~2.3k to ~2.0k chars. The header is now `library Q` / `using FHIR version '4.0.1'` / `include Clinic` /
  `context Patient`, with no versions and no FHIRHelpers include. I checked that it runs. Dropping `using FHIR` fails with
  "no Patient context". Also dropped the `Clinic.Plain` mention, the `not (x in …)` trap and 3 redundant example lines.
- `scr/chk.py` (outside arm) runs each dev task's reference expression with the truth embedded as a CASE on Patient.id
  and prints the summary of the Ok column. All 15 match with the new header.
- T.cql: rm still needs approval. Harmless.

Dev data covers all 5 mess kinds (local code first, void status, units, offsets, period/issued). Units seen: only
mmol/mol, mmol/L, umol/L besides clinic units. No lb or g/L in dev, so those paths are still untested.
Not done: shorter names (`include Clinic called C`), which would save only a few output tokens.
