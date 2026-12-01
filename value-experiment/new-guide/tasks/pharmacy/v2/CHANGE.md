# Changes in version 2

- Adherence check (`adherence-check`): new **required** item "How adherence was assessed",
  recorded in `Observation.method` (exactly 1), coded from the new list **assessment-method**
  (`http://example.org/fhir/pharmacy/CodeSystem/assessment-method`): `patient-report`,
  `dose-count`, `refill-record`. No other code is allowed.
- An adherence check without `method` no longer meets the brief.
- Nothing else has changed.
