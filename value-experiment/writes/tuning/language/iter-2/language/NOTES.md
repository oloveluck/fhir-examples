# language arm — notes

## Iteration 1 (baseline iter-0: 19/20 right, 26.7k input tokens, 5.8 calls)

What went wrong in iter-0:
- b005 (the only miss): "Weight …, HR …, temp …, BP … at 09:20". The agent put 09:20 only on the BP.
  The truth puts the time on every measurement in the list. The prompt now says a date or time
  written with a list applies to all of it.
- Wasted calls:
  - `valueQuantity = 225 'mg/dL'` without a display unit fails the clinic check (b003, b012).
  - `InstanceOf:` on an `Observation/<id>` update instance is refused (b008, b015, b018).
  - `Observation?…&date=YYYY-MM-DD` returned 0 every time (it does not match these records), so
    agents re-queried.
  - Separate Patient / Observation lookups, done per patient.

Changes:
- `prepared/clinic.fsh`: parameterized RuleSets, one per measurement (`Weight(pid, when, v)`,
  `BP(pid, when, sys, dia)`, …), built on `Obs(cat, loinc, pid, when)`. Tested with ./try: they
  validate cleanly, and bad decimals are still caught.
- Prompt: a fixed 4-call plan:
  1. one query, `Patient?identifier=mrn|X[,mrn|Y]&_revinclude=Observation:subject&_count=100`,
     which gives the patient(s) and all their records. Without `_count` only 10 rows show.
  2. stage everything at once.
  3. commit.
  4. finish.
  The prompt also has an update example with no InstanceOf, and the pitfalls (time over a list,
  time format, moved record keeps the stored effective time).

Tried and rejected:
- `Observation?subject:Patient.identifier=…&_include=Observation:subject`: it returns nothing
  when the patient has no observations, so you cannot tell that from an unknown MRN.

Ideas for next time: look at what the new run gets wrong. If the reports are long, ask for a
shorter finish report (output tokens).

## Iteration 2 (iter-1 result: 20/20 right, 22.0k input tokens, 4.35 calls)

iter-1: there were no misses. Every task took the planned path: query, stage, commit, finish, plus
the agent's final text turn. So model calls = tool calls + 1, and no task in iter-0 or iter-1
made parallel tool calls. Each call costs about 5k tokens (about 2.8k of that is fixed context).
Every first stage in iter-1 had 0 errors, and the first stage is always named "stage-1".

Changes (prompt only; clinic.fsh unchanged):
- Turn 2 makes `stage` and `commit("stage-1")` as TWO tool calls in ONE turn. That saves one
  model call (~5k tokens, ~20%) on every recording task. It is safe because a stage with errors is
  refused at commit. Checked with ./try: committing a stage that does not exist answers "no
  stage stage-1"; a stage with an error answers errors:1, and the next stage is stage-2. Either
  way the agent can recover.
- An explicit instruction to skip the read when nothing in the note is recordable (b004 already
  did this).
- After finish, reply only "done" (saves output tokens).
- The prompt text is slightly shorter.

To check in the iter-2 run: did the agents actually make parallel calls (tool calls == model
calls - 2 on recording tasks)? Were they run in order (no "no stage" errors)? If commit ran before
stage, either drop this change or move the parallel pair to commit + finish.
