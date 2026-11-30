# general arm — notes

## Iteration 1
Baseline (iter-0): 19/20 right, ~5.25 calls, ~19k input tokens.
- Only miss b005: "Weight…, HR…, temp…, BP 115/86 at 09:20" — agent applied 09:20 only to BP. Truth: a time/date stated once for a list applies to all items. Added an explicit bullet.

Changes to save calls/tokens (all verified with ./try):
- Server accepts transaction Bundles: `POST` url `/` with `{"resourceType":"Bundle","type":"transaction",...}`; POST and PUT entries work, all-or-nothing, server validates (refusal lists reasons, nothing written). Batch GET entries are NOT supported.
- Search supports OR lists: `Patient?identifier=sys|A,sys|B`, `Observation?...&code=sys|c1,sys|c2`, and chaining `Observation?patient.identifier=<mrn sys>|<MRN>` — so patient lookup and observation read can be done in parallel in turn 1.
- `_elements`, `_summary` are ignored (warning). `_include=Observation:subject` did not add the Patient. `date=` filter works.
- Prompt now prescribes 3 turns: parallel reads → one transaction → finish. Added a resource template and an "easy to get wrong" list.
- Note: the ./try store is persistent/shared across calls (has stray records b1796…); don't trust it as clean.

Check next iteration: did agents actually use parallel calls and the transaction? any transaction refusals? accuracy on wrong-patient (b008, b015) and correction (b018) tasks.

## Iteration 2
Iter-1 result: 20/20 right, 4.45 calls, 17.1k input tokens, no transaction refusals.
- In every task, model calls = tool calls + 1. The agent never made parallel tool calls, so the "parallel reads" turn cost 2 calls.
- Change: step 1 is now ONE request: `Patient?identifier=<mrn sys>|<MRN>&_revinclude=Observation:subject` → patient + all its Observations. Checked with ./try: works with an OR list of two MRNs for wrong-patient, and gives total 0 when the MRN is unknown. Patients have 4–8 obs (~2.5k tokens for two patients), cheaper than an extra call. Expected: write tasks 5→4 calls, no-patient 4→3.
- The rest of the prompt is unchanged (its rule bullets held at 20/20).
Check next: did the agent use the single read? Any confusion over mixed-subject obs in wrong-patient tasks (b008, b015)?
Not tried: sending the transaction and finish in the same turn (the agent doesn't parallelize, and a refused transaction couldn't be fixed after finish).

## Iteration 3
Iter-2 result: 20/20, 3.6 calls, but input tokens ROSE to 19.7k (iter-1: 17.1k). The `_revinclude` read returns every
observation of the patient (~6k chars of uuid-heavy JSON per patient, ~12k for wrong-patient), re-read in every later call;
that cost more than the call it saved. Lesson: response size matters as much as call count.
- Change: step 1 is now `Observation?subject.identifier=<mrn sys>|<MRN>&code=<only the note's codes>&_include=Observation:subject`
  → only the relevant obs + the Patient (the include adds the Patient only when ≥1 obs matched; verified with ./try, OR code lists work).
  Step 1b: `Patient?identifier=…` only when the Patient isn't in the bundle (no match, or right patient of a wrong-patient note).
  Corrections/withdrawals with a matching record: 4 calls, small responses. New-record tasks with no same-code obs: 5 calls, small (like iter-1).
  No-patient (unknown MRN): 4 tiny calls (was 3) — accepted.
- Added "decide recordability first; nothing recordable → finish straight away" and "Then stop." after finish.
Tried and rejected:
- `ifNoneExist` in transaction entries is IGNORED by the server (duplicate created) → can't skip the duplicate read.
- `Observation?patient.identifier=…&code=…` returned total 0 where `subject.identifier` works — use subject.identifier.
- Name check via search (`family=`/`given=`) is prefix + case-insensitive; `:exact` is case-sensitive → not a safe substitute for reading the Patient.
Check next: per-task tokens vs iter-1/iter-2; did agents skip 1b when the Patient was included; wrong-patient tasks (b008, b015).
If tokens didn't drop, revert to iter-1 style (Patient read, then filtered Observation read).

## Iteration 4
Iter-3 result: 20/20, 4.15 calls, 19.97k tokens (no better than iter-1's 17.1k). The same visible flow cost ~6k more than
in iter-1 on some tasks (b006: 19.0k→25.3k with identical calls), so token counts are noisy. The only reliable lever is
fewer model calls (model calls = tool-call replies + 1; each call re-reads ~2.9k of prompt+rules).
- Change: the task is now TWO replies, each with several tool calls:
  Reply 1 = `GET Patient?identifier=…` AND `GET Observation?subject.identifier=…&code=…` side by side (no _include);
  Reply 2 = the transaction POST AND `finish` side by side (nothing to write → only finish).
  Expected: write tasks 5→3 model calls, no-patient 4→3. The prompt says outright that each reply holds several tool calls
  (the agent did not follow iter-1's "parallel reads" wording; check whether it follows this).
- Risk: a refused transaction after finish is already sent makes the task wrong. There were no refusals in 60 write sessions so far.
  The server refuses only structural errors (missing category, code without system, unlisted code). The prompt stresses "follow
  the template exactly, valid JSON".
Check next: did agents put 2 calls in each reply? Any refused bundles? If agents still don't make parallel calls, merging the write
and finish should still save one call. If a refusal appears, go back to sending the write and the finish separately.

## Iteration 5
Iter-4 result: 20/20, 11.6k input tokens (iter-3: 19.97k). The two-reply flow worked: agents put both reads in reply 1 and
the transaction plus finish in reply 2, and no bundles were refused. Tasks with nothing recordable: 1 tool call, 5.8k tokens.
That leaves about 2.9k tokens of fixed prompt+rules per model call, so write tasks can't use fewer than 3 model calls (the write needs
the patient id plus the name and duplicate checks).
- Change: tightened the prompt's wording only (4248→3680 chars, ~150 tokens per call). Every rule bullet and the template were kept.
  No structural change, because this was the last iteration.
Ideas not tried: conditional references (`Patient?identifier=…`) in the transaction to skip reply 1. That isn't safe, because
the name check and duplicate check need the reads.
