RuleSet: Serves(type)
* rest.resource[+].type = #{type}

RuleSet: Does(interaction)
* rest.resource[=].interaction[+].code = #{interaction}

RuleSet: Searches(name, type)
* rest.resource[=].searchParam[+].name = "{name}"
* rest.resource[=].searchParam[=].type = #{type}

Instance: immunisation-server
InstanceOf: CapabilityStatement
Usage: #definition
* status = #active
* date = "2026-12-01"
* kind = #requirements
* fhirVersion = #4.0.1
* format = #json
* rest.mode = #server

* insert Serves(Patient)
* rest.resource[=].profile = Canonical(Pupil)
* rest.resource[=].documentation = "A write of a Patient SHALL be refused when the store holds another Patient (a different id; the Patient being written is not compared with its own earlier version; deleted Patients are not held) whose identifier value (the pupil number) equals the identifier value of the written Patient. A deleted Patient's pupil number may be reused."
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(delete)
* insert Does(search-type)
* insert Does(history-instance)
* insert Searches(identifier, token)
* insert Searches(birthdate, date)
* insert Searches(family, string)

* insert Serves(Consent)
* rest.resource[=].profile = Canonical(SchoolConsent)
* rest.resource[=].referencePolicy = #enforced
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(search-type)
* insert Does(history-instance)
* insert Searches(patient, reference)
* insert Searches(status, token)

* insert Serves(Immunization)
* rest.resource[=].profile = Canonical(Dose)
* rest.resource[=].referencePolicy = #enforced
* rest.resource[=].documentation = "A write of an Immunization SHALL be refused when, among the Immunization records the store holds, the one with the same id as the written one has status entered-in-error, whatever the write contains (look the held record up by id among the records; do not rely on a previous-version argument alone). A write that creates an Immunization with status completed, or updates a held Immunization whose status is not completed so that it becomes completed, SHALL be refused unless the store holds a Consent with the same patient reference, status active, provision.type permit, a provision.code coding whose code equals the Immunization's vaccineCode coding code, and dateTime on or before the Immunization's occurrenceDateTime (compared as calendar days). An update of a held Immunization that is completed and stays completed SHALL NOT be checked against consents. A write that results in an Immunization with status completed SHALL be refused when the store holds another Immunization (a different id; the one being updated is not compared with its own earlier version) with status completed, the same patient reference, the same vaccineCode coding code and the same protocolApplied doseNumberPositiveInt."
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(search-type)
* insert Does(history-instance)
* rest.resource[=].searchInclude[+] = "Immunization:patient"
* insert Searches(patient, reference)
* insert Searches(vaccine-code, token)
* insert Searches(date, date)
* insert Searches(status, token)
* insert Searches(lot-number, string)
