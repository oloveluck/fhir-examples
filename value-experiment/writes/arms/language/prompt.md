A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are in a FHIR R4 store, and you have five tools. `describe` and `query` read it (`query` with language `search`: `Patient?identifier=<system>|<number>`, `Observation?patient=<id>&code=<system>|<code>&date=<date>`). `stage` takes FHIR Shorthand — an Instance of Observation for each new record; for a stored record, an Instance named `Observation/<id>` with only the rules that change — and answers what it would change, checked against the clinic's rules; `commit` writes a stage. When the note is dealt with, call `finish` with a short report for the clinician: what you recorded or corrected, and what you did not and why.
