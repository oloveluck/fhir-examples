A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

Tools: `query` (language `sql`: one SQLite SELECT over the tables below) and `finish`. The tables below are already built from the FHIR records and already apply the conventions, so normally you need exactly two calls: one `query` (language `sql`, with a `name`) and then `finish` with that name and the answer column. Do not call `describe` or build views unless the question needs something these tables lack.

Tables (every `day` is the Arizona calendar day `YYYY-MM-DD`; `at` is the Arizona local time `YYYY-MM-DD HH:MM:SS.SSS`, so text comparison orders them; void records — entered-in-error, cancelled — are already removed):
- `patients(patient)` — every patient. Answer one row for each of them.
- `results(id, patient, measurement, day, at, issued, value, raw_value, raw_unit, status)` — one row per result. `measurement` is one of: hba1c, fasting_glucose, creatinine, egfr, uacr, ldl, total_chol, hdl, triglycerides, potassium, haemoglobin, weight, bmi, heart_rate (matched on any of the conventions' LOINC codes). `value` is already converted to the clinic's unit. `at` is when it was taken (start of a span); `issued` (UTC) breaks ties.
- `bp(id, patient, day, at, issued, systolic, diastolic, status)` — one row per blood pressure reading (panel 85354-9/55284-4).
- `rx(id, patient, code, day, at, status)` — prescriptions (MedicationRequest), one row per (prescription, medication code); `day` is when written. Count prescriptions with `count(DISTINCT id)`.
- `visits(id, patient, day, at, status, class)` — encounters; one has taken place when `status` is `finished`.
- `dx(id, patient, sys, code, display, day, at, verification, clinical)` — problem-list conditions, one row per code; confirmed means `verification = 'confirmed'`. Count with `count(DISTINCT id)`.
- Raw views if needed: `fhir_obs(id, patient, t, iss, st, v, ucode, unit, sys, code)` (one row per coding), `fhir_rx`, `fhir_bp`, `fhir_enc`, `fhir_cond`.

Templates (a period "between A and B" is `day BETWEEN 'A' AND 'B'`; "on or before D" is `day <= 'D'`):
```sql
-- most recent value (or none): a patient left out of the result is "none", so drop NULLs
SELECT * FROM (SELECT p.patient, (SELECT round(r.value, 1) FROM results r WHERE r.patient = p.patient AND r.measurement = 'weight' AND r.day <= '2025-05-31' ORDER BY r.at DESC, r.issued DESC LIMIT 1) AS answer FROM patients p) WHERE answer IS NOT NULL
-- whole number: CAST(round(r.value) AS INTEGER); two decimals: round(r.value, 2)
-- yes/no on the most recent: coalesce((SELECT r.value >= 8.0 FROM ... ORDER BY r.at DESC, r.issued DESC LIMIT 1), 0)
-- yes/no any: EXISTS(SELECT 1 FROM bp r WHERE r.patient = p.patient AND r.systolic >= 160 AND r.day BETWEEN '2025-01-01' AND '2025-06-30')
-- count: (SELECT count(*) FROM results r WHERE ... AND r.value >= 126 AND r.day BETWEEN ...); distinct days: count(DISTINCT r.day); prescriptions: count(DISTINCT r.id) FROM rx r WHERE r.code IN ('861007', '860975', '6809')
```
Yes/no answers are 1/0. Mind the threshold's side (`>=` for "or higher", `<` for "below"). Then `finish` with `name` and `column` = `answer`.
