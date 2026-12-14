# Changes in version 2

- Added: a pupil (Patient) must now record its school: the new required item **School**, `managingOrganization` holding an `identifier` with system `http://example.org/fhir/immunisation/school-urn` and a 6-digit URN as value. Patients without it, or with any other value, are refused.
- Added: query **Q9**, batch recall — `GET /Immunization?lot-number=…` (FHIR string search on `Immunization.lotNumber`: starts with, ignoring case).
- Everything else is as in version 1.
