RuleSet: Serves(type)
* rest.resource[+].type = #{type}

RuleSet: Does(interaction)
* rest.resource[=].interaction[+].code = #{interaction}

RuleSet: Searches(name, type)
* rest.resource[=].searchParam[+].name = "{name}"
* rest.resource[=].searchParam[=].type = #{type}

Instance: lab-server
InstanceOf: CapabilityStatement
Usage: #definition
* status = #active
* date = "2026-12-15"
* kind = #requirements
* fhirVersion = #4.0.1
* format = #json
* rest.mode = #server

* insert Serves(Patient)
* rest.resource[=].profile = Canonical(LabPatient)
* rest.resource[=].referencePolicy = #enforced
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(search-type)
* insert Does(history-instance)
* insert Searches(identifier, token)
* rest.resource[=].documentation = "A Patient is never deleted: a DELETE of a Patient SHALL be refused and the Patient SHALL stay as it was."

* insert Serves(ServiceRequest)
* rest.resource[=].profile = Canonical(LabServiceRequest)
* rest.resource[=].referencePolicy = #enforced
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(search-type)
* insert Does(history-instance)
* insert Searches(patient, reference)
* insert Searches(status, token)
* insert Searches(authored, date)
* rest.resource[=].documentation = "An update of a ServiceRequest (a PUT to an id the server already holds) SHALL be refused with a 4xx status, and the store left unchanged, when the ServiceRequest the server holds has the status completed or revoked. A DELETE of a ServiceRequest SHALL be refused and it SHALL stay as it was. A ServiceRequest SHALL be refused when its subject does not refer to a Patient the server holds."

* insert Serves(Observation)
* rest.resource[=].profile = Canonical(LabObservation)
* rest.resource[=].referencePolicy = #enforced
* insert Does(read)
* insert Does(create)
* insert Does(update)
* insert Does(delete)
* insert Does(search-type)
* insert Does(history-instance)
* insert Searches(patient, reference)
* insert Searches(code, token)
* insert Searches(date, date)
* insert Searches(status, token)
* insert Searches(based-on, reference)
* rest.resource[=].searchInclude[+] = "Observation:based-on"
* rest.resource[=].documentation = "A create or update of an Observation SHALL be refused with a 4xx status, and the store left unchanged, unless its basedOn refers to a ServiceRequest the server holds that has the same subject reference as the Observation, has the same code (the same code of the lab-test coding) as the Observation, and does not have the status revoked, and has an authoredOn that is not after the effectiveDateTime of the Observation (compared as calendar days). An update of an Observation (a PUT to an id the server already holds) SHALL be refused when the Observation the server holds has the status cancelled; and when the held Observation has the status final or corrected, the update SHALL be refused unless its status is corrected or cancelled. A held preliminary Observation may be updated to any status."
