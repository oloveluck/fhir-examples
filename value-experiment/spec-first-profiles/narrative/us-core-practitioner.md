## Resource Profile: US Core Practitioner Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-practitioner   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 5   | Computable Name: USCorePractitionerProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.51

The US Core Practitioner Profile inherits from the FHIR Practitioner resource; refer to it for scope and usage definitions. This profile sets minimum expectations for the Practitioner resource to record, search, and fetch basic demographics and administrative information about an individual practitioner. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for this profile:

- Query for a practitioner by name or NPI
- Reference from other Resources

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each Practitioner Must Have:

- An identifier that Must Support a National Provider Identifier (NPI) if available1
- A name

Each PractitionerRole Must Support:

- Contact information2
- An Address3

1,2,3 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

- 1Other identifiers beyond NPI, such as the National Council of State Boards of Nursing Identifier (NCSBNID), may be used to uniquely refer to a practitioner when appropriate.
- 2The Practitioner and PractitionerRole directly and indirectly communicate the address(es) and contact information of the practitioner. Servers that support only the US Core Practitioner Profile and do not support the US Core PractitionerRole Profile SHALL provide implementation-specific guidance on how to access a provider's location and contact information using only the Practitioner resource.§

- Although Practitioner.address is marked as Must Support, the Server system MAY choose not to support it if they support the US Core PractitionerRole Profile,§ but SHALL support it if they do not support the US Core PractitionerRole Profile.§ The Client application SHALL support both.§
- It is important to balance the privacy of healthcare workers with the patient's right to access information. Only professional/work contact information about the practitioner SHOULD be available to the patient (such as a work address or office telephone number).§
- This profile may be referenced by different capability statements, such as the Conformance requirements for the US Core Server or a provider directory capability statement.
- 3 For Practitioner.address.state, this profile uses USPS Two Letter Alphabetic Codes for US states. When encoding addresses outside the US, systems SHOULD use the ISO 3166 subdivision codes.§

Usages:

- Refer to this Profile: US Core ADI DocumentReference Profile, US Core AllergyIntolerance Profile, US Core Average Blood Pressure Profile, US Core Care Experience Preference Profile... Show 28 more, US Core CarePlan Profile, US Core CareTeam Profile, US Core Condition Encounter Diagnosis Profile, US Core Condition Problems and Health Concerns Profile, US Core DiagnosticReport Profile for Laboratory Results Reporting, US Core DiagnosticReport Profile for Report and Note Exchange, US Core DocumentReference Profile, US Core Encounter Profile, US Core FamilyMemberHistory Recorder Extension, US Core Goal Profile, US Core Immunization Profile, US Core MedicationDispense Profile, US Core MedicationRequest Profile, US Core Observation ADI Documentation Profile, US Core Observation Clinical Result Profile, US Core Observation Occupation Profile, US Core Observation Pregnancy Intent Profile, US Core Observation Pregnancy Status Profile, US Core Observation Screening Assessment Profile, US Core PractitionerRole Profile, US Core Procedure Profile, US Core Provenance Profile, US Core QuestionnaireResponse Profile, US Core ServiceRequest Profile, US Core Simple Observation Profile, US Core Smoking Status Observation Profile, US Core Treatment Intervention Preference Profile and US Core Vital Signs Profile
- Examples for this Profile: Practitioner/practitioner-1, Practitioner/practitioner-2, Practitioner/practitioner-3 and Practitioner/practitioner-pharmacist
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (copyright)
- The data elements list has changed
