# Changes in version 2

- Vision reading (`vision-screening-reading`): new **required** item "Glasses worn". It is the extension `spectacles-worn` (`http://example.org/fhir/screening/StructureDefinition/spectacles-worn`), `valueBoolean`, given exactly once at the root of the Observation. A vision reading without it no longer meets the brief.
- Nothing else has changed.
