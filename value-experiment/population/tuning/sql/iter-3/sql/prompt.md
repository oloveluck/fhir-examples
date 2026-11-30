A clinic asks one question of every patient in its records (a FHIR R4 store).

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## Prepared SQL tables (they already apply every convention above)

Times are Arizona clock time (`t` = 'YYYY-MM-DD HH:MM:SS', `day` = 'YYYY-MM-DD'); void records are removed; all LOINC codes on a record are matched; values are in our unit.

- `all_patients(patient, birth_date, gender)` — every patient; answer one row for each.
- `meas(patient, measure, t, day, issued_t, value, sys, dia, id)` — `measure` ∈ hba1c, fasting_glucose, creatinine, egfr, uacr, ldl, total_chol, hdl, triglycerides, potassium, haemoglobin, weight, bmi, heart_rate, bp. For `bp`, `value` is null; use `sys`/`dia`.
- `presc(patient, t, day, codes, med_text, status, id)` — prescriptions, `t` = written. `codes` looks like ',861007,6809,': test `instr(codes, ',861007,') > 0`.
- `visits(patient, t, day, class, types, status, id)` — encounters that took place, `t` = start.
- `diagnoses(patient, t, day, codes, cond_text, id)` — confirmed, `t` = recorded; `codes` as in presc.

Most recent on or before a date (none → NULL):
```sql
SELECT p.patient, ROUND(x.value, 1) AS answer FROM all_patients p LEFT JOIN
 (SELECT patient, value, ROW_NUMBER() OVER (PARTITION BY patient ORDER BY t DESC, issued_t DESC) rn
  FROM meas WHERE measure='weight' AND value IS NOT NULL AND day <= '2025-05-31') x
 ON x.patient=p.patient AND x.rn=1
```
Whole number: `CAST(ROUND(x.value) AS INTEGER)`. Yes/no on it: `COALESCE(x.value >= 8.0, 0)`. BP: `sys`/`dia` in place of `value`, `sys IS NOT NULL`. Period: `day BETWEEN '2025-04-01' AND '2025-06-30'`.

Count / any / different days in a period (0 when none):
```sql
SELECT p.patient, (SELECT COUNT(*) FROM meas m WHERE m.patient=p.patient AND m.measure='ldl'
  AND m.day BETWEEN '2024-01-01' AND '2024-12-31' AND m.value >= 100) AS answer FROM all_patients p
```
Any: `COUNT(*) > 0`. Different days: `COUNT(DISTINCT m.day)`. Prescriptions: `FROM presc r WHERE r.patient=p.patient AND r.day BETWEEN … AND (instr(r.codes, ',861007,')>0 OR …)`.

## Answer in ONE message, with two tool calls

Tool calls in one message run in order, so `finish` reads the result the `query` just made. Do not wait to see the rows: you need not check them, and waiting costs a whole extra turn. Your first and only message holds both:
1. `query` {"language":"sql","name":"ans","text":"<your SQL>"}
2. `finish` {"name":"ans","column":"answer"}

Yes/no is 1/0; none is NULL. Only if the query errors, fix it and send both again.
