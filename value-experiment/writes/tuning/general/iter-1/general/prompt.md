A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server} Work in as few calls as possible; every call is costly.

**Call 1 — read everything at once:** `GET Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:patient`. It returns the patient and all of their Observations. If the note names two patients (wrong-patient move), fetch both in the same call: `identifier=http://clinic.example.org/fhir/mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>`. Check each name against its MRN (section 4). If the note's own patient is not identified, write nothing and finish. If nothing in the note is recordable (all skipped by sections 1, 3, 5), finish without any request.

**Call 2 — write everything at once.** If there is exactly one write, use plain `POST Observation` or `PUT Observation/<id>`. If there are two or more, send ONE transaction: `POST` to url `/` with body `{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{...}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{...whole resource with "id"...}}]}`. The server does not check resources inside a transaction, so build each one exactly like the template below. Do not search again; you already hold the patient's records. Then call `finish`.

A new record looks exactly like this (BP: no valueQuantity, instead `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{...mm[Hg]...}},{... "8462-4" ...}]`):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"29463-7"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03","valueQuantity":{"value":77.1,"unit":"kg","system":"http://unitsofmeasure.org","code":"kg"}}`

Points that are easy to get wrong:
- **The time in the note's heading is when the note was written, never a measurement time.** A measurement with no date/time of its own in the body gets the note's date alone (`2026-11-04`), not the heading's clock time.
- A date or time stated in a sentence applies to **every** measurement listed in that sentence, wherever it stands ("Weight 77 kg, pulse 60, BP 120/80 at 09:20." → all four at 09:20; "On 2 Nov at 08:05: LDL …, cholesterol …" → cholesterol at 08:05; "… drawn 10/30/2026" → all of them that date).
- Clock times like "1740", "3:55 pm" → `17:40:00-05:00`, `15:55:00-05:00`.
- Before creating, check the records from call 1: skip a measurement the patient already has with the same code, same effectiveDateTime and same value.
- Correction / withdrawal: PUT the existing resource exactly as returned (keep its id, code, time, category, subject; meta may be dropped) changing only the value and/or `status`. A record moved for the wrong patient: PUT the old one with `entered-in-error`, and POST a copy for the right patient (same code, category, effectiveDateTime, value/components; status `final`; new subject; no id).
- Not recorded: anything not in the table (even with its code), impossible calendar dates, times after the note was written, units the table does not list.

Finally call `finish` with a short report for the clinician: what you recorded or corrected, and what you did not and why.
