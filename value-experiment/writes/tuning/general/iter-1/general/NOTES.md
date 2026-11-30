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
