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

## Iteration 3
iter-2 result: 20/20 right, 12.7k tokens (down from 19.5k). The "calls" score counts tool calls + 1, NOT model turns, so 5 does not mean the agent ran sequentially. Look at tokens instead: a writing task with 2 parallel turns plus the closing turn costs about 12k, and a task with one extra turn costs about 19–20k. Four tasks cost about 20k: b003, b010, b018, b020. In b020 the finish report quotes the new Observation's id, so the agent waited for the write's answer before calling finish. That is one extra turn, about 7k tokens.

What I changed: the prompt now says up front that the task MUST take two turns, each holding two calls sent together, and to never send a lone call and wait. Turn 2 says "do not wait for the write's answer, the report needs no ids". The rest is unchanged.

What I tried that did not help: a batch Bundle with GET entries to merge the two reads into one call. The server answers "unsupported method GET" in batch, so the two reads stay as two parallel calls.

Next: check whether the about-20k tasks are gone. If they persist, look at whether the reads were the sequential part (reports can't show that). Possible next steps: shorten the template or the "Easy to get wrong" list. Don't touch the time rules: they fixed b005 and b012.

## Iteration 4
iter-3 result: 20/20 right, 11.3k tokens. Every task now has the minimal shape: writing tasks run 3 model turns (about 12k), no-patient tasks also 3 (about 11.7k), and nothing-recordable tasks 2 (about 5.6k). The extra-turn tasks are gone.

What I changed: I trimmed prompt.md from 3.66k to 3.14k chars (about 130 tokens fewer per turn, about 0.4k per task). I removed two lines the rules already state: "skip duplicates" (rules section 2) and the "Not recorded" list (sections 1, 3 and 5). I merged the clock-time line into the time bullet and the no-patient instruction into the Turn 1 Patient bullet. The time rules, the template and the transaction/correction guidance are kept word for word.

If iter-4 loses a task on duplicates or on not-recorded items, put the removed lines back. If it holds at 20/20, there is little left to cut. The structure is already minimal: the reads are needed for the name check and ids, and the harness adds a closing turn after finish.

## Iteration 5
iter-4 result: 20/20 right, 11.46k tokens. Every task had the minimal shape except b005 (22k). Its 4-entry transaction was sent as raw text with literal newlines and could not be parsed as JSON ("InputValidationError ... could not be parsed"). The agent resent it, which cost about 10k extra.

What I changed: one sentence in Turn 2 saying to write `body` as a one-line JSON object (no line breaks, no string-escaped JSON). Nothing else changed: the prompt is already minimal and has been 20/20 for three iterations.

Next: if long bodies still fail to parse, consider asking for 4+ new records to be split into two parallel POST-transactions in the same turn.
