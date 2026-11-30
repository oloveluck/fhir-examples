# PREPARED

`fhirdb.py` — loads one patient's FHIR resources into SQLite tables shaped like the MIMIC-IV
tables the questions were written for (patients, admissions, icustays, transfers, labevents,
d_labitems, chartevents, outputevents, d_items, prescriptions, microbiologyevents, procedures_icd,
diagnoses_icd). Usage and the query conventions are in your instructions:

    from fhirdb import db, q, find
    con = db("<patient FHIR id>"); q(con, "SELECT ...")
