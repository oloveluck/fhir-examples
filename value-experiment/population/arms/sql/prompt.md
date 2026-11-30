A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The records are in a FHIR R4 store, and you have three tools. `describe` says what the store holds (`data`: the types; `data/Observation`: a type's codes, units, dates and elements; `Observation/<id>`: one resource). `query` reads and computes: a FHIR `search`, `find` for words, a `fhirpath` expression, a `view` — a table over one resource type, `SELECT <FHIRPath> AS <column>, … FROM <Type> [WHERE <FHIRPath>]`, which a `name` makes a table — and `sql`, one SELECT (SQLite) over the views and results by name. Then call `finish` with the name of an SQL result that has a column `patient` (the patient's id) and the column that holds each patient's answer.
