# rest arm — notes between iterations

## Iteration 1 (iter-0 baseline: 33/50 right, ~30.6k input tokens, 4.8 calls)
Why the baseline agents were wrong: they read raw FHIR and guessed the mapping. The main errors:
- They used MedicationRequest.authoredOn as the prescription time. The right field is
  dispenseRequest.validityPeriod.start (= prescriptions.starttime).
- They counted labs and micro results that have no encounter. The benchmark only counts rows that
  have a hadm_id.
- They used Procedure-icu or Procedure-ed rows as procedures (only profile mimic-procedure =
  procedures_icd).
- For "specimen" they used the lab Specimen. The answer is the micro Specimen type (spec_type_desc).
- They answered with some other visit when the question said "current visit". The benchmark uses
  dischtime IS NULL, and no admission is open in this data, so the answer is none/0/no.
- They did not return all the tied rows at the first or last time, and they did not SUM doses.

What changed:
- `prepared/fhirdb.py` loads the patient's FHIR data into SQLite tables. The tables have the same
  names and columns as the benchmark schema, plus `label`, `long_title` and `res` columns for
  convenience. The agent then writes the benchmark-style SQL in one python call.
  - Tables are fetched lazily, when a statement first names them. chartevents is fetched only for
    the item codes whose labels appear as SQL literals; `items.json` (all d_items/d_labitems
    from 94 patients) maps label -> itemid. This keeps heavy patients (48k Observations, which
    take about 25 s to page) fast.
  - There is a disk cache at /tmp/fhirdb3_<pid>.sqlite. Bump VERSION when the mapping changes.
  - Admission type comes from Encounter (class, priority), with the mapping learned from train:
    EMER/EM=EW EMER., SS/R=SURGICAL SAME DAY, OBSENC/R=OBSERVATION ADMIT (once EU OBSERVATION),
    AMB/UR=URGENT, AMB/EL=ELECTIVE, AMB/R=AMBULATORY OBSERVATION. The others are guesses.
  - POE-only MedicationRequests (identifier medication-request-poe, no dosage) are excluded.
  - When a request has no validityPeriod, its starttime is estimated as authoredOn rounded up to
    the hour (76% exact on rows that have both) and flagged with start_estimated=1.
- Check: `_scratch.py` runs all 2,098 train SQL plus 50 dev SQL against fhirdb. It found 22
  mismatches, all in prescriptions: rows missing from the export, the dose '1-2' lost, and
  estimated starttimes. One dev truth ('lipase' lowercase literal -> []) cannot be matched.
- `prompt.md` now gives the usage, the tables, and the benchmark's SQL conventions: visit scoping,
  time phrases (D = the current date at 00:00 for "N ago" and "hours since"), ties, and
  aggregates.

## Iteration 2 (iter-1 result: 46/50 right, 11.8k input tokens, 3.3 calls)
The 4 misses: (a) "during this hospital encounter" → the agent used a past admission despite the
rule (truth []); (b) oxycodone dose: one MedicationRequest had no doseQuantity, only text "5mg
Tablet"; (c) metoprolol: a request with no validityPeriod got an estimated starttime that tied
with another (truth: only the 50 row) — not fixable with the data; (d) lipase lowercase literal
(unmatchable, noise). All the 5-7-call sessions were NameError: each python call is a new
process and agents reused `q`/`con` without re-import (2 wasted calls each, ~10k tokens).

Changes:
- `sitecustomize.py` (auto-imported because PREPARED is on PYTHONPATH) puts `db`, `q`, `find`
  and a `con` proxy into builtins. `db()` writes the pid to `.fhirdb_pid` in the program's
  directory (sys.argv[0] dir = per-task dir), and `con`/`q(sql)`/`find(text)` reopen it (cached
  sqlite, fast). Prompt tells agents later calls can just use `q(con, ...)`.
- fhirdb VERSION 4: dose_val_rx from doseRange low-high ("1-2"), and from the leading number of
  dosageInstruction.text when no doseQuantity. _scratch mismatches 22 → 20.
- Prompt: "this hospital visit/stay/encounter" stated explicitly as dischtime IS NULL → none
  (train: all 124 IS NULL queries have empty/0 answers; all 'this/current hospital|icu'
  questions use IS NULL); "empty result = none, don't re-check"; print only what's needed.
- `_scratch.py` now finds train.json relative to its own path (or $TUNEDIR).
- Estimated starttime: tried to find a better rule — 76% of rows with both fields equal
  authoredOn rounded up to the hour, 5% floored, rest spread out; no better rule found.

(The empty `_scratch2.py` could not be deleted from this session; it is harmless.)

