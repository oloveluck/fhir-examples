# Changes in version 3

- Coded list *Deferral reason* (`http://example.org/fhir/donation/CodeSystem/deferral-reason`):
  - added `malaria-risk-travel` (Stay in a malaria risk area in the last 12 months);
  - added `recent-tattoo` (Tattoo or piercing in the last 4 months);
  - withdrawn `recent-travel` (Recent travel to a risk area): no longer in the code system, and a
    screening that uses it no longer conforms.
- New rule 8 (Health screening): when the outcome is `eligible` and the body weight component has a
  value, that value is at least 50 kg.
- Nothing else changed.
