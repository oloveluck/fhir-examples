# FHIR from Python, second pass: results (2026-12-06)

Method: PASS2.md, committed before any scored run (and once more, to change QI-Core 7.0.2 to
6.0.0, before any verdict existed). What the runs printed is under `results/2026-12-06-pass2/`.
One machine, four cores, Python 3.13, Racket 9.3 CS. agentfhir at fhir `dc02178`; fhirpathpy
3.0.2, fhir.resources 8.4.0, fhircraft 0.10.0, fhir4ds-v2 0.0.27, pyfhircheck 0.2.0; HL7's
validator_cli 7.0.9.

## 1. The newest versions

| FHIRPath, HL7's suite for R4 (934) | first pass | now |
|---|---|---|
| agentfhir | 933 | 933 |
| fhir4ds-v2 0.0.27 | 927 | 927 |
| fhirpathpy | 788 (2.2.4) | 796 (3.0.2) |
| fhircraft 0.10.0 | 617 | 624 |

- fhirpathpy 3.0.2: 101 tests raise (functions it does not have), 21 give other values, 16 answer
  where the suite expects an error.
- fhir4ds's own README says "935/935 FHIRPath R4 (100%)". Asked here, its seven misses are all
  tests the suite marks as an error (`name.given1`: an element that does not exist) and it
  answers nothing. Both statements can be true of different readings of those tests; a typo in a
  path is silent there and an error here.
- fhircraft moved by seven at the same version. Its dependencies were installed anew (the first
  pass's environment is gone); which one moved it was not looked for.

Speed (`speed.py`, best of five, the machine otherwise idle): as the first pass's table, within a
tenth. One FHIRPath expression 0.11 ms (fhirpathpy 0.015, fhir4ds 0.015, fhircraft 0.026); over
5,000 Patients in one call 51 ms (66, 77, 8,236); a US Core blood pressure against its profile
2.43 ms (pyfhircheck 6.30, fhircraft 14.06 after 199 s building the class, fhir.resources 0.19
for the base type); a view over 5,000 Observations 120 ms from nothing and 7 ms asked again of
loaded data (fhir4ds 2,908 and 141); a new process to its first answer 0.78 s (fhirpathpy 0.08,
fhir4ds 0.46, fhircraft 20.4).

## 2. Validation on two guides this toolkit had never read

HL7's Java validator judged every case first; its verdicts were committed; then each library was
asked once. agentfhir's numbers are that first run's: no disagreement had been read.

| guide (cases, valid by HL7's) | agentfhir | fhir.resources | fhircraft | pyfhircheck |
|---|---|---|---|---|
| QI-Core 6.0.0, 11 profiles (953, 463) | **952** (99.9%) | 817 (85.7%) | 661 (69.4%) | 606 (63.6%) |
| CH Core 6.0.0, 10 profiles (862, 374) | **828** (96.1%) | 632 (73.3%) | 127 (14.7%) | 566 (65.7%) |
| both (1,815, 837) | **1,780** (98.1%) | 1,449 (79.8%) | 788 (43.4%) | 1,172 (64.6%) |
| invalid resources passed (of 978) | 35 | 366 | 79 | 276 |
| valid resources refused (of 837) | **0** | 0 | 19 | 367 |
| no verdict | 0 | 0 | 929 | 0 |

- **agentfhir**: 98.1% on guides it was never held to, refusing nothing HL7's validator passes.
  This is the number the first pass could not give (its 99.5% and 99.9% were on cases the
  validator had been fixed against; unread, those sets were 97.9% and 88.9%).
- **fhir.resources** refuses nothing valid and passes 366 invalid resources: it holds the base
  type, and what a profile adds is what these cases break.
- **fhircraft** gives no verdict on 929 cases because the class of the profile does not build:
  QI-Core's MedicationRequest and MedicationDispense ("Type expansion failed for …
  doseAndRate.dose[x]"), and six of CH Core's ten profiles, which name an extension by a
  versioned canonical (`…/patient-birthPlace|5.3.0-ballot-tc1`) that it does not find although
  that very package is registered (tried again with each definition registered once, by package
  precedence: the same). Of the 886 cases it decided it is right on 788 (88.9%).
- **pyfhircheck** refuses 367 of 837 valid resources, 31 of the 73 published examples among them.

After the numbers were recorded, agentfhir's 35 misses were grouped by HL7's message (reading,
not fixing): 33 of CH Core's 34 are in its document profiles — a resource INSIDE a Bundle held
to the profile the Bundle's slice or a reference names ("a matching slice is required", "Unable
to find a profile match for Practitioner/…", a datatype profile inside an entry) — which this
validator's notes already name as not done. The other two: an extension slice's maximum on a
Patient, and QI-Core's one, an Organization identifier with no value (us-core-16/17, the
empty-invariant difference its notes name).

## 3. Where the error is

Over the 978 changed cases HL7's validator refuses. "Points" is a location that agrees with the
place of the change; "names" is the changed element's name in the words and no such location
(PASS2.md, 3).

| | refuses | points at the change | only names the element | neither |
|---|---|---|---|---|
| HL7's validator (the bar) | 978 (100%) | 814 (83.2%) | 137 (14.0%) | 27 |
| agentfhir | 943 (96.4%) | **905 (92.5%)** | 29 (3.0%) | 9 |
| pyfhircheck | 702 (71.8%) | 421 (43.0%) | 88 (9.0%) | 193 |
| fhir.resources | 612 (62.6%) | 609 (62.3%) | 1 | 2 |
| fhircraft | 402 (41.1%) | 393 (40.2%) | 2 | 7 |

- Counting either way of saying where, HL7's validator does on 97.2% of the cases and agentfhir
  on 95.5%; the rule counts a removed element reported at the resource as "names", which is how
  HL7's validator reports most removals and agentfhir fewer. So: as often as the reference, and
  more often with a location a program can use.
- The pydantic libraries point well at what they catch (a pydantic error carries its `loc`);
  what they miss they say nothing about.
- pyfhircheck's refusals are often not about the change: 193 of 702 neither point at nor name it.
- Seen on the way (the bridge's smoke test): agentfhir reports an element the type lacks twice,
  once for the datatype and once for the element's path. One line would do.

## 4. Installed like any Python package

The wheel as built here: `agentfhir-0.1.0-py3-none-manylinux_2_39_x86_64.whl`, 81 MB (the R4, R5
and R6 core packages inside), 143 MB installed, no dependency. `pip install` of the file into a
new environment: 1.2 s. With a PATH of `/usr/bin:/bin` and no Racket: HL7's FHIRPath suite
through the installed package, 933 of 934, the count from source.

A new process to its first answer, from the installed wheel: 1.3 to 1.4 s (three runs), against
0.78 s from a source install with Racket; the executable alone answers `version` in 1.0 s. A
first validation after it: 0.1 s once the machine's package cache is filled (1.1 s the first
time ever). `FhirContext()` returns at once and starts the process behind it, so a program that
does anything else first does not see the wait.

A first build of the wheel here answered in 3.3 s, and that was this machine's setup, not the
package: two libraries the executable embeds (the database and socket libraries, installed
without compiling them) were compiled at every start (`PLT_LINKLET_TIMES`: 242 linklets,
1.5 s). Compiled first, as the wheels workflow's install does, it is the 1.3 s above. Worth a
check in `build-tools.sh`: a build that embeds an uncompiled module is three times slower to
start and nothing says so.

For scale, on disk after `pip install`: fhir4ds 113 MB with pyarrow 165 MB beside it; fhircraft
131 MB; fhir.resources 19 MB; fhirpathpy 3 MB; pyfhircheck 1 MB (it needs the last two).

The package is not on PyPI. Everything above is of a wheel built on this machine.

## 5. Who else there is

Surveyed today from PyPI, GitHub and each project's own pages (30-day downloads from
hugovk/top-pypi-packages, which lists the top 15,000: "under 67k" is not listed).

