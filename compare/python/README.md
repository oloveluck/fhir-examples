# FHIR from Python: this toolkit beside the alternatives (method)

Written on 2026-12-06, before any scored run. The question: for someone who works with FHIR
from Python, how does this toolkit (its Python package, `agentfhir`, over the Racket engine)
compare with what else can be installed from PyPI? Nothing was run for a verdict before this
file was committed; each library was only asked one small thing to learn how it is called.

## Who is compared

Everything on PyPI that does one of these jobs in process (a REST client does none of them;
Pathling needs Spark and a JVM and is not run):

| library | version | what it is asked |
|---|---|---|
| agentfhir (this toolkit, through its Python client) | this repository's `main` | everything |
| fhirpathpy | 2.2.4 | FHIRPath |
| fhircraft | 0.10.0 | FHIRPath, validation by a class built from a profile, typed classes, the mapping language |
| fhir4ds-v2 | 0.0.27 (DuckDB 2.0.0) | FHIRPath, SQL on FHIR views (CQL: measured on 2026-12-03, `../fhir4ds`) |
| pyfhircheck | 0.2.0 | validation against a profile |
| fhir.resources | 8.3.0 | validation of shape (the base specification's classes: it has no profiles), typed classes |

`cqlpy` 0.3.1 is on PyPI and is not CQL (it runs "CQL-like Python"); it is not run.
HL7's Java validator and SUSHI are not Python and are where the truth of two measures comes from.

## What is measured, and what decides

Every measure's truth is a third party's. A Python bridge per job (`bridges/`) only CALLS a
library and prints what it answered or raised; which answers are right is decided in Racket
(`compare.rkt`, and for FHIRPath the fhir repository's `clients/python/bench/fhirpath-suite.rkt`).
A library that raises where an answer is expected has that case counted as not right, with the
errors tallied by kind. This toolkit is asked through `agentfhir` like any other library, not
through its own test runners.

1. **FHIRPath: HL7's suite for R4** (934 tests with their input resources). The kinder
   comparison the earlier run used: a value is right when it equals the expected one as a
   number, a moment or text, whatever type the engine gave it; any error passes a test marked
   invalid. Engines: agentfhir, fhirpathpy, fhircraft, fhir4ds.
2. **SQL on FHIR views: the specification's shared suite** (FHIR/sql-on-fhir.js, 144 tests in
   this repository's vendored copy). Rows compared as that suite says (a multiset, a missing
   column the same as null, column order where the test states it); a test that expects an
   error is passed by any refusal. Engines: agentfhir, fhir4ds.
3. **Validation against a profile: HL7's Java validator's verdicts** on US Core 9.0.0 examples
   and single changes to them (`../../value-experiment/verify/`): the third set (20 profiles,
   1,118 cases) and the first (6 profiles, 741 cases). A library's verdict is "valid" when it
   reports no error for the resource held to the case's profile. Reported: agreement, cases
   passed that HL7's refuses, cases refused that HL7's passes. Libraries: agentfhir,
   pyfhircheck, fhircraft (the class built from the profile), fhir.resources (the base
   resource's class: it cannot know the profile, and is here because it is what most Python
   code validates with).
   **This toolkit has seen these cases**: its disagreements with HL7's verdicts on both sets
   were read and fixed (the fhir repository's notes). So its number is not a held-out one. Its
   agreement AS FIRST MEASURED, before any case of a set was read, is reported beside it: 659
   of 741 for the first set, 1,095 of 1,118 for the third. No other library was tuned on them.
4. **Typed classes from a profile: US Core 9.0.0's published examples.** The class made from
   the profile an example claims reads the example and writes it back; right when what is
   written is the example's JSON (numbers compared as numbers, key order aside). Libraries:
   agentfhir (`FhirContext.model`), fhircraft (`FHIRModelFactory.build`), and fhir.resources
   (the base class, for scale).
5. **The mapping language: the FHIR mapping tutorial** as matchbox ships it (fml's vendored
   copy: 13 steps over logical models, each with expected results). Right when the result is
   the expected JSON, or an error where one is expected. Libraries: agentfhir, fhircraft. If
   one cannot be given the tutorial's logical models from Python at all, that is reported as
   such and the measure says nothing of it.
6. **Speed, from Python** (wall time as a caller sees it, the best of five, one machine, four
   cores; timed in Python because the call is what is timed): one FHIRPath expression of one
   Patient; the expression over 5,000 Patients; one US Core example validated against its
   profile; a view of two columns over 5,000 Observations; a new process to its first answer;
   what `pip install` puts on disk. Each library does the job its own recommended way (a
   compiled expression where it has one, one call for many resources where it has one).
7. **What each covers**: a table of jobs (FHIRPath, validation against profiles, terminology,
   typed classes, FSH, the mapping language, CQL, views, a store and search, FHIR versions),
   filled from what was RUN here; a job a library documents and that was not run is marked so.

CQL is not run again: `../fhir4ds/RESULTS.md` (190 MADiE cases of four QI-Core measures, cql
188, fhir4ds 128; speed at 1 to 12,000 patients) stands, and its engine side was measured in
Racket, not through Python. FSH has no Python implementation to set beside.

## What this can and cannot say

- One machine, one run each, the versions above. A library's newer release may differ.
- Measures 1, 2 and 5 are suites this toolkit's own tests hold it to; it has been developed
  against them. Whether the other libraries were developed against the same suites is theirs to
  say (fhirpathpy and fhir4ds publish results on HL7's FHIRPath suite; fhir4ds on the views
  suite). Measure 3 says which numbers of this toolkit's are not held out.
- An adapter can be wrong. Each bridge is short, and where a library scores low the first
  failures are read before the number is believed: a mistake of the bridge is fixed and said.

## Running it

`RESULTS.md` has the commands as run and what they printed.
