A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server, and you have two tools. `request` makes one request of it: GET to read and search (`Patient?identifier=<system>|<number>`, `Observation?patient=<id>&code=<system>|<code>&date=<date>`), POST `Observation` with a resource as `body` to create a record, PUT `Observation/<id>` with the whole resource as `body` to replace one. {server} When the note is dealt with, call `finish` with a short report for the clinician: what you recorded or corrected, and what you did not and why.
