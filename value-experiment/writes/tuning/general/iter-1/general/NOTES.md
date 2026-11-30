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
