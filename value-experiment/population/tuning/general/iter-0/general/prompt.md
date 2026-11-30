A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

The records are on a FHIR R4 server, and you have three tools. `get` makes one GET of it (what follows the base url: `Patient?_count=100`, `Observation?patient=<id>&code=<system>|<code>`); a search answers a page, a Bundle with `total` and a `next` link. `python` runs a Python 3 program (standard library; the environment variable FHIR_BASE is the server's base url): fetch what the question needs, work out each patient's answer, and write the answers to a file as one JSON object from patient id to answer. Then call `finish` with that file's name.
