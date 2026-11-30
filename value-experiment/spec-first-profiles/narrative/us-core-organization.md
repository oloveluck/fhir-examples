## Resource Profile: US Core Organization Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-organization   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 5   | Computable Name: USCoreOrganizationProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.49

The US Core Organization Profile inherits from the FHIR Organization resource; refer to it for scope and usage definitions. This profile sets minimum expectations for the Organization resource to record, search, and fetch patient or provider organization information. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for this profile:

- Query by organization name or NPI

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each Organization Must Have:

- A status of the organization (i.e., whether it is still active )
- A name

Each Organization Must Support:

- An identifier1
- A list of contact information
- An address2

1,2 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

- 1Systems SHALL support National Provider Identifier (NPI) for organizations§ and SHOULD support Clinical Laboratory Improvement Amendments (CLIA) for laboratories and the National Association of Insurance Commissioners NAIC Company code (sometimes called "NAIC Number" or "cocode") for payers.§,§
- 2 For Organization.address.state, this profile uses USPS Two Letter Alphabetic Codes for US states. When encoding addresses outside the US, systems SHOULD use the ISO 3166 subdivision codes.§

Usages:

- Refer to this Profile: US Core ADI DocumentReference Profile, US Core Average Blood Pressure Profile, US Core Care Experience Preference Profile, US Core CarePlan Profile... Show 25 more, US Core CareTeam Profile, US Core Coverage Profile, US Core DiagnosticReport Profile for Laboratory Results Reporting, US Core DiagnosticReport Profile for Report and Note Exchange, US Core DocumentReference Profile, US Core Encounter Profile, US Core Immunization Profile, US Core Location Profile, US Core MedicationDispense Profile, US Core MedicationRequest Profile, US Core Observation ADI Documentation Profile, US Core Observation Clinical Result Profile, US Core Observation Occupation Profile, US Core Observation Pregnancy Intent Profile, US Core Observation Pregnancy Status Profile, US Core Observation Screening Assessment Profile, US Core PractitionerRole Profile, US Core Procedure Profile, US Core Provenance Profile, US Core QuestionnaireResponse Profile, US Core ServiceRequest Profile, US Core Simple Observation Profile, US Core Smoking Status Observation Profile, US Core Treatment Intervention Preference Profile and US Core Vital Signs Profile
- Examples for this Profile: Acme Labs, Acme Health Plan, Acme Clinic, Holy Healthcare and Saint Luke's Hospital of Kansas City
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (description, copyright)
