A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The records are in a FHIR R4 store, and you have three tools. `describe` says what the store holds (`data`: the types; `data/Observation`: a type's codes, units, dates and elements; `Observation/<id>`: one resource). `query` reads and computes: a FHIR `search`, `find` for words, a `fhirpath` expression, and `cql` — a whole CQL library (`library Q version '1'`, `using FHIR version '4.0.1'`, `include FHIRHelpers version '4.0.1'`, `context Patient`, then defines), run for every patient, a row a patient and a column a define; give it a `name`. Then call `finish` with that name and the define that holds each patient's answer.