| project | 30-day downloads | GitHub stars | licence | last release | what it says it is |
|---|---|---|---|---|---|
| fhir.resources | 2.6 million | 545 | BSD | 8.4.0, 2026-11-30 | "Pydantic-powered Python models for every HL7 FHIR resource and data type" |
| fhirclient (SMART) | 377k | 699 | Apache-2.0 | 4.4.0, 2026-02-10 | "a flexible Python client for FHIR servers" |
| fhirpy | 235k | 216 | MIT | 2.3.3, 2026-11-21 | "async/sync FHIR client for python3" |
| fhirpathpy | 149k | 76 | MIT | 3.0.2, 2026-12-04 | "FHIRPath implementation in Python" |
| HealthChain | under 67k | 232 | Apache-2.0 | 0.18.0, 2026-11-27 | "Python SDK for healthcare AI — typed, validated FHIR tools for agents, real-time EHR connectivity, production deployment" |
| Pathling | under 67k | 143 | Apache-2.0 | 10.0.0, 2026-10-21 | "Tools that make it easier to use FHIR and clinical terminology within data analytics, built on Apache Spark" (needs Java) |
| google/fhir-py | under 67k | 107 | Apache-2.0 | 0.11.0, 2024-07-15 | "libraries to build simple, flat FHIR views in BigQuery" |
| fhir4ds | under 67k | 12 | AGPL-3.0 or commercial | 0.0.27, 2026-12-01 | "FHIR for Data Science — unified package for FHIRPath, CQL, and SQL-on-FHIR analytics" |
| fhircraft | under 67k | 11 | MIT | 0.10.0, 2026-12-02 | "A comprehensive Python toolkit … using Pydantic models from core and profiled FHIR specifications" |
| pyfhircheck | under 67k | 1 | MIT | 0.2.0, 2026-08-04 | "Fast FHIR R4 validator for Python with evidence output, profile enforcement, and CI integration" |
| agentfhir | not published | — | MIT | — | "A FHIR implementation for agents" |

