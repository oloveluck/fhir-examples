## Resource Profile: US Core ServiceRequest Profile

  | Official URL: http://hl7.org/fhir/us/core/StructureDefinition/us-core-servicerequest   | Version: 9.0.0
  |   Standards status:  Trial-use   |  Maturity Level: 4   | Computable Name: USCoreServiceRequestProfile
  |  Other Identifiers: OID:2.16.840.1.113883.4.642.40.2.42.60

The US Core ServiceRequest Profile inherits from the FHIR ServiceRequest resource; refer to it for scope and usage definitions. This profile sets minimum expectations for recording, searching, and fetching the ServiceRequest information. It specifies which core elements, extensions, vocabularies, and value sets SHALL be present and constrains how the elements are used. Providing the floor for standards development for specific use cases promotes interoperability and adoption.

Example Usage Scenarios:

The following are example usage scenarios for this profile:

- Query for a specific procedure or test request, such as an electrocardiogram (ECG) order or a referral to a support program.
- Query for a specific service offered to a patient, such as a referral to a support program.
- Query for a category of service request (e.g., all cardiology requests)

### Mandatory and Must Support Data Elements

The following data elements must always be present (Mandatory definition) or must be supported if the data is present in the sending system (Must Support definition). They are presented below in a simple human-readable explanation. Profile specific guidance and examples are provided as well. The Formal Views below provides the formal summary, definitions, and terminology requirements.

Each Service Request Must Have:

- a status
- an intent code indicating whether the request is a proposal, plan, or order.
- a code defining what is being requested1
- a patient

Each Service Request Must Support:

- a category2
- the encounter in which the request was created
- when requested service should happen
- when the request was made
- the requester3

Additional USCDI Requirements:

This Additional USCDI Requirements element is not Mandatory or Must Support but is required for ONC Health IT certification testing and is included in the formal definition of the profile and the ServiceRequest examples.

- the name of the test, procedure, or service to be performed
- a reason or indication for referral or consultation4

1,2,3,4 see guidance below

### Profile Specific Implementation Guidance

This section provides detailed implementation guidance for the US Core Profile to support implementation and certification.

-

For more information on exchanging Social Determinants of Health (SDOH) service requests, See the Screening and Assessments guidance page.
-

4Servers and Clients SHALL support both US Core ServiceRequest and US Core Procedure Profiles for communicating the reason or justification for a referral as Additional USCDI Requirements.§,§ Typically, the reason or justification for a referral or consultation is communicated through Procedure.basedOn linking the Procedure to the US Core ServiceRequest Profile that includes either ServiceRequest.reasonCode or ServiceRequest.reasonReference. When the Procedure does not have an associated ServiceRequest, it is communicated through the US Core Procedure Profile's Procedure.reasonCode or Procedure.reasonReference. Depending on the procedure being documented, a Server will select the appropriate Profile to use.

- Although both ServiceRequest.reasonCode and ServiceRequest.reasonReference are marked as Additional USCDI Requirements, the certifying Server system is not required to support both, but SHALL support at least one of these elements.§ The certifying Client application SHALL support both elements.§

- when using ServiceRequest.reasonReference:

- Servers SHALL support at least one target resource in ServiceRequest.reasonReference.§ Clients SHALL support all target resources.§
- The referenced resources SHOULD be a US Core Profile as documented in Referencing US Core Profiles.§

- 3The profile element ServiceRequest.requester communicates the individual level provenance author data corresponding to the U.S. Core Data for Interoperability (USCDI) Provenance Author Data Elements.

#### USCDI Laboratory Order, Imaging Order, Clinical Test Order, and Procedure Order Data Elements

-

