# cql against the other open-source CQL engines: results (2026-12-13)

Method: README.md, committed before any scored run (0491744). Every number below is printed by
the scripts in this directory (`results/2026-12-13/`). All runs were on one machine with 4 cores,
one after the other, with nothing else running.

Versions:

- Racket 9.3 CS.
- cqf-fhir-cr 4.17.0 on OpenJDK 21.
- cql-execution 3.3.2 and cql-exec-fhir 2.2.0 on Node 22.
- fhir4ds-v2 0.0.27 with DuckDB 2.0.0 on Python 3.13.

## A: every case of the 71 eCQMs (3,509 MADiE test cases)

| engine | cases right | measures with every case right | warm per case, median | 90th percentile | all 3,509 cases, warm | a measure's first case, median |
|---|---|---|---|---|---|---|
| **cql** | **3,378** | **59** | **0.8 ms** | **1.8 ms** | **3.8 s** | **17 ms** |
| cqf-fhir-cr (Java) | 2,528 | 28 | 8.6 ms | 31 ms | 46.6 s | 2,944 ms |
| cql-execution (JavaScript) | 3,375 | 54 | 70.6 ms | 93.8 ms | 268 s | 130 ms |

On the cases all three answered, the median case takes:

- 12.5 times as long in cqf-fhir-cr as in cql;
- 91 times as long in cql-execution.

What a case's time covers:

- cql: the data given and the populations computed.
- cqf-fhir-cr: the engine's own call, timed inside the JVM. The JSON of the command and of the
  answer is left out of its time.
- cql-execution: a patient source made from the case's Bundle, then the criteria evaluated.

A measure's first case also covers what each engine compiles for that measure:

- cqf-fhir-cr translates the CQL on its first call.
- cql translates it too, but translations of shared includes are kept across measures.
- cql-execution is given the published ELM and translates nothing.

### Why cases are not right

**cql (131):**

- 75 turn on one rule. When a time written to the second is compared with one written to the
  millisecond, the HL7 suite and the reference engine answer null, as cql does by default; MADiE
  decides.
- 43 need two value sets the content does not carry.
- 7 are where the reference engine answers as cql does, not as MADiE.
- 6 are named in `ecosystem/ecqm-cases-test.rkt`.

**cql-execution (134):**

- 82 cases it could not evaluate: "Unable to resolve …" and "Cannot …" errors in a Numerator or
  Denominator Exclusions.
- 52 where it answers other populations.
- It is right on 77 cases cql misses, nearly all of them the seconds-and-milliseconds rule above
  (CMS1028 62, CMS334 12). MADiE's own engine (fqm-execution) is built on cql-execution.

**cqf-fhir-cr (981):**

- 515 reports with status `error`.
- 178 measures refused because "Aggregation method: Sum is not a valid value".
- 60 measures refused because a stratifier "has no criteria.expression" (its stratifiers have
  components).
- 228 where it answers other populations.

## B: at scale (the four measures `../fhir4ds/` compared, each case copied 200 times)

Seconds for the whole population. Every copy answered what its case answered, in every engine.

| measure | patients | cql, one thread | cql, 4 workers | fhir4ds (DuckDB, 4 cores) | cql-execution |
|---|---|---|---|---|---|
| Breast Cancer Screening | 11,600 | 1.96 | 2.01 | 4.50 | 766 |
| Cervical Cancer Screening | 5,800 | 0.64 | 1.37 | 1.91 | 362 |
| Controlling High Blood Pressure | 12,000 | 3.00 | 2.91 | failed | 813 |
| Diabetes Glycemic Status > 9% | 8,600 | 1.78 | 1.94 | 4.83 | 591 |

- cql-execution takes 62 to 70 ms a patient however many there are; cql takes 0.11 to 0.25 ms on
  one thread. That is 270 to 570 times faster.
- fhir4ds cannot compile Controlling High Blood Pressure: `Unknown FHIR resource type
  'observation-bp' in retrieve`.
- On 2026-12-03 the same Breast population took cql 6.63 s and fhir4ds 4.28 s (`../fhir4ds/`).
  cql now takes a third of that on one thread.
- Four workers no longer help at this size: starting them and translating the libraries in each
  is about what the evaluation now costs.
- Correctness of the four measures' 190 cases: cql 188, fhir4ds 128 (unchanged).

## Where cql's speed comes from

The same 3,509 cases, warm, with cql run under each setting (`attribution.rkt`,
`run-attribution.sh`, `results/…/attribution.txt`). Each row is one process:

| cql, run as | right | warm per case, median | all cases, warm |
|---|---|---|---|
| an ELM interpreter: walked node by node, FHIRHelpers interpreted from its CQL, no caches or indexes | 3,378 | 2.87 ms | 20.6 s |
| the walker, with FHIRHelpers native and the indexes | 3,378 | 1.37 ms | 7.5 s |
| compiled to closures, each node once | 3,378 | 0.79 ms | 3.9 s |
| the default with FHIRHelpers interpreted | 3,378 | 0.99 ms | 4.7 s |
| the default: walked first, then compiled through the Core IR | 3,378 | 0.92 ms | 4.3 s |

Read:

- **Compiling** a library into closures, once, takes the warm case from 1.37 ms (walked) to
  0.79 ms: 1.7 times. A closure is code compiled to machine code by Racket's Chez Scheme back end,
  so a compiled node runs with no dispatch on the ELM.
- **With everything else** — FHIRHelpers native, a patient's records grouped by code, a value
  set's members as one table, names and readers resolved once a library — it is 3.6 times the
  ELM interpreter, and 5.2 times over all the cases.
- **Most of the lead over the other engines is there before any of that.** Run as a plain ELM
  interpreter, cql is still 3 times faster than cqf-fhir-cr and 25 times faster than
  cql-execution on the median case. The engine itself is compiled ahead of time to machine code,
  its values are plain structures, and nothing that depends on the measure is redone for a
  patient.
- **On these small patients, the default (walk, then compile through the Core IR) is level with
  the closure compiler**: the two rows differ by the run-to-run variation of this machine, about
  15%. The main run measured the default at 0.8 ms. The Core IR's passes pay on large records:
  a patient of 54,427 records takes 1,007 ms with the closure compiler and 289 ms through the Core
  IR with its passes (cql's EXPERIMENTS.md).
- **Not built:** machine code generated per library (a code generator from the Core IR, as
  FHIRPath's `ir-chez` is). Measured on FHIRPath, it gained 1.1 to 1.4 times on loops over a
  920-entry Bundle and nothing elsewhere, at 3.5 to 6.6 ms of compiling a program.

## What this does and does not say

- One corpus of 71 measures, small test patients (a few records each), one machine, one run each.
  A whole patient record is another workload (cql's EXPERIMENTS.md, "CQL through the Core IR":
  54,427 records: 1,007 ms by the closure compiler, 289 ms through the Core IR with its passes).
- cqf-fhir-cr is timed inside the JVM after warm-up, which favours it.
- cql-execution is spared translating.
- Firely's .NET engine and Google's Go engine are not here (README.md says why).
- Found on the way, in cql, and fixed before these numbers (cql a8e41d3): asked one patient at a
  time, `$evaluate-measure` rebuilt the member table of every value set in the content and
  re-prepared the Library at every call. That cost 55 ms a case; it is 0.5 ms now.