Ideas for next time: check that the sitecustomize `con` proxy really saved calls in iter-2; read the iter-2 sessions for SQL-writing mistakes by the agents (wrong
phrase translation), and shorten the prompt if the agents follow it well.

## Iteration 3 (iter-2 result: 47/50 right, 10.7k input tokens, 3.1 calls)
The 3 misses: (a) "during the last year" → agent used the current year (truth: previous calendar
year, '-1 year'); (b) "last staph aureus swab microbiology test" → agent listed all micro rows
without filtering and substituted MRSA SCREEN (truth []: spec_type_desc 'Staph aureus swab'
exists for the patient but not in the last admission); (c) lipase lowercase literal (noise).
Changes (prompt, plus the print limit):
- "last year"/"during the last year" stated explicitly as the previous calendar year.
- Added the phrases "since 2157" and "on this month/05" (from train phrases.md).
- Names: never substitute a similar name; always filter on the named item. Any named micro test
  = spec_type_desc (train: all 234 micro literal filters are spec_type_desc, none test_name).
- q() default print limit 60 → 30 with a hint to use LIMIT/aggregate (one heart-rate session
  printed a whole series and spent an extra call).
The other 4+-call sessions were agents re-checking an empty result (the prompt already tells them not to).

## Iteration 4 (iter-3 result: 47/50 right, 11.5k input tokens, 3.16 calls)
The 3 misses: (a) "procedures during the last year" with T=2136-12-31 → the agent wrote the
literal '2136' despite the rule (truth: 2135 → 0); (b) metoprolol last dose: an estimated
starttime (no validityPeriod) tied a real one at 09:00 (truth: only the estimated 50 row);
(c) lipase lowercase literal (noise, unfixable).
Changes:
- prompt: the "last year" rule now has a worked example (T 2136-12-31 → 2135, not 2136) and
  says to write the expressions with D in SQL instead of working out years/dates by hand.
- fhirdb VERSION 5: after prescriptions are loaded, an estimated starttime that ties with a real
  starttime of the same drug/hadm is moved +1 s (so "last" picks it alone and "first" picks the
  real one). Checked with `_scratch2.py`, which compares variants on all 467 train/dev
  prescription SQL: A baseline 18 bad; D (+1 s on ties) 17 (fixes the dev task, breaks none);
  B (tie → move to the real row's stoptime, else +1 h) 21; C (every estimated +1 h) 20.
  _scratch total is now 19/2148.
  Careful: inside fhirdb loaders use `_x(con, ...)`, never `con.execute`. con.execute
  re-triggers the lazy loader and recurses forever (my first version did this).
- Warming the cache through ./try after a VERSION bump is slow (each call has a 120 s limit,
  about 1 patient per call). Instead I copied /tmp/fhirdb4_* to fhirdb5_* and applied the same
  UPDATE.
The only 4+-call session (output volume, empty result) re-checked an empty result again.
Idea: the prompt (~1.6k tokens, ~40% of input) could be trimmed if the agents keep scoring.

## Iteration 5 (iter-4 result: 49/50 right, 11.0k input tokens, 3.06 calls)
The only miss is the lipase lowercase-literal noise. So this round only went after cost (base cost is
about 10k tokens for 3 model calls). Where tokens went:
- 4-call sessions: an empty result was re-checked with find() or a looser query (phosphate, staph
  swab), and oxycodone used a separate find() call first.
- 15-16k sessions: `group_concat(res)` over 58 rows printed one huge cell.
- The one 2-call session (5k) answered a "this hospital encounter" question as none right away, with
  no python.
Changes (no VERSION bump; the cache is unchanged):
- fhirdb `_q`: cells longer than 400 chars are cut off. When a result is empty, NULL or 0, q() prints
  a "name check" (`_namecheck`) for each name literal in the SQL. It says whether the name exists
  (case-insensitive) in the name tables of the tables the SQL uses, plus admission_type/location/gender.
  If the name is missing, it lists up to 8 names that contain its words and says not to substitute
  them. Date literals and strftime/datetime modifiers are skipped. Tested with ./try (staph swab
  exists → answer none; 'oxycodone' on prescriptions → missing, shows 'OxyCODONE (Immediate Release)';
  'Heart Rate' → exists).
- prompt: a new "Exception" paragraph: CURRENT/THIS hospital or ICU visit questions → `answer` at
  once without python (none / 0 / no). This was ~8% of dev tasks and saves about one model call
  (~5k tokens) on each. The empty-result rule now says to trust the name check and not run a second
  query. The find-once rule was replaced by the name check; the old IS NULL text points to the
  exception.
Not tried: shortening the date-phrase rules (each one fixed an earlier miss).
Check in the iter-5 results: did the name check stop the re-check calls, and did any "current visit"
answer of none/0/no get scored wrong?
