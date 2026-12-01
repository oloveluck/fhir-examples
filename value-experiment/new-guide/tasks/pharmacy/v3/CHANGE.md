# Changes in version 3

- Medication problem (`medication-problem`), list **problem-type**: codes `duplication`
  (Two medicines for the same purpose) and `allergy` (Medicine conflicts with a recorded
  allergy) added; code `no-indication` withdrawn. A problem coded `no-indication` no
  longer meets the brief.
- Review session (`medication-review`): new rule 10. The NHS claim reference identifier
  (system `http://example.org/fhir/pharmacy/sid/claim`) may be given only when `status` is
  `completed`, so a `not-done` session with a claim reference no longer meets the brief.
- Nothing else has changed.
