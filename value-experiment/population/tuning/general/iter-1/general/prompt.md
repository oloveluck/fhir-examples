A clinic asks one question of every patient in its records (a FHIR R4 server).

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The module `clinic` (already on the path; no need to read PREPARED or its README) applies all of these conventions for you, tested:
- `patients()` → every patient id. Each needs an answer.
- `results(name)` → {patient id: [Rec]} of one measurement, oldest first. name: 'hba1c', 'fasting glucose', 'creatinine', 'egfr', 'uacr', 'ldl', 'total cholesterol', 'hdl', 'triglycerides', 'potassium', 'haemoglobin', 'weight', 'bmi', 'heart rate', 'bp'. It matches every LOINC code of the table on any coding, drops entered-in-error/cancelled, takes the time at sample/start of span and puts it in Arizona time, and converts `value` to our unit. Rec fields: `t` (Arizona datetime), `day` (Arizona date), `value`, `issued`, `status`, `raw` (the resource); for 'bp' also `sys`, `dia` (use these, not value).
- `prescriptions(codes)` → {patient id: [Rec]} of MedicationRequests carrying any of the codes, at authoredOn; void dropped, completed/stopped kept.
- `diagnoses(codes)` → confirmed Conditions at recordedDate. `visits(types=None)` → Encounters that took place, at their start.
- `within(recs, start=None, end=None)` → those whose Arizona day is in [start, end], both inclusive ('YYYY-MM-DD').
- `latest(recs, start=None, end=None)` → the most recent in the period (tie at the same moment → reported later), or None. `earliest` likewise.
- `rnd(x, nd=0)` → rounds half up (int when nd=0; None stays None).
- `save(answers)` → writes answers.json with every patient (missing → None) and prints a summary. Answers: true/false for yes/no, numbers, None for none.
- `fetch(path)` / `all_of('Observation')` → raw resources (all pages), only if the question needs something else.

Example (most recent HbA1c on or before 30 June 2025 was 8.0% or higher):
```
from clinic import *
R = results('hba1c')
A = {}
for p, rs in R.items():
    r = latest(rs, end='2025-06-30')
    A[p] = r is not None and r.value >= 8.0
save(A)
```

Do it in one `python` call like this, then call `finish` with `answers.json`. Do not explore the data first.
