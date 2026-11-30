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

## Iteration 3
iter-2 result: 15/15 right, still 3 model calls (query and finish in separate messages), 4.3k input
tokens (vs 4.5k in iter-1). input_tokens looks like only uncached tokens: the ~2k-token prompt seems
to count about once, and each tool result counts once. So the trim saved about what it cut (~180), and the
real win left is skipping the turn that reads the query's 10-row result (~800 tokens).
Changed: only prompt.md. The closing section now says why the calls can go together (calls in one
message run in order, so finish reads ans), says waiting costs a turn, and gives both calls as literal
JSON. Dropped unused column names from the table list (the columns still exist). prepared/ unchanged;
re-checked c07 presc + visits/diagnoses via ./try (still 0 rows, no Encounter/Condition in dev).
If calls stay at 3, the agent probably just won't batch; stop trying and accept 3 calls.

## Iteration 4
iter-3 result: 15/15, still 3 model calls, 4.34k input tokens. Even the strong "one message" wording
did not make sonnet batch the calls, so I accepted 3 calls.
Changed:
- prompt.md: closing section cut to one short paragraph (same advice, fewer tokens). Added one line of
  hints for question kinds not in dev (MIN/MAX/AVG; earliest = ORDER BY t ASC).
- meas.sql: more unit spellings (creatinine 'micromol/l'; weight 'pound'/'pounds', and 'g' ÷ 1000).
  Harmless if absent. Checked via ./try c11 that meas still builds and the unit conversions are right.
Dev data is mild: only Z and -07:00 offsets, few mmol units, 17 effectivePeriod, no amended statuses.
The tables already handle the heavier mess the conventions describe. Leave prepared/ alone unless a
run fails.

## Iteration 5
iter-4 result: 15/15, 3 calls, 4.33k input tokens (same as iter-3). Nothing in the runs was wrong or wasted:
each agent sends one query using the template, then finish.
Changed: nothing. I re-checked via ./try that SQLite datetime() handles the offsets the conventions hint at
(+05:30, +10:00 without seconds, fractional seconds, Z). Dev effective times are only 20- or 25-char strings,
and every status is final.
Known small gaps I left alone: partial dates ('YYYY-MM') would give an odd `day`; presc keeps 'draft'
status; visits keep arrived/in-progress. Changing any of them is a guess the dev data can't check.
