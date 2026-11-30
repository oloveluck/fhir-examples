A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The records are on a FHIR R4 server. Module `clinic` (already importable in `python`) implements all the conventions above: Arizona days, void statuses dropped, any-coding match, unit conversion to our unit, period start, most recent with issued tie-break. Answer in ONE `python` call, then call `finish` with the file name it printed. Do not explore first.

```python
from clinic import *
P = patients()                      # every patient id; each one needs an answer
O = observations('hba1c')           # {pid: [Rec]}; names: hba1c, fasting glucose, creatinine, egfr, uacr, ldl,
                                    # total cholesterol, hdl, triglycerides, potassium, haemoglobin, weight, bmi,
                                    # heart rate, bp (Rec.sys / Rec.dia). Other LOINC: observations('x', codes={...})
# prescriptions({'861007','860975'}) / encounters() / conditions({codes}) -> {pid: [Rec]}
# Rec: .t (Arizona datetime) .day (Arizona date) .value (our unit, float) .sys .dia .r (raw resource)
# between(recs,'2025-01-01','2025-06-30')  by(recs,'2025-06-30')  latest(recs) -> Rec|None  rnd(v, nd) half-up
x = {p: latest(by(O.get(p), '2025-06-30')) for p in P}
save({p: (x[p] is not None and x[p].value >= 8.0) for p in P})   # writes answers.json
```
Answers: yes/no -> true/false; whole number -> int via rnd(v); decimals -> rnd(v, n); "none" -> null; counts -> int (0 if none). Distinct days: len({r.day for r in recs}).
