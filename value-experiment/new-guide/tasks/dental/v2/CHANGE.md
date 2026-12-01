# Changes in version 2

- Planned treatment (`planned-treatment`, ServiceRequest): new **required** item P11,
  *Estimated fee*, in the new extension `estimated-fee`
  (`http://example.org/fhir/dental/StructureDefinition/estimated-fee`), `valueMoney`, exactly
  one, amount required and not negative, currency required and fixed to `GBP`.
- A planned treatment without an estimated fee no longer conforms.
- Nothing else changed.
