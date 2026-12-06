# FHIR from Python: results (2026-12-06)

Method: README.md, committed before any scored run. Every count below is printed by `compare.rkt`
(or, for FHIRPath, by the fhir repository's `clients/python/bench/fhirpath-suite.rkt`) and kept
under `results/2026-12-06/`; the timings are `speed.py`'s. One machine, four cores, Python 3.13,
Racket 9.3 CS. Libraries: agentfhir at fhir `bed21ff` plus the two fixes this run led to (below),
fhirpathpy 2.2.4, fhircraft 0.10.0, fhir4ds-v2 0.0.27 (DuckDB 2.0.0), pyfhircheck 0.2.0,
fhir.resources 8.3.0 (pydantic 2.13.5).

## What is right

| measure (whose truth) | cases | agentfhir | best alternative | the others |
|---|---|---|---|---|
| FHIRPath (HL7's suite for R4) | 934 | **933** | fhir4ds 927 | fhirpathpy 788, fhircraft 617 |
| SQL on FHIR views (the specification's shared suite) | 144 | **144** | fhir4ds **144** | — |
| Validation against a profile, third set (HL7's Java validator) | 1,118 | **1,112** (99.5%) | fhircraft 932 (83.4%) | fhir.resources 912 (81.6%), pyfhircheck 742 (66.4%) |
| Validation against a profile, first set (HL7's Java validator) | 741 | **740** (99.9%) | fhir.resources 632 (85.3%) | fhircraft 548 (74.0%), pyfhircheck 499 (67.3%) |
| Typed classes: an example read and written back (US Core's examples) | 216 | **216** | fhircraft 197 | fhir.resources 144 |
| The mapping language (the FHIR mapping tutorial) | 37 | 5 as found, **37** after a fix | fhircraft 11 | — |
| CQL (190 MADiE cases; `../fhir4ds`, 2026-12-03, not run again) | 190 | 188 | fhir4ds 128 | — |

Read with these, each of which changes what a row means:

- **Validation: this toolkit has seen those cases.** Its disagreements with HL7's verdicts on both
  sets were read and fixed over the last two weeks. Before any case of a set was read it agreed on
  1,095 of the third set's 1,118 (97.9%) and on 659 of the first set's 741 (88.9%). So the honest
  comparison with libraries that were never tuned on them is 97.9% and 88.9%, not 99.5% and 99.9%:
  ahead on the third set, about level with fhir.resources' 85.3% on the first as it then was.
- **Views: a tie.** fhir4ds passes all 144 both through its Python FHIRPath functions (how its own
  test runs the suite) and through its native DuckDB extension. As first scored it had 143: the
  scorer told `5.0` from `5`, which JSON does not; the suite's harness in sql-on-fhir now compares
  a number by its value (this toolkit's own 144 did not move).
- **FHIRPath: fhir4ds is six tests behind**, all seven of its misses being answers where the suite
  expects an error (`name.given1`, an element that does not exist, gives nothing). This toolkit's
  one miss is the R4/R5 difference its notes name (`+ 0.1 's'` on a dateTime).
- **The mapping language was broken from Python**, and that is this run's finding about this
  toolkit (next section). fhircraft's 11: in fifteen cases the tutorial's map does not parse
  there, two fail when run, seven give another result, two give a result where the tutorial
  expects an error.
- **fhircraft's validation and classes** are scored with what it could build. It has no verdict
  for 86 cases of the third set (a US Core profile that uses a cross-version R5 extension, which
  no package here holds and it does not know by itself) and for 119 of the first (US Core's
  MedicationRequest profile, whose class it fails to build: "Type expansion failed for …
  doseAndRate.dose[x]"), and builds no class for 4 of the 51 profiles the examples claim (those
  two among them, and SDC's QuestionnaireResponse, a dependency not installed here; this toolkit
  builds a class for each). Of the cases it did decide: 932 of 1,032 (90.3%) and 548 of 622
  (88.1%). It passes 94 and 74 resources HL7's validator refuses.
- **fhir.resources** knows the base specification and no profile, so 206 and 109 resources that
  break their profile pass it. It refuses nothing HL7's validator passes. Its classes write an
  example back differently in 72 of 216 (a dateTime's `.000` fraction is dropped).
- **pyfhircheck** refuses 21 of the third set's 47 PUBLISHED examples and 8 of the first's 28
  (pattern and slice checks that the examples in fact meet), and passes 141 and 135 that HL7's
  refuses. The same configuration as experiment J's (its native backend, local terminology).

## What the run found in this toolkit

1. **A logical model defined twice in one process kept its first definition** (fixed: fhir,
   `fhir/model/registry.rkt`). The workspace hub pins the FHIR version's types each time it opens a
   project, so that a second version's types loaded later replace none of them; the pin also took
   every logical model registered so far. The tutorial's steps each define `TLeft` and `TRight`
   anew, so from one Python process every step after the first was checked against step 1's
   models: `a2 is not an element of TLeft`, 32 of 37 wrong. The same would meet anyone who edits a
   logical model in a notebook or an MCP session and runs a map again. A logical model's type is
   never pinned now; the registry's test defines one twice under a pin. Natively the tutorial was
   and is 37 of 37: fml's own harness never goes through the hub, which is why no gate saw it.
2. **An expression that reads no resource could not be asked from Python** (fixed: fhir-api,
   `run-fhirpath`; `FhirContext.fhirpath(expression)`): `fhir.fhirpath("1 + 2.5")` was refused
   for want of a resource. The suite's 82 tests without an input were asked over an empty
   `Parameters` resource to get the count above.
3. Not fixed, named: one small FHIRPath question of one small resource costs a call to another
   process (0.09 ms against 0.014 to 0.03 ms in process, below); validating a resource against a
   heavy profile is 2.4 ms and is no cheaper a thousand at a time; a first answer takes 0.8 s.

## How long it takes

Wall time from Python, the best of five (`results/2026-12-06/speed.txt`):

| job | agentfhir | fhirpathpy | fhir4ds | fhircraft | pyfhircheck | fhir.resources |
|---|---|---|---|---|---|---|
| one FHIRPath expression of one Patient | 0.092 ms | **0.014 ms** | 0.017 ms | 0.031 ms (over its class) | — | — |
| the expression over 5,000 Patients | **44 ms** (one call) | 68 ms | 85 ms | 9,843 ms (each read into its class) | — | — |
| one US Core example (a blood pressure) against its profile | **2.43 ms** | — | — | 13.63 ms (its class built in 213 s) | 6.40 ms | 0.18 ms (the base type only) |
| a view of two columns over 5,000 Observations, from nothing | **115 ms** (resources sent in the call) | — | 2,577 ms (a connection, the load, the query) | — | — | — |
| the same view, the data loaded once | **59 ms** (7 ms asked again) | — | 137 ms | — | — | — |
| a new process to its first FHIRPath answer | 0.80 s | **0.07 s** | 0.45 s | 22.6 s | — | — |

- For one small question the in-process libraries are five to six times quicker: the answer here
  crosses a pipe. Over many resources in one call this toolkit is the quickest, by a third.
- fhir4ds's 2.6 s is mostly its connection (2.9 s the first time, to load its extensions); once
  loaded its view takes 137 ms against 59. On CQL at ten thousand patients it was ahead until
  cql's population work (`../fhir4ds/RESULTS.md`).
- fhircraft takes 20 s to import and 213 s to register US Core with the base specification and
  build one profile's class; after that a validation is 13.6 ms.
- fhir.resources' 0.18 ms checks the shape of the base type and no profile.
- A first run timed fhir4ds's view at 21 s: my connection had not loaded its native extension.
  It is timed through `fhir4ds.create_connection()`, the way its documentation gives.

On disk after `pip install`: fhir4ds 128 MB with pyarrow (169 MB) and DuckDB beside it; fhircraft
131 MB; fhir.resources 26 MB; fhirpathpy 2.3 MB; pyfhircheck 1.1 MB (it needs the last two). The
agentfhir wheel was 63 MB when last built (the fhir repository's notes); it was not built today.

## What each covers

Filled from what was run here; "documented" is a job the library's own description names that was
not run.

| job | agentfhir | fhirpathpy | fhir4ds | fhircraft | pyfhircheck | fhir.resources |
|---|---|---|---|---|---|---|
| FHIRPath | yes | yes | yes | yes | (uses fhirpathpy) | — |
| validation against a guide's profiles | yes | — | — | yes, by a class | yes | base types only |
| terminology (expand, validate a code, look up, translate) | yes (not run here: 601 of HL7's 601 tests, natively) | — | value sets for CQL (documented) | documented | inside validation | — |
| typed classes | from a type or a profile | — | — | from a type or a profile | — | base types |
| FHIR Shorthand (compile, check, decompile) | yes (not run here) | — | — | — | — | — |
| the mapping language | yes | — | — | yes | — | — |
| CQL | yes | — | yes | — | — | — |
| SQL on FHIR views | yes | — | yes | — | — | — |
| a store with FHIR search, history and a trail | yes (not run here) | — | DuckDB tables, SQL | — | — | — |
| tools for an agent (MCP) | yes (not run here) | — | documented | — | — | — |
| FHIR versions | R4, R5, R6 | DSTU2 to R5 | R4 (models for DSTU2 to R5) | R4, R4B, R5 | R4 | STU3, R4B, R5 |

## What this says

- No other Python package does all of these jobs; on each job it does, one of them is the
  comparison, and on views fhir4ds is as right as this toolkit and on FHIRPath nearly so. fhir4ds
  is the serious alternative for analytics (FHIRPath, views, CQL as SQL in DuckDB); it does not
  validate, write FSH or map.
- Where this toolkit is clearly ahead is validation against a guide's profiles and what rests on
  it (classes from profiles, the mapping language): the nearest Python validator agrees with
  HL7's on 83% of changed examples, against 98% for this one before it had seen them.
- Where it is behind: one small question at a time (the process boundary), start-up against the
  pure-Python FHIRPath libraries, and it found one real defect of its own on a route no test of
  its own took.
- One machine, one run, these versions. Measures 1, 2 and 5 are suites this toolkit is developed
  against; fhir4ds publishes results on the first two as well.

## Commands, as run

```sh
python3 -m venv --system-site-packages env && . env/bin/activate
pip install fhir4ds-v2 pyfhircheck fhircraft          # fhirpathpy and fhir.resources were installed
export PYTHONPATH=<fhir>/clients/python/src           # agentfhir, over `raco fhir-api`
P=env/bin/python; B=bridges/fhirpath_bridge.py
for e in agentfhir fhirpathpy fhir4ds fhircraft; do
  racket <fhir>/clients/python/bench/fhirpath-suite.rkt --python $P --bridge $B $e --name $e; done
racket compare.rkt views $P agentfhir 4.0.1           # also 5.0.0, 6.0.0-ballot4
racket compare.rkt views $P fhir4ds                   # and: fhir4ds native
racket compare.rkt validation $P third agentfhir fhir.resources pyfhircheck fhircraft
racket compare.rkt validation $P first agentfhir fhir.resources pyfhircheck fhircraft
racket compare.rkt models $P agentfhir fhir.resources fhircraft
racket compare.rkt maps $P agentfhir fhircraft
python speed.py --guide <fhir-spec>/hl7.fhir.us.core.tgz --core <fhir-spec>/hl7.fhir.r4.core.tgz
```

`COMPARE_SHOW=n` prints the first n cases a library did not get right. Three adapters were wrong
at first and were fixed before their numbers were kept, each said in its bridge: fhircraft's
FHIRPath is asked over its typed class (over a plain dict it knows no types: 591, then 617), its
classes need the base specification's definitions registered (without them 299 cases had no
verdict), and fhir4ds's R4 model is read around a loader that fails on a `__pycache__` folder pip
leaves in its package.
