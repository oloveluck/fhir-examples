# general arm: notes

## Iteration 1
Baseline (iter-0): 18/20 right, about 19.1k input tokens and 5.2 model calls per task. Each call costs about 2.2k tokens just for the prompt and rules.

Both failures were about time:
- b012: the agent used the clock time in the note's heading (when the note was written) as the measurement time. The truth uses the date alone.
- b005: "Weight…, HR…, temp…, BP… at 09:20." The truth puts all four at 09:20, but the agent put only the BP there. A date or time given in a sentence applies to every measurement in it (b013 and b014 follow the same pattern).

What I changed in prompt.md:
- Added explicit rules for both time issues.
- Reads now take one call: `Patient?identifier=sys|MRN&_revinclude=Observation:patient` returns the patient and all of their Observations (4 to 8 per patient, about 1.5k tokens). For wrong-patient notes, an OR search (`identifier=sys|A,sys|B`) fetches both patients in that same one call.
- Writes now take one call: a transaction Bundle POSTed to url `/` works (checked with ./try). The catch is that **the server does not run profile validation inside a transaction** (an Observation with no category was accepted). Plain POST/PUT do validate (422). So the prompt says to use a plain POST/PUT for a single write and a transaction for two or more, and gives a full resource template.
- The expected flow is GET, write, finish: about 3 to 4 model calls instead of 5 to 8.
- `_elements` is not supported (it is ignored with a warning).

Not checked yet: whether the grader counts records written by a transaction exactly as it counts plain ones. Its ids look like `b1796006632963-1`. Check the iter-1 results for this. If transaction tasks show up as harmed or missing, go back to separate POSTs.

## Iteration 2
iter-1 result: 20/20 right, 3.6 calls, but 19.5k tokens, barely better than iter-0's 19.1k. Why: each call re-reads the prompt and rules (about 2.7k tokens), and the `_revinclude` bundle (about 2.5–3.5k tokens, every observation the patient has) gets re-read in every later call. A typical task took 4 model calls: GET, write, finish, then one more call after "done: the report is kept". That last call is part of the harness and cannot be removed.

What I changed in prompt.md:
- Turn 1 is two GETs in ONE turn (parallel tool calls): `Patient?identifier=M|MRN` (small), and `Observation?patient.identifier=M|MRN&code=loinc|a,loinc|b` with only the note's codes. Checked with ./try: the chained search and the code OR both work; an unknown MRN gives an empty bundle. The filtered result is usually 0–1 observations, not 4–8.
- Turn 2 is the write and `finish` in ONE turn. That saves a full model call (about 6–7k tokens). If the write is refused, the agent sees it in the call after finish and is told to fix it and finish again.
- Expected: 3 model calls per writing task (about 9–11k tokens instead of about 22k).
- Not verified: parallel tool calls never showed up in iter-0 or iter-1 (each page shows one tool call per model call). Check the iter-2 pages: does one model call hold two tool calls? Is "calls" about 3 for writing tasks? If the write+finish pairing hurt correctness, go back to finishing separately but keep the filtered reads.
- `_summary` is not supported either (ignored with a warning), just like `_elements`.
- Caution: the ./try store keeps state between tries. b015's BP record is already entered-in-error with empty components from an earlier try. Do not write in ./try, or expect odd data.
