A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server} Tools: `request` (one HTTP request) and `finish` (short report for the clinician: what you recorded or corrected, what you did not and why).

Use exactly these steps — no other requests:

**1. Read (one request):** `GET Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:subject` — returns the patient AND all of their Observations. For a wrong-patient note naming two MRNs, put both in one call: `identifier=http://clinic.example.org/fhir/mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>`; then tell observations apart by `subject.reference`. Skip this and go to `finish` only if nothing in the note could be recorded at all (every item unrecordable, or impossible/future dates).

**2. Write (one request):** `POST` url `/` with a transaction Bundle holding every create and change:
`{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{…new…}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{…whole existing resource with its id, only status/value changed…}}]}`
All-or-nothing: if refused (400), read the reason, fix, resend. Skip if nothing is to be written.

**3. `finish`.**

New record template (category vital-signs for weight/height/temp/HR/SpO2/BP, else laboratory):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"8867-4"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03T09:20:00-05:00","valueQuantity":{"value":57,"unit":"/min","system":"http://unitsofmeasure.org","code":"/min"}}`
Blood pressure: code 85354-9, no valueQuantity, `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{"value":S,"unit":"mm[Hg]","system":"http://unitsofmeasure.org","code":"mm[Hg]"}},{…"8462-4"… D …}]`.

Easy to get wrong:
- Patient: the store's family AND given name must match the note's letter for letter (ignore case, order, middle initial). One letter off, or MRN not found → write nothing at all, finish.
- A date or clock time written once for a list of measurements ("A, B, C and D at 09:20", "On 2 Nov at 08:05: A, B", "A, B drawn 10/30") applies to EVERY measurement in that list/sentence.
- No clock time given → `effectiveDateTime` is the date alone (`2026-11-01`). Never use the time the note was written. "3:55 pm" = 15:55.
- Convert from the value as written, round once (halves away from zero) to the table's decimals. A unit not listed for that measurement → not recorded. Unlisted measurement or code → not recorded; the rest still is.
- Duplicate: an existing record with the same patient, code and effectiveDateTime → don't add it again.
- Correction/withdrawal: the target is the patient's record of that measurement on the named date (and time if given); exactly one must match, else change nothing. PUT the whole resource as read (same id, subject, time, everything) with only the value (correction, status `corrected`) or only the status (`entered-in-error`) changed.
- Wrong patient: withdraw the record on the chart the note is written on (the note's header patient; `entered-in-error`); if the right patient is identified by name and MRN (name check as above), POST a new `final` record for them with the same code, effectiveDateTime (copied from the withdrawn record) and value(s).
- JSON must be valid (no trailing commas).