2The Must Support ServiceRequest.category is bound, at a minimum, to the US Core ServiceRequest Category Codes, and other category codes MAY be used.§ API consumers MAY query by category when accessing patient information.§ For the USCDI Laboratory Order, Imaging Order, Clinical Test Order, and Procedure Order Data Elements, implementers SHOULD use the corresponding category codes listed in the table below.§ For example, laboratory orders would have the category code "108252007" (Laboratory procedure).

  | USCDI Order Data Element  | Category Codes
  | Laboratory Order  | 108252007 Laboratory procedure (procedure)
  | Imaging Order  | 363679005 Imaging (procedure)
  | Clinical Test Order  | 386053000 Evaluation procedure (procedure),
410606002 Social service procedure (procedure), or
387713003 Surgical procedure (procedure)
  | Procedure Order  | 386053000 Evaluation procedure (procedure),
410606002 Social service procedure (procedure), or
387713003 Surgical procedure (procedure)
-

1The ServiceRequest.code is bound to US Core Procedure Codes, a broadly defined value set that accommodates many healthcare domains. However, implementers SHOULD constrain the value set to a subset for a particular domain.§ The table below identifies value set bindings for the USCDI Laboratory Order, Imaging Order, and Clinical Test Order Data Elements. Implementers SHOULD conform to the binding strengths listed for each USCDI Order context.§ For example, laboratory orders have an extensible binding to the LOINC Common Laboratory Orders Value Set. Note that the USCDI Class Procedure Order Data Element binding is unconstrained.

  | USCDI Order Data Element  | Binding  | Binding Strength  | Comments
  | Laboratory Order  | LOINC Common Laboratory Orders Value Set  | extensible  | The LOINC Common Laboratory Orders Value Set is a ‘starter set’ for mapping commonly used laboratory orders. It does not attempt to include all possible laboratory order codes. For additional information on LOINC Common Laboratory Orders Value Set, refer to www.loinc.org/usage/orders.
  | Imaging Order  | LOINC Radiology Codes  | preferred  | The LOINC Radiology Codes include all imaging codes minus concepts that are deprecated or discouraged.
  | Clinical Test Order  | LOINC Clinical Test Codes  | preferred  | LOINC Clinical Test Codes include non-laboratory and non-imaging clinical test codes that represent clinical tests.

#### USCDI Portable Medical Order (PMO) Data Element

- The US Core ADI DocumentReference Profile can communicate the contents of a PMO document, satisfying USCDI's Portable Medical Order Data Element. However, the US Core ServiceRequest Profile MAY be used to represent a derived "actionable" order based on a PMO.§ Unlike a PMO, this order is only relevant to the active encounter, and would not follow the patient across care settings. The ServiceRequest DNR Example demonstrates this use case.
-

The ServiceRequest.category SHOULD be bound to Portable Medical Order Categories§, and ServiceRequest.code SHOULD be aligned with the appropriate Category as follows:§

  | PMO Category Code  | PMO Code Set
  | 100822-6 (Cardiopulmonary resuscitation orders)  | Cardiopulmonary Resuscitation Order Options
 Cardiopulmonary Resuscitation Order Procedures
  | 100823-4 (Initial portable medical treatment orders)  | Initial Treatment portable medical Order Options
  | 100824-2 (Additional portable medical orders or instructions)  | Additional Portable Medical Order Procedures
  | 100825-9 (Medically assisted nutrition orders)  | Medically Assisted Nutrition Order Options
- The ServiceRequest.requester refers to the clinician who enters the derivative order. This clinician can differ from the author of the original PMO document.
- The US Core ADI DocumentReference Profile indexing the PMO SHOULD be referenced in ServiceRequest.reasonReference.§

Usages:

- Refer to this Profile: US Core Procedure Profile
- Examples for this Profile: ServiceRequest/bmp, ServiceRequest/cbc, ServiceRequest/chest-xray, ServiceRequest/ekg... Show 3 more, ServiceRequest/foodpantry-referral, ServiceRequest/rehab and ServiceRequest/servicerequest-dnr-example1
- CapabilityStatements using this Profile: US Core Client CapabilityStatement and US Core Server CapabilityStatement

You can also check for usages in the FHIR IG Statistics

Changes since version 8.0.1:
- The resource metadata has changed (copyright)
- One or more text definitions, invariants or bindings have changed
