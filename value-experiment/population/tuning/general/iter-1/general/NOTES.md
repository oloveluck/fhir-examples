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
