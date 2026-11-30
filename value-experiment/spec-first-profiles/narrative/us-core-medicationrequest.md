## Resource Profile: US Core MedicationRequest Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-medicationrequest   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 5   | Computable Name: USCoreMedicationRequestProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.40

The US Core MedicationRequest Profile inherits from the FHIR MedicationRequest resource; refer to it for scope and usage definitions. This profile meets the requirements of the U.S. Core Data for Interoperability (USCDI) Medications Data Class. This profile sets minimum expectations for the MedicationRequest resource to record, search, and fetch a patient's medication prescriptions or orders. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present in the resource and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for the US Core-MedicationRequest profile. See the Medication List section for guidance on accessing a patient's medications:

- Fetching all medications that have been prescribed to a patient
- Fetching all active medications that have been prescribed to a patient
- Fetching all medications that have been prescribed to a patient during a particular encounter
- Record or update medications that have been prescribed for a patient

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each MedicationRequest Must Have:

- a status
- an intent code
- a medication1
- a patient

Each MedicationRequest Must Support:

- the category (e.g., Discharge Medication)
- the reported flag or reference signaling that information is from a secondary source such as a patient2
- the encounters
- a prescriber3
- a date for when written
- free text dosage instructions (the SIG)
- when medication should be administered
- the route of administration
- the dose and rate
- the amount dispensed and number of refills

Additional USCDI Requirements:

These Additional USCDI Requirements elements are not Mandatory or Must Support but are required for ONC Health IT certification testing and are included in the formal definition of the profile and the MedicationRequest examples.

- the reason or indication for the prescription4
- reported adherence to prescribed medication instructions5

1,2,3,4,5 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

- See the Medication List section for guidance on accessing a patient's medications, including over-the-counter (OTC) medications and other substances taken for medical and recreational use.

- Servers SHALL return all active medications following the Get All Active Medications guidance.§ It is always best practice to confirm this list with the patient or caregiver.
- When recording "self-prescribed" medication, requester SHOULD be used to indicate the Patient or RelatedPerson as the prescriber.§
- 1 This Profile can represent a medication using a code or reference a Medication resource.

- The Server systems are not required to support both a code and a reference, but SHALL support at least one of these methods.§
- The Client application SHALL support all methods.§,§
- When using a code, RXNorm concepts are used. They are defined as an extensible binding to .medicationCodeableConcept. USCDI recommends the National Drug Codes (NDC) as an optional terminology. They MAY be supplied as an additional coding element.§

- Systems that primarily rely on NDC codes instead of RxNorm to represent medications can use the National Library of Medicine's (NLM) NDC to RxNorm mappings to aid in additional codings.
- When referencing a Medication resource in .medicationReference, the resource may be contained or an external resource.§,§ If an external reference to a Medication resource is used, the Server SHALL support the _include parameter for searching this element.§

-

3The profile elements MedicationRequest.requester and MedicationRequest.reportedReference communicate the individual level provenance author data corresponding to the U.S. Core Data for Interoperability (USCDI) Provenance Author Data Elements.
- 2The MedicationRequest resource can represent that information is from a secondary source using either the flag MedicationRequest.reportedBoolean or a reference using MedicationRequest.reportedReference.

- Although both are marked as Must Support, the Server system is not required to support both, but SHALL support at least one of these elements.§
- The Client application SHALL support both elements.§,§
- 4The MedicationRequest resource can communicate the reason or indication for treatment using either a code in MedicationRequest.reasonCode or a reference using MedicationRequest.reasonReference.

- Although both MedicationRequest.reasonCode and MedicationRequest.reasonReference are marked as Additional USCDI Requirements. The certifying Server system is not required to support both, but SHALL support at least one of these elements.§ The certifying Client application SHALL support both elements.§,§

- when using MedicationRequest.reasonReference:

- Servers SHALL support at least one target resource in MedicationRequest.reasonReference.§ Clients SHALL support all target resources in MedicationRequest.reasonReference.§
- The referenced resources SHOULD be a US Core Profile as documented in Referencing US Core Profiles.§
- Source EHR identifiers SHOULD be included to support deduplication across MedicationRequest resources.§ Exposing the EHR identifiers helps Client applications identify duplicates.
- 5This profile uses the US Core Medication Adherence Extension to report medication adherence. This extension communicates whether a medication has been consumed according to instructions.[§][CONF-0406]

Usages:

- Refer to this Profile: US Core MedicationDispense Profile
- Examples for this Profile: MedicationRequest/medicationrequest-coded-oral-axid, MedicationRequest/medicationrequest-contained-oral-axid, MedicationRequest/medicationrequest-referenced-oral-axid and MedicationRequest/self-tylenol
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (copyright)
- One or more text definitions, invariants or bindings have changed
