# Changes in version 2 (since version 1)

- Added: Observation `issued` (Released at) — REQUIRED, exactly one, an instant in UTC ending in `Z`.
  An Observation written without it, or with another offset, is refused.
- Added: rule R8 — the day of `issued` is not before `effectiveDateTime`.
- Added: query Q9 — results of one order, `GET /Observation?based-on=ServiceRequest/sr1`
  (FHIR R4 search parameter `based-on`, reference, `Observation.basedOn`).
- Everything else is unchanged.
