# cql against the other open-source CQL engines: measures, right and fast

The method, written before any scored run. RESULTS.md holds what the runs printed.

Four engines that evaluate published quality measures written in CQL:

- **cql**, this family's. CQL is translated to ELM, held to the reference translator's ELM. The ELM
  is then run in a Racket CS process. A definition is walked first, then compiled once through the
  Core IR into closures (machine code), with optimisation passes; FHIRHelpers runs natively.
- **cqf-fhir-cr** 4.17.0: cqframework's Java engine, the one HAPI FHIR's clinical reasoning
  operations run on. It translates the Library's CQL itself and interprets the ELM on the JVM. It
  is driven as a library through `../../ecosystem/reference/` (`Bridge.java` only calls and
  prints; with `timing` it prints the engine call's own time in microseconds).
- **cql-execution** 3.3.2 with **cql-exec-fhir** 2.2.0: cqframework's JavaScript engine, run on
  Node 22. It interprets ELM, so it is given the ELM the content publishes (the reference
  translator's, `application/elm+json`): it is spared translating.
- **fhir4ds-v2** 0.0.27: CQL translated to SQL and run in DuckDB. It is measured at scale only, as
  `../fhir4ds/` measured it (its own method). It is run again here on the same machine as the
  others.

Not measured, and why:

- Google's `cql` (Go): its README says only the FHIR 4.0.1 data model is supported, so it cannot
  read these QI-Core libraries. It also lacks interval promotion and uncertainties.
- Firely's .NET engine: it needs a .NET SDK this machine does not have.

## The material

`ecqm-content-qicore-2024` (cqframework, CC0), fetched by `../../ecosystem/ecqm.rkt`: 71 eCQMs,
their Libraries (CQL and published ELM), the value sets with expansions, and the 3,509 test cases
MADiE exported with them. Each case is one patient's record with the individual MeasureReport
MADiE expects.

## A: every case of the 71 measures

Each engine is given, for each case:

- the measure, its Libraries and the value sets from the content;
- the case's resources as published, with its MeasureReport left out;
- the Measurement Period that report states.

Each engine answers the case's populations:

- cql: `measure-results` for the case's patient.
- cqf-fhir-cr: `Measure/$evaluate-measure`, report type `subject`. The measure's cases are loaded
  together into its repository once, with ids made unique (as `measure-evaluate.rkt` asks).
- cql-execution: each population criterion of the Measure evaluated in a PatientContext over a
  Bundle of the case. The criteria values become populations in Racket, by the same scoring rules
  cql uses (`cql/scoring`).

**Right** means every population count of every group the expected report states equals
MADiE's. Measure observations and strata are not compared, because the engines write them
differently.

**Time:**

- Each case is evaluated twice in one process per engine and measure.
- *Warm* is the second evaluation: the data given, the populations computed, the compiled measure
  reused.
- *First* is the first evaluation of a measure's first case. It includes translating or compiling
  what that engine compiles. cql-execution has no translation to do.
- A case an engine cannot evaluate is counted not right, and its time is still recorded.

## B: at scale

The four measures `../fhir4ds/` compared, each case copied 200 times under new ids (11,600 to
12,000 patients a measure). The whole population is evaluated at once:

- cql on one thread, and on four worker processes;
- fhir4ds;
- cql-execution, one patient after another.

Each copy must answer what its case answered with the same engine. fhir4ds's and cql's numbers
come from `../fhir4ds/compare.rkt`, run again on this machine.

## Running it

```sh
racket ../../ecosystem/ecqm.rkt                       # the content, once
(cd js && npm ci)                                      # cql-execution, cql-exec-fhir
sh run-js.sh out                                       # cql-execution over every measure
racket compare.rkt out                                 # cql and cqf-fhir-cr, then the comparison
sh run-all.sh out <python with fhir4ds>                # everything above, then B, in order
sh run-attribution.sh > out/attribution.txt            # cql under each evaluator setting
```

`ecosystem/reference/build.sh fetch` builds the Java engine (222 MB of jars from Maven Central).
