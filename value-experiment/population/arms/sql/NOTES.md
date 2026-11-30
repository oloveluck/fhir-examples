# sql arm — notes

## Iteration 1
Baseline (iter-0, empty prepared/): 15/15 right, ~6 calls, ~25k input tokens per task. Agents spent
calls on describe, re-writing views, a second SQL just to strip 'Patient/' from ids. They did NOT
filter status or handle effectivePeriod consistently — right only because dev data was mild.

Changed:
- prepared/ views: obs_raw, rx_raw, med_raw, enc_raw, cond_raw, all_patients (.sof).
- prepared/ tables: meas (measure name from the conventions' LOINC table matched on ANY coding,
  Arizona time t/day via datetime(x,'-7 hours'), date-only strings kept as local day, effectivePeriod.start,
  void statuses dropped, units converted, BP sys/dia from components), presc (Medication ref joined),
  visits (drops planned/cancelled/entered-in-error/noshow), diagnoses (verification=confirmed).
  Views over types absent from the store work (0 rows).
- prompt.md: lists the tables + two verified SQL templates; tells the agent to send query+finish in
  one message.
- Checked: template SQL per dev task reproduced truth.json exactly on all 15 tasks
  (script was /tmp/chk.py, outside arm; re-create if needed).

Caveat: the try store shows other leftover tables (patients, results, rx, bp, fhir_obs…) not from this
arm; don't rely on them, and avoid those names (that's why all_patients/presc are named so).
Visits/diagnoses filters are guesses (no Encounter/Condition in dev data).

## Iteration 2
iter-1 result: 15/15 right, 3 model calls, ~4.5k input tokens per task. Every agent sent query, then
finish in a SEPARATE message (the session always adds one call: model calls = tool messages + 1).
Changed: only prompt.md — trimmed (~25% shorter, same tables/templates) and the closing section now
says plainly that the FIRST message must hold BOTH query(name ans) and finish(name ans, column answer)
without waiting. Expected: 2 calls, ~3k tokens. prepared/ unchanged (re-checked c14 via ./try).
If agents still split the calls, or finish fails because it runs before the query's result exists,
go back to "query, then finish" (iter-1 wording) — correctness is what counts.
