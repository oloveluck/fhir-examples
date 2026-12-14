# Held to the FHIR ecosystem

The toolkit's clinical-reasoning features — Libraries, measures, forms, plans, decision support,
subscriptions, served guides — each held to content other people published, and where one exists
to another implementation's answers. The plan these follow is the fhir repository's
[`docs/ecosystem-alignment-plan.md`](https://github.com/oloveluck/fhir/blob/main/docs/ecosystem-alignment-plan.md).

How it is done, every time:

- **Published content is the material.** Seven guides other people wrote (CQL IG, CPG, SDC, CDC's
  opioid rules, WHO's immunization guide, CQF Measures, the Subscriptions backport), fetched and
  pinned (`guides.rkt`), and 71 quality measures with the 3,509 test cases published with them
  (`ecqm.rkt`).
- **The truth is committed before the toolkit is asked.** A reference engine's answers
  (`cqf-fhir-cr`, HL7's validator and its mapping engine, CSIRO's SDC libraries) are kept under `truth/` first.
- **Every difference is read and classed.** The first measurement is recorded unread; then each
  difference is put under a named cause — this toolkit's (fixed), the reference's, or the
  content's own — and the test fails on a difference under no class.

| Area | Files | Held to | Result |
|---|---|---|---|
| Expressions in published content | `census.rkt`, `expressions.rkt` | the guides' 2,393 Expressions | 2,249 prepared, the rest classed |
| A Library as a module | `libraries.rkt`, `library-evaluate.rkt`, `library-elm-test.rkt`, `library-profiles-test.rkt` | 363 published Libraries; `cqf-fhir-cr` on 594 cases | every Library translates; 8,557 of 9,051 values the same, the rest named differences of encoding |
| Measures | `ecqm-cases.rkt`, `measure-requirements.rkt`, `measure-reports.rkt` | MADiE's expected results for 3,509 cases; published data requirements; WHO's and CPG's reports | 3,452 of 3,509 cases (2,906 as first measured; 3,378 by HL7's suite's seconds rule), every other one classed |
| Forms | `forms-validation.rkt`, `forms-populate.rkt`, `forms-assemble.rkt`, `forms-extract.rkt` | HL7's validator; `cqf-fhir-cr`; CSIRO's assemble and template extraction; HL7's map engine | responses: the same kinds of error as HL7's validator on 790 of 794 cases (4 it cannot decide offline); extraction by map: 34 of 36 cases the same |
| Plans (`$apply`) | `apply.rkt` | `cqf-fhir-cr` on 538 cases; CPG's worked examples | every difference under one of the named classes |
| Decision support (CDS Hooks) | `hooks.rkt` | CDC's 38 published hook requests and their expected cards | 24 of 36 decisions the same, the 12 others each with a cause |
| Subscriptions and triggers | `subscriptions.rkt`, `triggers-test.rkt` | the backport's seven published notifications | all seven reproduced fact for fact |
| Guides served whole | `served.rkt` | WHO, CDC, CPG and SDC served over HTTP, set beside the same operations in process | 953 answers the same, 7 refused both ways, 1 named difference |

Each `*-test.rkt` holds its numbers as floors. Some need content that is not committed (the guide
packages, the measure content, the reference engine's jars): those tests skip themselves with a
note, and `racket ecosystem/guides.rkt`, `racket ecosystem/ecqm.rkt` and
`reference/build.sh fetch` fetch them. [CLAUDE.md](../CLAUDE.md) has the detail of each area.
