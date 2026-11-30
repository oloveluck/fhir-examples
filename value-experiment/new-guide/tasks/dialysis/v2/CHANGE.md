# Changes in version 2 (since version 1)

- **Added** to the home dialysis session (`home-hd-session`): a REQUIRED item, the
  fluid removed during the session, in the new extension `ultrafiltration-volume`
  (http://example.org/fhir/dialysis/StructureDefinition/ultrafiltration-volume),
  1..1 on the Procedure, `valueQuantity` in UCUM `mL`, value from 0 to 6000.
  A session record without it no longer conforms.
- Nothing else has changed.
