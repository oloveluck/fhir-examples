# Changes in version 3

- Treatment type code system (`http://example.org/fhir/dental/CodeSystem/treatment-type`,
  taken by `ServiceRequest.code`): added `implant` (Implant) and `fissure-sealant`
  (Fissure sealant); withdrawn `amalgam-filling` (Amalgam filling), which is no longer allowed.
  The new codes are not `scale-polish`, so under R5 they require the tooth.
- New rule R6 (planned treatment): when the plan status is `completed`, the planned date
  (`occurrenceDateTime`) is required.
- Nothing else changed.
