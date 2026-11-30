A clinic asks one question of every patient in its records (a FHIR R4 store).

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## Tables already prepared (read them with `query` language `sql`; no need to `describe` first)

They already apply the conventions: times are Arizona clock time (`t` = 'YYYY-MM-DD HH:MM:SS', `day` = 'YYYY-MM-DD'), entered-in-error and cancelled records are removed, every LOINC code on a record is matched, and values are converted to the clinic's unit.

- `all_patients(patient, birth_date, gender)` — every patient; the answer needs one row for each.
- `meas(patient, measure, t, day, issued_t, value, sys, dia, unit_received, status, id)` — one row per result per measurement. `measure` is one of: hba1c, fasting_glucose, creatinine, egfr, uacr, ldl, total_chol, hdl, triglycerides, potassium, haemoglobin, weight, bmi, heart_rate, bp. `value` is in our unit. For `bp`, `value` is null and `sys`/`dia` hold systolic/diastolic.
- `presc(patient, t, day, codes, med_text, status, intent, id)` — prescriptions (MedicationRequest, with a referenced Medication's codes); `t` = when written. `codes` is like ',861007,6809,': test a code with `instr(codes, ',861007,') > 0`.
- `visits(patient, t, day, class, types, status, id)` — encounters that took place; `t` = start.
- `diagnoses(patient, t, day, codes, cond_text, clinical, verification, id)` — confirmed conditions; `t` = recorded.
- Raw views if ever needed: `obs_raw`, `rx_raw`, `med_raw`, `enc_raw`, `cond_raw` (original time strings, all statuses).

## Templates (verified; adapt the measure, dates, threshold, rounding)

Most recent value on or before a date (value, or none):
```sql
SELECT p.patient, ROUND(x.value, 1) AS answer FROM all_patients p LEFT JOIN
 (SELECT patient, value, ROW_NUMBER() OVER (PARTITION BY patient ORDER BY t DESC, issued_t DESC) rn
  FROM meas WHERE measure='weight' AND value IS NOT NULL AND day <= '2025-05-31') x
 ON x.patient=p.patient AND x.rn=1
```
Whole number: `CAST(ROUND(x.value) AS INTEGER)`. Yes/no on the most recent: `COALESCE(x.value >= 8.0, 0)` (no result → 0). For a BP reading use `sys`/`dia` in place of `value` (and `sys IS NOT NULL`). A period: `day BETWEEN '2025-04-01' AND '2025-06-30'`.

Count / any / distinct days in a period (0 when none):
```sql
SELECT p.patient, (SELECT COUNT(*) FROM meas m WHERE m.patient=p.patient AND m.measure='ldl'
  AND m.day BETWEEN '2024-01-01' AND '2024-12-31' AND m.value >= 100) AS answer FROM all_patients p
```
Any: `COUNT(*) > 0`. Different days: `COUNT(DISTINCT m.day)`. Prescriptions: `FROM presc r WHERE r.patient=p.patient AND r.day BETWEEN … AND (instr(r.codes, ',861007,')>0 OR instr(r.codes, ',860975,')>0 …)`.

## How to work

Write the one query that answers, give it a `name` (e.g. `"name":"ans"`), and in the SAME message call `finish` with that name and `"column":"answer"`. Yes/no answers are 1/0; "none" is NULL. Only if the query fails, fix it and finish again. Do not page through results.
