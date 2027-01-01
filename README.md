# fhir-examples

[![CI](https://img.shields.io/github/actions/workflow/status/oloveluck/fhir-examples/docs.yml?branch=main&label=CI)](https://github.com/oloveluck/fhir-examples/actions/workflows/docs.yml)
[![raco pkg install fhir-examples](https://img.shields.io/badge/raco_pkg_install-fhir--examples-aa00ff)](https://pkgs.racket-lang.org/package/fhir-examples)
[![Documentation](https://img.shields.io/badge/read-documentation-blue)](https://oloveluck.github.io/fhir-examples/)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](https://github.com/oloveluck/fhir-examples/blob/main/LICENSE)

Worked examples for [fhir](https://github.com/oloveluck/fhir), a toolkit of FHIR's languages for
people and AI agents, and the measurements that hold the toolkit to the rest of the FHIR world.

## Principles

- **The specification is the source of truth.** The toolkit's behaviour is generated from
  published packages and specifications; what this repository adds is the measurement, never
  expectations typed by hand where a package or a reference already states them.
- **Truth comes from someone else.** Published benchmarks, the reference implementations (HL7's
  validator and FHIRPath engine, SUSHI, the CQL reference engine) and the content other people
  published (guides, quality measures and their test cases). A third party's answers are
  committed before the toolkit is asked.
- **Every difference is read and named.** A first measurement is recorded unread; then each
  difference is put under a cause — the toolkit's (fixed), the reference's, or the content's own.
  Part of a set is held out and only counted, and recorded numbers are floors that only rise.
- **Experiments are stated before they run.** A protocol says what would count as a result, and
  results that show no difference are reported as plainly as those that do.

## What is here

| Directory | What it is |
|---|---|
| [`examples/`](examples/) | small programs: FHIR operations applied like functions, a form through a map, a profile and a rule, [a language derived from a guide](examples/guide-language/README.md) |
| [`screening/`](screening/README.md) | one program written in seven of FHIR's languages |
| [`notes-to-fhir/`](notes-to-fhir/README.md) | clinic notes turned into FHIR by a model and held to a specification |
| [`ig-servers/`](ig-servers/README.md) | FHIR servers generated from published implementation guides, checked against them |
| [`ecosystem/`](ecosystem/README.md) | Libraries, measures, forms, plans, decision support and subscriptions held to published guides and reference engines |
| [`value-experiment/`](value-experiment/RESULTS.md) | controlled experiments: does the toolkit's route help an agent, and each engine against its reference implementation |
| [`agent-bench/`](agent-bench/README.md) | agents on two published benchmarks, MedAgentBench and FHIR-AgentBench |
| [`compare/`](compare/python/README.md) | the toolkit from Python, beside the other Python FHIR libraries; the CQL engine beside the other open-source CQL engines ([`compare/cql-engines/`](compare/cql-engines/RESULTS.md)) |
| `bench.rkt` | a benchmark: a published profile written again from its description, scored |

## Results, briefly

- **Against the references:** HL7's validator and this one give the same verdict on 740 of 741
  US Core cases; FHIRPath answers as HL7's engine does on 99.1% of held-out pairs, apart from
  that engine's own departures from the specification; the FSH compiler and SUSHI agree on 2,799
  of 2,802 texts.
- **Agents:** MedAgentBench 300 of 300; FHIR-AgentBench 402 of 409 on the whole test split, three
  times, in SQL over tables an agent defined on the FHIR store.
- **The route as a whole:** under one harness, the toolkit's tools and plain REST with Python
  were level, and most comparisons of the whole route showed no difference large enough to pass
  the protocol's bar. The clearest result is about specifications: a system built from its
  formal specification was right more often than one built from its English narrative (98.4%
  against 93.0%).

Every number, with its harness and write-up: **[MEASUREMENTS.md](MEASUREMENTS.md)**.

## Try it

Install the [fhir family](https://github.com/oloveluck/fhir#install), clone this repository beside
it, add it with `raco pkg install --link --auto fhir-examples`, then:

```
$ racket screening/main.rkt
intake: 2 forms mapped and valid against http://example.org/StructureDefinition/screening-blood-pressure
panel codes (from bp-panels.vcl): 85354-9, 55284-4

patient  date        systolic  diastolic  hypertensive
ann      2026-09-14  152       96        yes
ann      2026-10-02  148       92        yes
bo       2026-10-03  124       79        no
```

## Documentation

- [oloveluck.github.io/fhir-examples](https://oloveluck.github.io/fhir-examples/): the examples
  walked through, smallest first.
- [MEASUREMENTS.md](MEASUREMENTS.md): every measurement and where it lives.
- [TESTING.md](TESTING.md): the tests and the benchmark's recorded results.
- [CLAUDE.md](CLAUDE.md): how each part is built, in detail.

Part of the [fhir](https://github.com/oloveluck/fhir) family. License: MIT. The guides used as
benchmark tasks keep their own licenses (mCODE: CC0-1.0).
