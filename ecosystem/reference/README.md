# The reference engine for Clinical Reasoning

`org.opencds.cqf.fhir:cqf-fhir-cr` 4.17.0 (Maven Central; Apache-2.0; the engine HAPI's clinical
reasoning operations are built on), driven as a library. It plays the part HL7's validator and SUSHI
play elsewhere in this repository: its answers, case by case, are what this toolkit's Clinical
Reasoning operations are compared with (the fhir repository's `docs/ecosystem-alignment-plan.md`,
phase A).

`Bridge.java` only calls and prints: one JSON command per line in, one JSON line out, the engine's
answer or its exception. Its header is the command grammar. `../reference.rkt` asks it from Racket.

    ./build.sh fetch     # the engine's 130 jars into lib/ (222 MB, repo1.maven.org only), checked
                         # against lib.sha256, then javac; needs Java 21 and Maven
    ./build.sh           # javac only
    ./run.sh < commands.jsonl > answers.jsonl 2> engine.log

`lib/`, `classes/` and `m2/` are not committed. Once the jars are there it runs with no network
(tried under `unshare -n`).

## What it answers (tried 2026-12-12)

| Operation | Tried on | Result |
|---|---|---|
| Library evaluate | CQL IG, CDC opioid, WHO immunizations | works; CPG's Libraries are not found (note 2) |
| PlanDefinition `$apply` | all 13 CDC plans, CPG's CHF pathway, one WHO plan | works |
| ActivityDefinition `$apply` | CPG, CDC | works |
| Questionnaire `$populate` | one SDC form | in part: 6 of 9 expressions (note 4) |
| QuestionnaireResponse `$extract` | SDC PHQ-9 | observation-based works; the definition-based example throws |
| Measure evaluate | WHO `IMMZIND01`; three of CPG's | WHO works; CPG's throw |

Every Library of a package evaluated: CQL IG 7 of 13, CPG 0 of 21, CDC opioid 27 of 28, WHO 278 of
279, SDC 0 of 1. Against the engine's own tests jar: three PlanDefinition fixtures come back with no
difference from their expected JSON; two measure tests give the asserted counts.

A call takes 1 to 40 ms once a package is loaded and its CQL compiled (`"reuse": true`); the JVM
starts in 0.3 s, a process's first call takes 1 to 4 s, loading a package 0.2 to 1.4 s.

## Before trusting an answer

1. **Errors arrive as answers.** Library evaluate answers a Parameters with a part named
   `evaluation error`; `$apply` and `$populate` attach a contained OperationOutcome and carry on; a
   MeasureReport can have `status: error` with zero counts. Look for these before comparing values.
2. **A Library is found by `name` equal to the last step of its canonical**, and the CQL's own
   `library X version 'v'` must agree. CPG publishes `…/Library/sendmessage-library` whose CQL says
   `library SendMessage`: none of CPG's 21 Libraries evaluates. For CPG, truth is the guide's own
   worked examples.
3. **CQL is compiled from `text/cql`; published ELM is ignored.**
4. **Expression languages are read loosely.** `text/fhirpath` and `text/cql-expression` are both
   compiled as CQL; `text/cql` is an identifier unless it holds a `.`; `application/x-fhir-query`
   is never run. For forms, an answer it gives is evidence; one it lacks is not.
5. **Terminology is the loaded ValueSets, naively**: the expansion, else the codes a compose
   lists. A compose with filters is refused; a ValueSet that is not loaded throws.
6. **`Now()` is the machine's clock**: the processors take no evaluation time.
7. **Its Parameters encoding of CQL values is its own**: against the CQL IG's published
   type-mapping example, 14 of 43 definitions are identical. Compare values, not shapes.
8. **Packages loaded into one repository replace one another by `Type/id`** (said on standard
   error).
9. What the bridge does beyond calling: reads a reference as a canonical or an id by its form;
   makes a measure period's dates whole days (UTC unless `"zone"`); passes over JSON files with
   no `resourceType`.

