# fhir-examples

> Part of [fhir](https://github.com/oloveluck/fhir), health data interoperability as a set of small
> languages, for people and AI agents: see the languages work together, and how well they work.

Each FHIR language does one job: one says what valid data looks like, one converts records, one
holds clinical rules. A real task needs several. Here are small programs that combine them, each
run with one command, and the measurements behind what the toolkit claims.

This one finds patients with high blood pressure. It is written in seven languages:

```
$ racket screening/main.rkt
intake: 2 forms mapped and valid against http://example.org/StructureDefinition/screening-blood-pressure
panel codes (from bp-panels.vcl): 85354-9, 55284-4

patient  date        systolic  diastolic  hypertensive
ann      2026-09-14  152       96        yes
ann      2026-10-02  148       92        yes
bo       2026-10-03  124       79        no
```

## Install

The examples are Racket programs, so the downloaded tools are not enough.
[Build fhir from source](https://oloveluck.github.io/fhir/#(part._source)), then, in the folder that
holds its repositories:

```sh
git clone https://github.com/oloveluck/fhir-examples.git
raco pkg install --link --auto fhir-examples
```

Run the commands from inside `fhir-examples`.

## Examples

| Directory | What it shows |
|---|---|
| [`examples/`](examples/) | FHIR operations called like functions; a form taken through a map, a profile and a rule (the one to copy for your own); [a language made from a guide](examples/guide-language/README.md); [a server built from a guide by an agent](examples/build-school/README.md) |
| [`screening/`](screening/README.md) | the program above, and the same program as a server |
| [`notes-to-fhir/`](notes-to-fhir/README.md) | a model turns clinic notes into FHIR, and a specification decides whether it got them right |
| [`ig-servers/`](ig-servers/README.md) | servers generated from six published guides, each checked against its guide |

## Measurements

| Directory | What it measures |
|---|---|
| [`compare/`](compare/) | the toolkit beside other [Python FHIR libraries](compare/python/README.md) and other [CQL engines](compare/cql-engines/RESULTS.md) |
| [`ecosystem/`](ecosystem/README.md) | measures, forms, plans and decision support against published guides and reference engines |
| [`agent-bench/`](agent-bench/README.md) | agents on two published benchmarks, MedAgentBench and FHIR-AgentBench |
| [`value-experiment/`](value-experiment/RESULTS.md) | controlled experiments: does the toolkit help an agent, and where does it not |
| `bench.rkt` | how well a model writes a published profile from its description |

The right answers come from someone else: a published benchmark, a reference implementation, or the
authors' own test cases. Results that show no difference are reported too.
**[MEASUREMENTS.md](MEASUREMENTS.md)** lists every number with its harness.

## Documentation

**[oloveluck.github.io/fhir-examples](https://oloveluck.github.io/fhir-examples/)**: the examples
walked through, smallest first, and the benchmarks.

- How it is tested: [TESTING.md](TESTING.md).
- How it is built: [CLAUDE.md](CLAUDE.md).

License: MIT. The guides used as benchmark tasks keep their own licenses (mCODE: CC0-1.0).
