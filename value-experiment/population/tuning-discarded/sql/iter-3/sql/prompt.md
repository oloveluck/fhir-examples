A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The tables below are built from the records and already apply every convention (Arizona time, void records dropped, any LOINC coding matched, values in the clinic's unit). In your FIRST response, make both tool calls together, in this order: `query` (language `sql`, `name` "a") whose rows are `patient, answer`, and `finish` with name "a", column "answer". No `describe`, no checks, no waiting for the query's rows. Only if a call errors: fix and redo both.

Tables (`day` = Arizona day 'YYYY-MM-DD'; `at` = Arizona time, text-sortable; `issued` breaks ties of `at`):
- `patients(patient)` — every patient.
- `results(id, patient, measurement, day, at, issued, value)` — measurement ∈ hba1c, fasting_glucose, creatinine, egfr, uacr, ldl, total_chol, hdl, triglycerides, potassium, haemoglobin, weight, bmi, heart_rate.
- `bp(id, patient, day, at, issued, systolic, diastolic)` — blood pressure readings.
- `rx(id, patient, code, day)` — prescriptions written, one row per (prescription, RxNorm code): count `DISTINCT id`.
- `visits(id, patient, day, at, status, class)` — encounters; taken place = `status = 'finished'`.
- `dx(id, patient, code, display, day, verification)` — problem-list diagnoses, one row per code; counts only if `verification = 'confirmed'`; count `DISTINCT id`.

Templates ("between A and B" → `day BETWEEN 'A' AND 'B'`; "on or before D" → `day <= 'D'`):
```sql
-- most recent value, or none (a patient missing from the result = none, so drop NULLs):
SELECT * FROM (SELECT p.patient, (SELECT round(r.value, 1) FROM results r WHERE r.patient = p.patient AND r.measurement = 'weight' AND r.day <= '2025-05-31' ORDER BY r.at DESC, r.issued DESC LIMIT 1) AS answer FROM patients p) WHERE answer IS NOT NULL
-- whole number: CAST(round(x) AS INTEGER); two decimals: round(x, 2)
-- yes/no on the most recent: coalesce((SELECT r.value >= 8.0 FROM results r WHERE ... ORDER BY r.at DESC, r.issued DESC LIMIT 1), 0)
-- yes/no any: EXISTS(SELECT 1 FROM bp r WHERE r.patient = p.patient AND r.systolic >= 160 AND r.day BETWEEN '2025-01-01' AND '2025-06-30')
-- count: (SELECT count(*) FROM results r WHERE r.patient = p.patient AND ... AND r.value >= 126 AND r.day BETWEEN ...); distinct days: count(DISTINCT r.day); prescriptions: count(DISTINCT r.id) FROM rx r WHERE r.code IN ('861007', '860975', '6809') AND ...
```
Yes/no = 1/0, one row per patient. Mind the threshold's side (`>=` "or higher"/"at least", `>` "above", `<` "below", `<=` "or lower").
