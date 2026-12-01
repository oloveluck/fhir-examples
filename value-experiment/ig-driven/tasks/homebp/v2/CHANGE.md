# Changes in version 2

- Observation: new REQUIRED data item **Arm** — `bodySite`, exactly one coding from the new list
  *arm* (SNOMED CT `368208006` Left upper arm structure, `368209003` Right upper arm structure).
  A reading without it, or with any other code or system, is refused — on create and on update.
- New search parameter of the service's own, `body-site` (token, `Observation.bodySite`), and new
  query **Q9**: readings taken on an arm (`GET /Observation?patient=<id>&body-site=368209003`).
- Everything else is as in version 1.