What they say of themselves, beside what was measured here:

- **fhir.resources**, on profiles (its maintainer, issue #107): "unfortunately there is no support
  for profile validation built-in". Measured: 79.8% of profile cases, by passing what breaks a
  profile.
- **fhir4ds**: "935/935 FHIRPath R4", "144/144 ViewDefinition v2", "1706/1706 CQL", "47/47 DQM
  QI-Core 2025". Measured here: 927 of 934 (above), 144 of 144, and on 190 QI-Core 2024 cases 128
  (`../fhir4ds`, a different set from its 47).
- **pyfhircheck**: 75% agreement with HL7's validator on 156 cases it selected; "not a claim of
  complete validator parity". Measured: 64.6%.
- **fhircraft**: no numbers; "breaking changes are to be expected".
- **HealthChain**: profile validation is on its roadmap ("optional server-backed profile
  validation"); it builds on fhir.resources.
- **Compiling FSH from Python**: no package found. The one compiler that is not SUSHI is Rust
  (octofhir/maki, "Production use is not yet recommended"), with no Python binding.
- **How Python code validates against a guide today**: `validator_cli.jar` behind a wrapper or a
  sidecar (pyfhircheck's `--backend hl7`, the mcp-fhir server's "HAPI validator sidecar"), or a
  server's `$validate`. HL7's validator here took about 20 s to load a guide before its first
  verdict (1 min 46 s the first time, filling its package cache), then 25 to 200 ms a resource.
- **FHIR MCP servers** (wso2/fhir-mcp-server 139 stars, AWS HealthLake's, Medplum's,
  the-momentum's 102): tools are REST pass-through — search, read, create, update — over a
  server you already run. None publishes a result on MedAgentBench or FHIR-AgentBench.
- **SQL on FHIR's implementation registry** lists 14 implementations; at 144 of 144: Aidbox,
  fhir4ds. This toolkit is not listed there.

## What this adds to the first pass

- The validation claim now rests on unread guides: 98.1% against the next library's 79.8%, and
  nothing valid refused.
- A refusal says where: 92.5% with a location at the change, ahead of every other Python
  library and level with HL7's validator.
- It installs and runs as a wheel with no Racket, with the same answers.
- The newest fhirpathpy does not change the FHIRPath picture; fhir4ds stays the engine that is
  as right on views and nearly so on FHIRPath.
- Still true: slower for one small question (0.11 ms against 0.015), and a first answer that
  waits for a process.
- One machine, one run, two guides, HL7's validator offline.

## After the fact: CH Core, read (2026-12-07)

The numbers above stand as measured. Since then the 34 CH Core misses were run, case by case,
through this validator and through HL7's again (its message beside each), and the grouping
written above from HL7's messages alone was wrong: not "33 of 34 one gap".

- **5 were the harness.** `toolkit-valid?` replaced a case's own `meta.profile` with the one
  profile; HL7's validator was given the file as written, its own claims in it (CH Core's
  examples claim two: `ch-core-organization` and `ch-core-organization-epr`). Asked the same
  question, this validator already agreed on 833.
- **20 were a resource inside another**: an entry's own claimed profiles, the profile a
  reference resolved inside the Bundle (or to a contained resource) may point at, and the entry
  slice told by profile.
- **7** a datatype profile named inside a slice or a typed choice, and an extension slice typed
  with a profile of another extension; **1** a `_prefix` entry with neither value nor
  extension; **1** a RESTful fullUrl on a resource with no id.

All are the validator's now (the fhir repository's CLAUDE.md, "A resource inside a resource"):
**862 of 862**, none refused that HL7's passes — a number about cases that were read, held as
a floor by `chcore-cases-test.rkt`. The unread number for the same rules is IPS 2.0.1's, in
`value-experiment/RESULTS.md` ("V-profile: a resource inside a resource"): 554 of 599 as first
measured, 565 after its second pass, 32 of the 34 left being HL7's validator run offline.
agentfhir's row of the table above was made through the Python client, which holds a resource
to the profile given AND its own claims; it is not re-run here.

## Commands, as run

```sh
raco fhir fetch hl7.fhir.us.qicore 6.0.0 --into ig-servers/packages      # and ch.fhir.ig.ch-core 6.0.0
export FHIR_PACKAGE_PATH=$PWD/ig-servers/packages PROFILE_GUIDE=$FHIR_PACKAGE_PATH/hl7.fhir.us.qicore-6.0.0.tgz
export PROFILE_TRUTH=$PWD/compare/python/truth/qicore
racket value-experiment/verify/profile-cases.rkt --all write CASES
racket value-experiment/verify/profile-cases.rkt --all label CASES validator_cli.jar
COMPARE_HL7=CASES racket compare/python/compare.rkt validation env/bin/python all \
    agentfhir fhir.resources pyfhircheck fhircraft
./build-tools.sh dist fhir-api && python clients/python/build_wheel.py dist --out wheels   # in fhir
```
