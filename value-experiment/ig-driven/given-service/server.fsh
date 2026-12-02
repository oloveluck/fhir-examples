// A service that takes writes of six AU Core profiles' resources. The published guide is a
// dependency; this guide is the service's own statement of what it does with it.
Alias: $aucore = http://hl7.org.au/fhir/core/StructureDefinition

RuleSet: Takes(type, profile)
* rest.resource[+].type = #{type}
* rest.resource[=].supportedProfile[+] = "http://hl7.org.au/fhir/core/StructureDefinition/{profile}"
* rest.resource[=].interaction[+].code = #read
* rest.resource[=].interaction[+].code = #create
* rest.resource[=].interaction[+].code = #update

Instance: aucore-write-service
InstanceOf: CapabilityStatement
Usage: #definition
* status = #active
* date = "2026-12-01"
* kind = #requirements
* fhirVersion = #4.0.1
* format = #json
* rest.mode = #server
* insert Takes(Patient, au-core-patient)
* insert Takes(Observation, au-core-diagnosticresult-path)
* insert Takes(Condition, au-core-condition)
* insert Takes(MedicationStatement, au-core-medicationstatement)
* insert Takes(PractitionerRole, au-core-practitionerrole)
* insert Takes(Practitioner, au-core-practitioner)
