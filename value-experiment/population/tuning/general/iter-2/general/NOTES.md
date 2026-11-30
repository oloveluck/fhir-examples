# Notes

## Iteration 1
Baseline iter-0: 15/15, 5.07 calls, 14.0k input tokens. Added `prepared/clinic.py` (applies every convention:
all LOINC codes on any coding, void statuses, effectivePeriod.start, Arizona days, unit conversions,
tie → later `issued`, half-up rounding, save() fills every patient; also prescriptions/diagnoses/visits)
and a prompt with API + one example: "one python call, then finish answers.json".
Untested guesses: Encounter statuses that count as taken place (finished, in-progress, arrived, triaged,
onleave); MedicationRequest 'draft' excluded; standalone 8480-6 ignored.

## Iteration 2
iter-1 result: 15/15, 3.0 calls (python, finish — the minimum), 8.05k input tokens. No errors in any page.
Dev data has only Patient, Observation, MedicationRequest; units seen: mmol/mol, umol/L, mmol/L (lipids,
glucose); module converts all table units. Nothing to fix in correctness.
Change: shortened the module part of prompt.md (~40% shorter: Rec fields trimmed, prescriptions/
diagnoses/visits in one line, example tighter). Expected saving ~150-200 tokens per call. Module unchanged.
Next: if iter-2 stays 15/15 with fewer tokens, the remaining cost is the conventions + tool text (fixed).
If an agent misused something after the trim (e.g. `value` for bp), restore that line.
