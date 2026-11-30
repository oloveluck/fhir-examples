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

## Iteration 3
iter-2 result: 15/15, 3.0 calls, 7.57k input tokens (the trim saved ~480 tokens/task; no misuse). Prompt unchanged.
Change (robustness for sealed tasks only): results() now normalises the name (case, spaces, '_', a trailing
'result(s)/reading(s)/measurement(s)') and has many more aliases ('ldl cholesterol', 'body weight',
'urine albumin/creatinine ratio', 'diastolic blood pressure' → value = dia, 'glucose' → fasting glucose, ...),
so an agent that uses the question's wording doesn't lose a call to a KeyError. Tested with ./try on c14 (right).
Dev-data survey: MedicationRequest intent is always 'order'; Observation statuses are only final/cancelled/
entered-in-error; no lb, g/L or mg/mmol units in dev (those conversions exist but are untested); no Condition/Encounter.
Next: if it's still 15/15 at 3 calls, there's little left to do; the remaining tokens are the conventions and tool text (fixed).

## Iteration 4
iter-3 result: 15/15, 3.0 calls (minimum), 7.57k input tokens; no errors, no alias problems.
Change: small wording trim of prompt.md (measurement names unquoted, Rec line shorter, latest/earliest
"same args"); same content, ~40-60 tokens less per call. Module unchanged (./try c08 with 'body weight' → right).
Nothing left to fix on dev; the cost is now mostly conventions + tool text (fixed). If iter-4 regresses,
restore the iter-3 wording (quoted names, "Rec: `t` (Arizona datetime), `day` (Arizona date), `value`; for 'bp' use `sys`, `dia`").

## Iteration 5
iter-4 result: 15/15, 3.0 calls (minimum), 7.45k input tokens (the trim saved ~120/task; no misuse).
Changed nothing: prompt and module are at the floor (python + finish); the remaining tokens are the
conventions and tool text, which are fixed. Re-read clinic.py for paths the sealed tasks might reach (diagnoses via
recordedDate + confirmed, visits by status, lb/g/L/mg/mmol conversions, bp sys/dia from components); no defects found.
Still-untested guesses: MedicationRequest 'draft' excluded; Encounter TOOK_PLACE set; Condition onset fallback.