## For extraction (read 2026-12-13)

`../forms-extract.rkt ask-cr` asks `QuestionnaireResponse/$extract` of this engine for the
observation- and definition-based cases; what it answers is kept whatever it is, and each way it
departs from the guide ("Form Data Extraction", SDC 4.0.0) is a named class of that module's
comparison (`fact-classes`, `outcome-causes`):

1. It extracts an Observation for EVERY answered item that has a code, whatever
   `observationExtract` says, on the form, an item or a code (the guide: only where the extension
   is true); a form that marks nothing gives as many Observations as one that marks everything.
2. It writes every code of an item; a code-level mark is not read.
3. `observation-extract-category` is not read: every Observation has the category `survey`,
   under a system url FHIR retired (`http://hl7.org/fhir/observation-category`).
4. Each Observation gets the id `<response id>.<linkId>`, an extension of the engine's own
   (`derivedFromLinkId`), and an entry request with a method and no url.
5. A decimal answer under a coded group raises (HAPI-1831); the coded-group relationships
   (component, member) are not done.
6. Definition-based extraction is the guide's earlier form: a form written with
   `definitionExtract` raises ("Unable to retrieve definition for item").

`MapBridge.java` is the third party for StructureMap-based extraction: HL7's validator's own
StructureMap engine with a guide's package loaded (`../forms-extract.rkt ask-maps VALIDATOR_JAR`).
It writes what a map says without holding it to the target's types: WHO's D13 map gives a
Quantity to a Quantity's `value`, and the engine writes `doseQuantity.value.value`.

## For `$apply` (read 2026-12-13)

`../apply.rkt ask` asks `ActivityDefinition/$apply` and `PlanDefinition/$apply` of this engine for
538 cases (a plan twice: FHIR R4's CarePlan and, by the engine's `r5` switch, the Bundle CPG's
operation returns); what it answers is kept whatever it is. It never raises: what it could not do
is an OperationOutcome inside the answer. Read against FHIR R4's "Applying an ActivityDefinition"
and "Applying a PlanDefinition", it departs from them in these ways, each a class of
`../apply.rkt` (`fact-classes`):

| class | what the engine does | what FHIR says |
|---|---|---|
| `status-not-draft` | a request is `active` (a Task `ready`), and so are the CarePlan and RequestGroup | "Set the status of the target resource to draft" (of the plan and group it says nothing) |
| `not-an-option` | a request made for a plan's action keeps the activity's intent | "Set the status of the target resource to option" (R5 and CPG: the intent) |
| `intent-invented` | an activity with no intent gets `order` | nothing: an order is an authorization nobody gave |
| `definition-extensions` | the definition's extensions are copied onto the request (knowledge capability, part-of, enabled, collect-with) | they say things of the definition |
| `software-system` | names itself on the result | — |
| `applicability-carried` | applicability conditions are carried onto the group's actions, with what each evaluated to | "Carry any start and stop conditions" |
| `one-id-there` | a request takes its definition's id, every goal the id `1`: two requests of one definition, or a plan's several goals, are ONE in its CarePlan | — |
| `based-on-group` | a Task made for an action is `basedOn` the group | the action's `resource` is the link |
| `element-not-carried-there` | `priority`, `location` and `timing` of the definition are not on the request | "Apply the structural elements of the ActivityDefinition" |
| `action-elements-not-carried-there` | an action's selection, grouping, required and precheck behaviours are left out | "Apply the elements of the action to the corresponding elements" |
| `not-computed-there` | a dynamic value it could not compute (no Library found) | — |

And one limit that decides what it can be a reference FOR: it does not find CPG's Libraries (the
naming convention of note 2 above), so an applicability condition of a CPG plan is "unknown" to
it — it then lists the action and makes nothing for it. 40 of the 79 CPG plan cases are so, and are
not set beside this toolkit's answers; CPG's own scenarios are the truth there. In its Bundle it
names an entry by a bare id (`weight-chf-bodyweight-ad`), which is no reference.
