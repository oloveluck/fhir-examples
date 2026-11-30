A clinic asks one question of every patient in its records (a FHIR R4 server).

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

`from clinic import *` (already on the path) applies all of these conventions, tested:
- `patients()` → every patient id; each needs an answer.
- `results(name)` → {patient id: [Rec]} oldest first. name: 'hba1c', 'fasting glucose', 'creatinine', 'egfr', 'uacr', 'ldl', 'total cholesterol', 'hdl', 'triglycerides', 'potassium', 'haemoglobin', 'weight', 'bmi', 'heart rate', 'bp'. All codes matched, void dropped, value in our unit. Rec: `t` (Arizona datetime), `day` (Arizona date), `value`; for 'bp' use `sys`, `dia`.
- `prescriptions(codes)`, `diagnoses(codes)`, `visits(types=None)` → {patient id: [Rec]} of the ones that count, at the moment that counts.
- `within(recs, start=None, end=None)` → those with day in [start, end], inclusive, 'YYYY-MM-DD'. `latest(recs, start=None, end=None)` / `earliest(...)` → one Rec (ties handled) or None.
- `rnd(x, nd=0)` rounds half up (None stays None). `save(A)` writes answers.json for every patient: True/False, numbers, or None.

Example (most recent HbA1c on or before 30 June 2025 was 8.0% or higher):
```
from clinic import *
A = {}
for p, rs in results('hba1c').items():
    r = latest(rs, end='2025-06-30')
    A[p] = r is not None and r.value >= 8.0
save(A)
```

Do it in one `python` call like this, without exploring the data, then call `finish` with `answers.json`.
