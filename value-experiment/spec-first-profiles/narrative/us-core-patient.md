## Resource Profile: US Core Patient Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-patient   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 5   | Computable Name: USCorePatientProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.50

The US Core Patient Profile inherits from the FHIR Patient resource; refer to it for scope and usage definitions. This profile meets the requirements of the U.S. Core Data for Interoperability (USCDI) Patient Demographics/Information Data Class. It sets minimum expectations for the Patient resource to record, search, and fetch basic demographics and other administrative information about an individual patient. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for this profile:

- Query for Patient demographic information using Medical Record Number (MRN), which is a type of identifier. The MRN is identifiable by identifier.system and may be location specific.
- Query for Patient demographic information using first name, last name, and birthdate.

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each Patient Must Have:

- a patient identifier (e.g., MRN)
- a patient name

Each Patient Must Support:

- a birth date
- an address1

Additional USCDI Requirements:

These Additional USCDI Requirements elements are not Mandatory or Must Support but are required for ONC Health IT certification testing and are included in the formal definition of the profile and the Patient examples.

- contact detail (e.g., a telephone number or an email address)
- a communication language2
- Interpreter Needed flag2
- a race2
- an ethnicity2
- a tribal affiliation
- sex3
- date of death2
- address use2
- address period2
- name use2
- name period2
- suffix2

1,2,3 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

- 2Notes for Race, Ethnicity, Date of Death, Name to Use, Previous Name, Suffix, Previous Address, Interpreter Needed, and Preferred Language USCDI Data Elements:

- The Complex Extensions for Race and Ethnicity allow for one or more codes of which: Must Support at least one category code from the OMB Race and Ethnicity Category Value Sets that draw from the Race & Ethnicity - CDC (CDCREC) code system.

- MAY include additional codes from the detailed ethnicity and detailed race value sets drawn from the Race & Ethnicity - CDC (CDCREC) code system.§,§
- SHALL include a text description.§,§
- Date of Death is communicated using the Patient.deceasedDateTime element.

- Although Patient.deceased[x] is marked as 𝗔𝗗𝗗𝗜𝗧𝗜𝗢𝗡𝗔𝗟 𝗨𝗦𝗖𝗗𝗜, Certifying Systems are not required to support both, but SHALL support at least Patient.deceasedDateTime.§
- Systems SHALL represent Previous name by setting Patient.name.use to "old" or providing an end date in Patient.name.period or doing both.§
- Systems SHALL represent Suffix using the Patient.name.suffix element.§
- Systems SHALL represent Previous Address by setting Patient.address.use to "old" or providing an end date in Patient.address.period or doing both.§
- Servers SHOULD and Certifying Systems SHALL use the US Core Interpreter Needed Extension on this profile or the US Core Encounter Profile to communicate whether a patient needs an interpreter.§,§

- Although the extension is marked as an Additional USCDI Requirement on both US Core Patient and US Core Encounter Profiles, the Certifying Server system is not required to support the extension on both profiles but SHALL support the extension on at least one.§ The Certifying Client application SHALL support the extension on both profiles.§,§
- Systems SHOULD designate the patient's preferred language in the Patient.communication.preferred element.§
- The Patient example demonstrates how these elements are represented
- 1For new and updated records, Certifying Systems SHALL and non-Certifying Systems SHOULD enable the users who enter patient addresses to follow the Project US@ Technical Specification for Patient Addresses Final Version 1.0, which is required by the USCDI Patient Demographics Data Class§,§

- Consult this specification for details about the format for the Address datatypes elements, especially Patient.address.line and Patient.address.city.
- Note: Both Certifying and non-Certifying systems MAY choose not to use Project US@ for historical records or documents that are not exposed through FHIR-based APIs.§
- 1 For Patient.address.state, this profile uses USPS Two Letter Alphabetic Codes for US states. When encoding addresses outside the US, systems SHOULD use the ISO 3166 subdivision codes.§
- 3The US Core Individual Sex Extension represents the U.S. Core Data for Interoperability (USCDI) data element "Sex". Refer to the FHIR R5 Patient Resource for other interoperability considerations with regards to patient sex
- Provenance and the FHIR Extension Target Element can document how individual patient demographic data was captured. See Element Level Provenance on the Basic Provenance page for more information.
- The Patient's Social Security Numbers SHOULD NOT be used as a patient identifier in Patient.identifier.value.§ There is increasing concern over using Social Security Numbers in healthcare due to the risk of identity theft and related issues. Many payers and providers have purged them from their systems and filtered them out of incoming data.

Usages:

- Refer to this Profile: US Core ADI DocumentReference Profile, US Core AllergyIntolerance Profile, US Core Average Blood Pressure Profile, US Core Care Experience Preference Profile... Show 33 more, US Core CarePlan Profile, US Core CareTeam Profile, US Core Condition Encounter Diagnosis Profile, US Core Condition Problems and Health Concerns Profile, US Core Coverage Profile, US Core Device Profile, US Core DiagnosticReport Profile for Laboratory Results Reporting, US Core DiagnosticReport Profile for Report and Note Exchange, US Core DocumentReference Profile, US Core Encounter Profile, US Core FamilyMemberHistory Recorder Extension, US Core FamilyMemberHistory Profile, US Core Goal Profile, US Core Immunization Profile, US Core MedicationDispense Profile, US Core MedicationRequest Profile, US Core Observation ADI Documentation Profile, US Core Observation Clinical Result Profile, US Core Observation Occupation Profile, US Core Observation Pregnancy Intent Profile, US Core Observation Pregnancy Status Profile, US Core Observation Screening Assessment Profile, US Core Observation Sexual Orientation Profile, US Core Procedure Profile, US Core Provenance Profile, US Core QuestionnaireResponse Profile, US Core RelatedPerson Profile, US Core ServiceRequest Profile, US Core Simple Observation Profile, US Core Smoking Status Observation Profile, US Core Specimen Profile, US Core Treatment Intervention Preference Profile and US Core Vital Signs Profile
- Examples for this Profile: Patient/child-example, Patient/deceased-example, Patient/example and Patient/infant-example
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (copyright)
