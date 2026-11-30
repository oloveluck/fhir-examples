## Resource Profile: US Core Condition Problems and Health Concerns Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 4   | Computable Name: USCoreConditionProblemsHealthConcernsProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.18

The US Core Condition Problems and Health Concerns Profile inherits from the FHIR Condition resource; refer to it for scope and usage definitions. US Core version 5.0.0 split the US Core Condition Profile into this profile and the US Core Condition Encounter Diagnosis Profile. This profile meets the requirements of the U.S. Core Data for Interoperability (USCDI) Problems, Health Concerns, and SDOH Problems/Health Concerns Data Elements. It sets minimum expectations for the Condition resource to record, search, and fetch information about a condition, diagnosis, or another event, situation, issue, or clinical concept documented and categorized as a problem or health concern, including information about a Social Determinants of Health related condition. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present in the resource and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for this profile:

- Query for a Patient's current or historical problems and health concerns
- Record or update a Patient's problems and health concerns

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each Condition Must Have:

- a category code of "problem-list-item" or "health-concern"
- a code that identifies the condition1
- a patient

Each Condition Must Support:

- a timestamp when the resource last changed2
- a clinical status of the condition (e.g., active or resolved)
- a verification status
- a date of diagnosis2
- a date of onset2
- an abatement date2
- a date when recorded2

Additional USCDI Requirements:

These Additional USCDI Requirements elements are not Mandatory or Must Support but are required for ONC Health IT certification testing and are included in the formal definition of the profile and the Condition examples.

- additional health status/assessment categories3
- a recorder4

1,2,3,4 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

- For Encounter Diagnosis, use the US Core Condition Encounter Diagnosis Profile.[§][CONF-0330]
- 1Unless exchanging legacy or text-only data, condition codes SHOULD be taken from SNOMED CT and ICD-10-CM, USCDI's applicable vocabulary standards for the Problem Data Element.§

- When using ICD codes, only non-header ICD-10-CM codes SHOULD be used.§
- The US Core Condition Codes value set supports ICD-9-CM for historical purposes only.
- See the Screening and Assessments guidance page for more information when exchanging Social Determinants of Health (SDOH) Problems/Health Concerns.
- 3The "problem-list-item" or "health-concern" category is required.

- Certifying Systems must support, at a minimum, a category of "sdoh" and SHOULD support the other US Core Simple Observation Category codes.§
- If the category is "problem-list-item", Condition.clinicalStatus SHOULD be present.§
- 2The assertedDate Extension represents the date of diagnosis. The Condition.onsetDateTime represents the date of onset, or the date or estimated date when signs or symptoms of a condition began. The Condition.abatementdateTime is the date of resolution or remission. And the Condition.recordedDate is the date the record was created in the system. Since users don't always capture these four values, they will not always be available for Servers to share with Clients.
- 2See the US Core General Guidance page for Searching Using lastUpdated. Updates to .meta.lastUpdated SHOULD reflect:

- New problems and health concerns.§
- Changes in the clinical status or verifications status of problems or health concerns.§

- 4The profile elements Condition.asserter and Condition.recorder communicate the individual level provenance author data corresponding to the U.S. Core Data for Interoperability (USCDI) Provenance Author Data Elements.

Usages:

- Refer to this Profile: US Core CarePlan Profile and US Core Encounter Profile
- Examples for this Profile: Condition/condition-SDOH-example, Condition/condition-duodenal-ulcer-res, Condition/condition-duodenal-ulcer and Condition/health-concern-example
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (description, copyright)
- The data elements list has changed
- One or more text definitions, invariants or bindings have changed
