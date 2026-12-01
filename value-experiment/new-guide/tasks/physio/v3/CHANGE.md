# Changes in version 3

- Body region list (`http://example.org/fhir/physio/CodeSystem/body-region`): added
  `upper-back` (Upper back) and `lower-back` (Lower back); withdrew `back` (Back), which is
  no longer allowed in any `bodySite`.
- New rule 8: a treatment session whose session type is `initial-assessment` requires at
  least one body region (`bodySite`).
- Nothing else has changed.
