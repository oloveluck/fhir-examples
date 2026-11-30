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

Ideas for next time: read the iter-1 sessions for SQL-writing mistakes by the agents (wrong
phrase translation), and shorten the prompt if the agents follow it well.
