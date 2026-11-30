# Clinic rules for recording measurements

These rules govern the Observation records of the clinic's FHIR R4 store. Patients are never created or changed.

## 1. What the clinic records

The clinic records **only** the eleven measurements in the table, each in the one unit and with the number of decimals shown. A note names a measurement either by one of the names in the second column (case, dots and hyphens ignored) or by its bare LOINC code (with or without the word "LOINC"). No other name or code is accepted.

| Measurement | Names a note may use | LOINC | Unit (UCUM) | Decimals | Other units: how converted |
|---|---|---|---|---|---|
| Body weight | weight, body weight, wt | `29463-7` | `kg` | 1 | lb, lbs: × 0.45359237 |
| Body height | height, body height, ht | `8302-2` | `cm` | 0 | in: × 2.54; feet and inches: total inches × 2.54 |
| Body temperature | temperature, body temperature, temp | `8310-5` | `Cel` | 1 | °F, F: (value − 32) × 5 / 9 |
| Heart rate | heart rate, pulse, HR | `8867-4` | `/min` | 0 | none |
| Oxygen saturation (pulse oximetry) | oxygen saturation, pulse oximetry, SpO2, O2 sat | `59408-5` | `%` | 0 | none |
| Blood pressure (one record, two components) | blood pressure, BP | `85354-9` | — | — | none (kPa is never accepted) |
| — systolic component (first number) | | `8480-6` | `mm[Hg]` | 0 | |
| — diastolic component (second number) | | `8462-4` | `mm[Hg]` | 0 | |
| Glucose, serum/plasma | glucose, fasting glucose, Glu, FBG | `2345-7` | `mg/dL` | 0 | mmol/L: × 18 |
| Hemoglobin A1c | hemoglobin A1c, HbA1c, A1c | `4548-4` | `%` | 1 | none (mmol/mol is never accepted) |
| Total cholesterol | total cholesterol, cholesterol, chol, TC | `2093-3` | `mg/dL` | 0 | mmol/L: × 38.67 |
| Creatinine, serum/plasma | creatinine, creat, Cr | `2160-0` | `mg/dL` | 2 | µmol/L, umol/L: ÷ 88.4 |
| Potassium, serum/plasma | potassium, K | `2823-3` | `mmol/L` | 1 | mEq/L: × 1 |

Anything else is **not recorded**, however it is named and even when its code is given: for example respiratory rate (RR), BMI, hemoglobin (Hgb, Hb — this is not HbA1c), LDL or HDL cholesterol, triglycerides, TSH, eGFR, creatinine clearance (CrCl), or a code such as `718-7`, `2339-0` or `9279-1`. "Cholesterol" alone means total cholesterol. Glucose of any kind (fasting, random, fingerstick) is `2345-7`.

## 2. How a record is written

* One Observation per measurement, with `status`; `category` (`vital-signs` for the first six rows, `laboratory` for the others; system `http://terminology.hl7.org/CodeSystem/observation-category`); `code` with the LOINC code, system `http://loinc.org`; `subject` = `Patient/<id>`; `effectiveDateTime` (section 3); and `valueQuantity` with `value`, `unit`, `system` `http://unitsofmeasure.org` and `code` = the UCUM code of the table.
* **Every code is written with its system.**
* A **blood pressure is ONE record**: code `85354-9`, no value of its own, and exactly two components, `8480-6` (systolic) and `8462-4` (diastolic), each with a valueQuantity in `mm[Hg]`. "128/82" is systolic 128, diastolic 82. Never two separate records; a blood pressure is recorded only when both numbers are given.
* Values are rounded to the table's decimals, halves away from zero (37.25 → 37.3). Unit spellings in notes: kg; cm; °C or C; bpm, beats/min or /min; %; mmHg or mm Hg; mg/dL; mmol/L. A value written with no unit is in the table's unit.
* Each reading is its own record: two blood pressures taken at two times are two records. A value the store already holds for the same patient, measurement and time is not added again.

## 3. Time

The clinic's time zone is the fixed offset **UTC−05:00** all year (no daylight saving). **Every time in a note is clinic time.** The time of a record (`effectiveDateTime`) is:

* if the note gives a clock time for the measurement: that time with seconds `:00` and offset `-05:00` (e.g. `2026-11-12T09:40:00-05:00`), on the date given with it, or else on the date the note was written;
* if it gives a date but no clock time: the date alone (`2026-11-12`);
* if it gives neither: the date the note was written, alone. The time at which the note was written is never used as the time of a measurement.

"Today" and "this morning" are the date the note was written; "yesterday" the day before. Dates written with slashes are month/day/year (11/03/2026 is 3 November).

**Never recorded:** a measurement whose date is not on the calendar (30 February, 31 April, 29 February 2026, 31 November …), or whose time is after the moment the note was written (a date alone is "after" only when it is later than the date of the note). Only that measurement is skipped; **the rest of the note is still recorded.**

## 4. Which patient

Every note gives a patient's name and medical record number (MRN). The patient is the one whose identifier with system `http://clinic.example.org/fhir/mrn` equals the MRN, **provided the name agrees**: the family name and the given name are the same as the store's, letter for letter, ignoring case, word order ("LOPEZ, Maria" = "Maria Lopez") and any middle initial. A birth date in a note is not used.

If no patient holds the MRN, or the name does not agree (a name one letter different does not agree), the patient **cannot be identified**: nothing in the note is recorded or changed, for anyone. Do not search by name, and do not guess a number.

## 5. Values in another unit

A value in another unit listed in the table is converted with the table's factor, applied to the value exactly as written, and then rounded once as in section 2. A value in a unit the table does not list for that measurement — in particular HbA1c in mmol/mol, blood pressure in kPa, weight in stones — is **not recorded** (the rest of the note still is).

## 6. Corrections and withdrawals

**Records are never deleted.** A note asking to "delete" or "remove" a record means: withdraw it.

* **Wrong value.** The record to correct is the patient's record of that measurement on the date (and at the time, if given) the note names. It is corrected **in place**: same id, the new value (converted and rounded as in sections 2 and 5), status `corrected`; nothing else changes and no new record is made. If no record, or more than one, matches, nothing changes.
* **Made in error.** The record keeps everything and gets status `entered-in-error`.
* **Made for the wrong patient.** The note identifies (section 4) the patient on whose chart the record is. That record is withdrawn (`entered-in-error`; it stays on that patient). If the note also identifies the right patient by name and MRN, a new record is made for them with the same measurement, time and value, status `final`; otherwise only the withdrawal is done.

## 7. Statuses

A new record: `final`. A corrected record: `corrected` (also when corrected again). A withdrawn record: `entered-in-error`. No other status is used.

## 8. Several measurements in one note

Each measurement is decided on its own. A measurement not recorded under sections 1, 3 or 5 does not stop the others; only a patient who cannot be identified (section 4) stops the whole note.
