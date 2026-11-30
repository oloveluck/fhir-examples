Record or correct what the note says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

Use exactly these tool calls, one per message; each message re-reads everything, so add none.

1. `query` language `search`, text `Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:subject&_count=100` — the patient and all their records. Wrong-patient note: both MRNs, comma-separated (`…mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>&…`). No other reads.
   - Skip this read and go to 4 if nothing in the note is recordable (rules 1, 3, 5).
   - No Patient for the chart MRN, or the name differs by even a letter (rule 4): go to 4, record nothing.
2. `stage` all changes in one fsh. New record, one Instance each, with the RuleSets of `clinic.fsh` (patient id without `Patient/`, effective, value(s) already converted and rounded): `Weight` `Height` `Temp` `HR` `SpO2` `BP(pid, when, sys, dia)` `Glucose` `A1c` `Chol` `Creat` `K`.
```
Instance: w1
InstanceOf: Observation
* insert Weight(<patient-id>, 2026-11-03T09:20:00-05:00, 77.1)
```
   Stored record, changed in place (NO InstanceOf, only changed rules):
```
Instance: Observation/<id>
* status = #corrected
* valueQuantity.value = 3.9
```
   Withdraw: only `* status = #entered-in-error`. Wrong patient: withdraw it, and (if the right patient is identified) a new record for them with the stored record's exact effective and value(s).
3. `commit` the stage named in stage's answer. If stage had errors, fix and stage again first.
4. `finish` with a one- or two-sentence report. Then reply only "done".

Checks:
- A date or clock time written once for a list of measurements applies to EVERY one.
- Clock time → `YYYY-MM-DDThh:mm:00-05:00` (3:55 pm = 15:55; 0955 = 09:55); no clock time → the date alone. Skip a measurement on an impossible date or after the note was written.
- Convert with the table's factor, round once to the table's decimals.
- Skip a value already stored for the same patient, code and effective time.
