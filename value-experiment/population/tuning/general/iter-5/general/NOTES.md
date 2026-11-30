# general arm — notes

## Iteration 1
Baseline (iter-0): 15/15 right, ~13.6k input tokens, ~4.9 calls avg. Waste: agents tried to read a
nonexistent PREPARED/README.md (+1 call), wrote answers to /tmp/a.json (finish needs a file in the
working dir: +2-3 calls), and re-implemented conventions each time.

Changes:
- `prepared/clinic.py`: fetches whole resource types (`_count=1000`, follows next, 404 -> empty),
  implements all conventions (Arizona UTC-7 days, void = entered-in-error/cancelled, any-coding match,
  unit conversions for every table row incl. lb/[lb_av], umol/L, mmol/mol, g/L, mg/mmol, effectivePeriod
  start, latest = (effective, issued)), BP via components 8480-6/8462-4 of 85354-9/55284-4 panels only.
  Also prescriptions(codes) (authoredOn, medicationReference resolved), encounters() (status
  finished/in-progress/arrived/triaged/onleave, period.start), conditions(codes) (verificationStatus
  confirmed, recordedDate) — encounter/condition untested: no dev task uses them (server 404s).
  `rnd()` half-up rounding; `save()` writes answers.json in cwd and prints a summary.
- `prompt.md`: compact API + one worked example; tells agent to answer in ONE python call then finish.
  Target 2 model calls per task.
- Verified: hand-written one-liners using clinic.py give 15/15 exact vs truth via ./try.

Ideas if needed: if agents still explore, shorten further; if a sealed kind (visits/diagnoses) fails,
revisit ENC_OK statuses and Condition time field.

## Iteration 2
iter-1 result: 15/15, 3.0 model calls, ~7.5k input tokens (every task: python -> finish -> end).
Change: prompt now tells the agent to send python AND finish(answers.json) in ONE message (two tool
calls), aiming at 2 model calls (~5k tokens). Safe failure mode: finish on a missing file only answers
"there is no file ..." (seen in iter-0) and the session continues, so a crashed program costs one retry,
no worse than before. Prompt text trimmed slightly. clinic.py unchanged.
If the run shows finish executing before python (file missing every time) -> revert to two messages.
Dev data has only Observation/Patient/MedicationRequest; encounters()/conditions() still untested.

## Iteration 3
iter-2 result: 15/15, 3.0 calls, ~3.65k input tokens (halved from iter-1; one-message python+finish works).
Change: only trimmed one redundant sentence from prompt.md (convention list restated). clinic.py unchanged.
Checked dev data: units seen are all covered; no valueless Observations (value None would crash a `>=`
compare — if a run shows TypeError, drop valueless recs in observations()). Little left to gain; avoid
riskier prompt cuts.

## Iteration 4
iter-3 result: 15/15, 464/464 patients, 3.0 calls, ~3.61k input tokens; every task = one message
(python+finish) then end. Nothing to fix; left prompt.md and clinic.py unchanged on purpose — remaining
token cost is mostly fixed overhead (tools/system), further prompt cuts risk sealed-task accuracy.
Open (speculative, not done): valueless Observations / BP without systolic would make `>=` raise TypeError
(costs one retry, not a wrong answer). Encounter/Condition helpers still untested (dev server lacks them).

## Iteration 5
iter-4 result: 15/15, 464/464 patients, 3.0 calls, ~3.61k input tokens (same as iter-3). Re-checked dev
data: only Patient/Observation/MedicationRequest; statuses final/entered-in-error/cancelled and
active/stopped/completed; no valueless or systolic-less observations. Nothing failed and no calls were
wasted, so prompt.md and clinic.py stay unchanged (cutting the prompt would save little next to the fixed
overhead and could cost accuracy on the sealed tasks).
