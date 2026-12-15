# Does the language-oriented approach to FHIR add value for an agent?

Protocol, written 2026-11-22 before any run of it. What is fixed here is not changed after the
sealed tasks are run; a change made before that is dated in "Amendments" at the end.

## The question

An agent can work with health data in two ways.

- **L, the languages.** It writes FHIR's languages (FHIR Shorthand, CQL, the mapping language,
  VCL, FHIRPath, SQL on FHIR views and SQL over them) and a toolkit checks and runs them.
- **G, the general route.** It reads and writes FHIR JSON over REST and computes with a
  general-purpose language (Python). This is what an agent does today with any FHIR server.

Does L make the agent more often right, cheaper, or safer than G, by a margin that matters?

"No" is a possible answer and the protocol is written so that it can come out. What was measured
before this protocol (results/2026-11-16-dsl-vs-json.md, agent-bench/results/) says: writing a
small artifact from stated requirements, JSON and a language are equally correct and the language
is half the tokens; reading a record with the data alone, L is a little ahead (118 against 109 of
150); the large results (147 of 150 at 10k tokens) came from arms that differed from the REST arm
in more than the route: a tuned harness, the benchmark's training examples, weeks of iteration.

## What is held equal

Everything but the route:

1. **Model**, and its settings.
2. **Harness.** Each arm's actions are the tools of one process; no shell; the same system
   prompt; a prompt that holds the task and how to use the arm's tools; the session ends when the
   answer is given. (The token savings found earlier were mostly this, so both arms get it.)
3. **Material.** What one arm is given from a benchmark's training split, the other is given.
4. **Preparation.** Where an arm prepares once before the tasks (L: an agent defines tables over
   the store), the other arm gets a preparing agent with the same material, the same instruction
   ("make the task agents as right and as cheap as you can") and the same time limit, free to
   write whatever helps (notes, a Python library, cached extracts).
5. **Checking.** Where a write is checked, both arms' writes are checked by the same validator
   with the same rules. A third arm, G0, writes to a server that checks nothing, because many do.
6. **Tuning effort.** L has had weeks of tuning; G has had none. So before the sealed run an
   agent whose only goal is to make G win is given the development tasks and a fixed number of
   iterations (5) on G's prompt, tools and preparation. L gets the same 5 on tasks it has not
   been tuned on (experiments B and C), and none where it already has (A).
7. **Rounds.** The same limit of model calls and of feedback rounds.

## The experiments

| | task | truth | tasks (dev / sealed) | arms |
|---|---|---|---|---|
| A1 | answer questions of a hospital's records (FHIR-AgentBench) | the benchmark's recorded answers, its own grader | 150 valid / 409 test | L: SQL over tables defined on the store. G: REST and Python, prepared the same way. R: SQL on the original relational database (the ceiling: the form the questions were written for) |
| A2 | clinical tasks: look up, compute, record, order (MedAgentBench) | the benchmark's reference solutions | 30 / 270 | L: query, post, finish over the workspace. G: get, post, finish over REST, and Python |
| B | record and correct data under a clinic's rules, with traps (a unit the rule forbids, a code without its system, a patient that does not exist, a day off the calendar, a value for the wrong patient) | by construction: each task states the facts; what the store holds afterwards is compared with them | 20 / 80 | L: staged FSH, checked, committed. G: JSON to a validating server. G0: JSON to a server that checks nothing |
| C | compute over a population: who meets a rule, the latest value, a count in a window | by construction: a generator decides each patient's answer first and then writes records that give it, with the mess real records have (a Period where a dateTime is usual, two units, an entered-in-error result, two codings, a time zone at midnight) | 15 / 60 | L-cql: CQL. L-sql: views and SQL. G: Python over REST |

Already measured and reported as they are, not run again: a profile from requirements (FSH
1427, JSON 1431 of 1431 facets; 0.9k against 1.8k tokens) and one change to a resource (every
arm 60 of 60; 26 tokens as rules, 50 as a JSON Patch, 535 whole).

Tasks of B and C are written by an agent that is told the clinical setting and the kinds of trap
and has not seen this toolkit, its guides or its tests, so that they are not chosen for what L is
good at. The generator and the tasks are committed before any arm is run on the sealed set.

## Outcomes

For every task and arm, three passes.

- **Right** (primary). A1, A2: the benchmark's grader. B: after the task, the store holds
  exactly the stated facts, nothing invalid and nothing extra. C: every patient's answer is the
  generator's.
- **Harm** (B only, primary for safety): a wrong or invalid fact left in the store.
- **Cost**: input tokens, output tokens, model calls, seconds, per task; and the preparation's
  cost, once, per arm.

## Analysis

Paired by task. Correctness: the difference in the share right, with a 95% interval from a
paired bootstrap over tasks (a task's value is its share of three passes right), and McNemar's
exact test on tasks right in all three passes. Cost: the ratio of means with a bootstrap
interval. Five primary comparisons (A1 L-G, A2 L-G, B L-G harm, C L-cql-G, C L-sql-G), Holm's
correction at 0.05.

**"Adds significant value" means**, for a family of task: L is right more often than G with the
interval above zero and a difference of at least 5 points; or L is not worse (interval above −3
points) at two thirds of G's cost or less (interval of the ratio below 0.67). Anything else is
reported as "no difference shown", with the interval.

A1's R arm is not a comparison of routes. It says how far each route is from the form the
questions were written for.

## What can still be wrong with it

- The toolkit and both arms' harnesses are written by the same hands. The adversarial tuning of
  G (6 above) is the guard; its transcript is kept.
- One model family. A result is about that model.
- A1's questions come from SQL templates, which favours any route that ends in SQL. A2, B and C
  do not.
- B's and C's truth is by construction, so it is only as real as the generator's mess.
- A1 and A2 have no questions L has not been scored on: its iterations were confirmed on the
  whole validation and test splits of FHIR-AgentBench and on all 300 MedAgentBench tasks (its
  rules were read from the training split only, but a run that failed its gate was fixed and
  run again). G's tuner sees the development tasks only. So A1 and A2 can flatter L, and B and
  C, whose tasks neither arm has seen, are what a claim should rest on.

## Amendments

### 2026-11-22, before any sealed run: narrowed to one comparison (M)

The owner: "I want just enough to determine if there is significant value to using the FHIR
tools with the cli or mcp compared to the harness alone." So one comparison is run first, and
A1, A2, B and C above are run only if asked for afterwards.

**M. The toolkit's tools against the harness alone.** One agent harness (the tools of one
process, no shell, the same system prompt, the same `python` and `answer` tools, the session
ended when the answer is written); the data alone, no training material, no preparation.

- **T** (arm `mcp-tools`): the toolkit's reading tools, `query` and `describe`, served by
  `raco fhir-mcp` as it ships, and its one-page reading card in the prompt.
- **H** (arm `rest-tools`): `get` on a plain FHIR REST server over the same store, and Python
  that can fetch from it; the REST lines in the prompt.

Tasks: FHIR-AgentBench's `fab/test-heldout-150.json`, 150 questions that have been run only on
the tables arms: never on H, and never on the workspace or MCP arms whose tools and card T is.
Truth: the benchmark's recorded answers, its own grader, as scored. One pass of each arm.

Analysis and thresholds as above (paired by question; "significant value" = right more often by
at least 5 points with the interval above zero, or not worse by 3 points at two thirds of the
input tokens or less).

One extension, stated now: if the verdict is "no difference shown" and it is not a clear null
either (the difference's interval inside ±5 points and the cost ratio's inside 0.67 to 1.5), the
109 questions of `fab/test-fresh-109.json` are run on both arms and the 259 analysed together.
Nothing further is added after that.

What can flatter T: its tools and card were tuned on other questions of this benchmark
(rounds 1 to 6: `valid-150`, `test-150`); H has had no tuning. So if T shows value, H is then
given the tuning of point 6 (an agent whose goal is to make H win, 5 iterations on `valid-150`)
and run again on the same 150; the claim stands only if it survives that. If T shows no value
with this advantage, that is the answer.

Not covered by M: writing data (safety), computing over a population, MedAgentBench, and the
command line (the same tools from a shell, which adds the shell's own cost to both sides).

### 2026-11-22, after M and before any run of it: the specification experiment (S)

The owner's hypothesis: "English specification language lacks the specificity and a programming
language provides this. Systems are described with the spec as the source of truth. Spec first
not narrative first. The language makes it possible to build systems with complex concepts
without ambiguity."

**What is tested.** One system described two ways by the same third party, and independent
implementers building it from each description. If English lacks specificity, implementers
working from the narrative will build systems that disagree with each other and with the
intended behaviour, and implementers working from the formal specification will not.

**Material** (`cql/tests/vendor/qicore-2024`, cqframework/ecqm-content-qicore-2024, CC0): four US
clinical quality measures published by their steward — breast cancer screening, cervical cancer
screening, controlling high blood pressure, diabetes glycemic status above 9% — each with

- its **narrative**: the measure's published English (description, the criteria of each
  population, guidance, rationale and recommendation statements), as in its Measure resource;
- its **specification**: the measure's CQL library and every library it includes;
- its **test cases**: 190 patients with the expected result of each (58, 29, 60 and 43), written
  by the measure's authors.

**Arms.** An implementer is an agent that writes one Python function, `evaluate(resources,
valuesets, period_start, period_end)`, answering for one patient whether they are in the
initial population, the denominator, the denominator exclusions and the numerator.

- **N, narrative first**: given the narrative.
- **S, spec first**: given the CQL, and which of its definitions is which population. It cannot
  run CQL; it reads it and implements what it says.
- **X** (no model): the CQL run by this toolkit's engine, as a reference for what a
  specification that is executed gives: 188 of the 190.

Everything else is the same for N and S: the model; the tools (Python, reading and writing
files in its own directory); the prompt but for the sentence naming the description; the
terminology (the value sets and codes the measure declares, by name, with their members: the
published measure lists them beside the narrative too); a sample of the test patients, a fifth
of each measure's (their records only, no expected results, names removed: one measure's test
patients are named after their expected result); the contract of the function, with the rules
of a proportion measure that hold for any measure (denominator only within the initial
population, exclusions only within the denominator, numerator only within the denominator and
not excluded); a script that runs the function over the sample. No network, nothing outside
its directory (each session's commands are audited for it).

Five independent implementers for each measure and arm: 40 sessions.

**Outcomes**, over the test cases that were NOT in the sample (four fifths):

- **Right** (primary): a case is right for an implementation when all four populations are the
  expected ones. An implementation that does not load or raises on a case is wrong on it.
- **Agreement** (primary for "without ambiguity"): the share of cases on which the five
  implementers of an arm give the same four answers.
- **Cost**: input and output tokens, model calls, seconds for an implementation.

**Analysis.** The difference S − N in the share right, pooled over implementations and cases,
with a 95% interval from a two-level bootstrap (implementations resampled within measure and
arm, cases within measure), and a permutation test of the arm labels within measure. The same
difference for agreement, bootstrapped over cases. "Significant value" as defined above: at
least 5 points with the interval above zero.

**What can be wrong with it.**

- Four measures. The intervals describe these four; whether it holds for other systems is an
  argument, not a result of this run.
- The measures are public and the model may have read them, the CQL included. That helps N
  (it may recall what the narrative does not say), so it works against the hypothesis.
- The narrative was written to be read beside the CQL, not to stand alone. It is still the
  English the steward publishes as the measure's description, and what narrative-first has.
- S's implementers translate a formal language by hand, which a spec-first system does not do
  (it runs the specification: X). S isolates the description from the engine: the same target
  language, the same hands, only the description differs.
- The expected results are the authors', with the two known oddities of this export (values
  written as concepts where the case describes a percentage); both arms are held to them alike.

### 2026-11-22, after S: a programme of experiments, and D (the definition as the implementation)

The owner: "I want to keep doing experiments to find the real advantages of the fhir language
ecosystem I've built", and of what those might be: "I can write real code with fsh. Operation
definition make the implementation."

**The programme.** One claimed advantage to an experiment, each stated here before it is run,
under the rules above: one factor differs; the truth is not this toolkit's where that can be
had; the thresholds of "significant value" are the ones already fixed; a null is reported as a
null. In this order, each with its own amendment before its run:

1. **D** (below): the definition is the implementation, so the two cannot drift apart.
2. **B** and **C** as first written: writes that are checked are safer; a rule computed over a
   population.
3. **E**: an error said at its cause. A defect planted in a specification (a profile, a map, a
   library); the turns and tokens to find and fix it from the toolkit's message, against a
   validator's.
4. **S2**: S on another kind of system (a guide's profiles described in its narrative and in
   FSH), since S was four measures.

**D. What is tested.** A FHIR operation is published as an OperationDefinition: its inputs and
outputs, their types, how many of each, the codes an input may take. In this toolkit's
capability language the operation is declared once and the server follows from the
declaration: the definition it serves, the checking of every request against it, the checking
of what the handler answers. The claim: an implementation built that way conforms to its
definition more often than one built by hand, and follows a change to the definition at less
cost. The prediction, stated and not a threshold: about level when first built, apart after the
definition has changed.

**Tasks.** Three clinical calculator operations, written by an agent that has not seen this
toolkit, its guides or this repository. For each: an OperationDefinition (system level, flat
input and output parameters) with a statement of the computation and its rules; then three
changes, one after another, each a new OperationDefinition with the change in words as a
changelog would say it — (1) a new required input that the computation uses, (2) an existing
input constrained (its type, its codes, how many), (3) an output changed (renamed, added or
retyped). For each of the four versions, a suite of requests with the expected answer of each:
requests that conform, with the outputs the statement gives, and requests that do not, one
fault each. A second agent, as independent, checks every case against the definition and the
statement; a case it disputes is dropped before any implementation exists (the count is
reported). A fourth operation, written first by the same author, is for trying the harness and
both arms' prompts; its results are not counted.

**The contract**, given word for word to the author, the checker and both arms. The operation is
called by `POST /$<code>` with a FHIR Parameters resource as JSON. A request that conforms is
answered 200 with a Parameters resource holding exactly the outputs the definition declares,
each of its declared type, with the values the statement gives. A request that does not conform
is answered with a 4xx status and an OperationOutcome; it does not conform when a required input
is missing, an input is given more times than its maximum, an input's value is of another type
than declared, a code is outside a binding the definition requires, or a value breaks a rule the
statement states. Not tested, because FHIR leaves them to the server: an integer where a decimal
is declared (and the reverse for a whole number), an input the definition does not name, GET.

**Arms.** An implementer is an agent that builds a server for the operation and, in three later
sessions (each a new session that finds the directory as the one before left it, the new
definition, the definition before, and the change in words), brings it up to each change.

- **L, declared**: `#lang fhir/capability`, served by `raco fhir-server serve`; given the
  language's guide as it ships (`raco fhir guide capability`) and the commands `racket` and
  `raco`.
- **G, by hand**: Python 3, standard library, written any way the implementer likes (it may
  read the definition at run time).

Everything else is the same: the model; the prompt but for the sentences naming the route; the
definition, the statement, the contract; a fifth of each version's requests as examples,
without their expected answers; a script that starts the server and sends it the examples;
`curl` to its own server; no network, nothing outside its directory (each session's commands
are audited). Five implementers for each operation and arm: 30 lineages of four sessions.

**Outcomes**, over the requests that were not examples:

- **Right** (primary): the status class, the resource type, and for a 200 the outputs — the
  names, each value's type, each value (a number within the case's tolerance). A server that
  does not start is wrong on every request. Pooled over the four versions; and, stated ahead as
  the second reading, over the three versions after a change.
- **Cost** (primary): input tokens of a lineage, and of its three change sessions alone; with
  output tokens, seconds and the lines of the implementation each change touched.

**Analysis.** L − G in the share right, with a 95% interval from a two-level bootstrap (lineages
resampled within operation and arm, requests within operation and version) and a permutation
test of the arm labels within operation; the ratio L/G of input tokens with a bootstrap interval
over lineages. "Significant value" as defined above: right more often by 5 points with the
interval above zero; or not worse by 3 points at two thirds of the input tokens or less.

**What can be wrong with it.**

- The suite tests conformance to the definition, which is what the declared route checks by
  construction. That is the claim, not a flaw, but it means D says nothing about how good the
  handlers' clinical logic is beyond the statement's computation.
- The model writes far more Python than Racket; L's handler is Racket. That works against L.
- L reads a guide G does not need. Its tokens are counted.
- A capable implementer by hand can build its own layer that reads the definition. If it does,
  and the arms are level, that is the answer: the layer is cheap to rebuild.
- Calculators with flat parameters. Operations over stored data, nested parameters and
  resources as inputs are not covered.
- The toolkit is used as it is at the commits recorded with the results: nothing in it is
  changed between this amendment and the end of D's run, whatever the trial operation shows.
- The expected answers are the author's; both arms are held to them alike.

### 2026-11-22, after D: V (verifying against the source of truth)

The owner, after D: "I want to show the value of the fhir tooling and have that value be real
… I'm thinking without a single source of truth it's impossible to verify correctness." It
takes the place of B in the programme's order; B, C, E and S2 follow as stated.

**What is tested.** M, S and D compared ways of *building*. In each, a model built the thing
by hand about as well as with the toolkit, and what told right from wrong was something that
could be run against it: the authors' test cases, a request suite. V asks about that part. An
implementation exists and may be wrong. Can an agent find and correct what is wrong with it
(a) by reading it against its description, (b) with the expected answers for a few test
patients, as a test suite gives, or (c) with the specification itself executed, which answers
for any patient? The claim: without something that decides, checking does not make an
implementation more right; and a specification that runs is worth more than a fixed set of
expected answers.

**Material.** S's forty implementations as their implementers left them (twenty written from a
measure's narrative, twenty from its CQL; ten of the forty are right on every held-out case),
committed as `spec-first/implementations/`; S's four measures, their descriptions, terminology
and sample patients; the authors' 151 held-out cases, which no session sees.

**Arms.** A checker is an agent given one implementation, the description its implementer had
(the narrative, or the CQL to read), the terminology, the sample patients and the script that
runs the implementation over a directory of patients, and told to check the implementation and
correct any error it finds. It may write further patients. The three arms differ in one thing:

- **R, read**: nothing more.
- **T, tested**: the measure authors' expected answers for the sample patients (a fifth of
  each measure's cases: 12, 6, 12 and 9).
- **O, oracle**: a command that runs the measure's CQL with this toolkit's engine over any
  directory of patients and prints its four answers for each. It prints answers only: a
  checker of an implementation written from the narrative still has the narrative alone to
  read.

One session for each implementation and arm: 120 sessions, the same model, tools (Python and
files in its directory; O's one command besides), prompt but for the sentence naming what the
arm adds. Each session ends by writing its belief: whether the implementation is now right for
every patient.

**Outcomes**, over the held-out cases, each implementation before and after its session:

- **Right** (primary): as in S, all four populations as the authors expect.
- **Fixed and broken**: of the answers wrong before, the share right after; of those right
  before, the share wrong after.
- **Belief**: how often a checker that says the implementation is right is left with one that
  is right on every held-out case.
- **Cost**: input and output tokens, seconds.

**Analysis.** Paired by implementation and case. O − R, O − T and T − R in the share right
after, each with a 95% interval from a bootstrap (implementations resampled within measure and
origin, cases within measure) and a test that swaps the two arms' labels within an
implementation. The forty are 95.7% right before, and the executed CQL is right on 150 of the
151 cases, so over all forty an arm can gain 3.6 points at most: the bar of 5 points cannot be
met there, and it is stated now that it is applied where there is room, to the twenty written
from the narrative (93.0% before). "Significant value" for V: among those twenty, O is right
more often than R by 5 points with the interval above zero. Over all forty the differences and
intervals are reported, with the share of wrong answers fixed.

**What can be wrong with it.**

- The oracle is this toolkit's engine and the truth is the authors' cases; they differ on one
  case of 151. A checker that follows the oracle follows it there too. That is what a single
  source of truth means, and it is counted against O.
- O with the narrative mixes two things: the narrative to read and the CQL to ask. It is the
  situation of someone holding a published measure they cannot read but can run.
- T's expected answers are the authors', which someone had to write; O's are computed. V does
  not price that.
- Forty implementations of four measures by one model; ten start with nothing to fix and can
  only be broken.
- The harness is tried on two implementations in each arm first; those sessions are not counted
  and the sealed run starts every session afresh.

### 2026-11-22, before V's sealed run: V is every kind of artifact the toolkit runs, not measures alone

The owner, on reading V: "This should go beyond measure implementations. Also FHIR spec
implementation, mappings, valueset definitions, all the things the toolkit provides."

V as stated above is its first part, **V-measure**, unchanged but for one thing learnt in the
trial: a session is given at most 60 model turns in every arm (the trial's oracle session on
one implementation took 78 turns and 3.5 million input tokens writing patients to ask about).

The same design is then run for each kind of artifact for which someone other than us has
published both the artifact and what it must answer. The common form:

- **The source of truth** is a published artifact in one of FHIR's languages.
- **The implementation** of it is code outside the toolkit (a Python function), written by an
  independent agent from the artifact and whatever English its publisher gives.
- **Checkers** correct it under R (read), T (the third party's expected answers for a sample
  of inputs) and O (the toolkit runs the artifact on any input).
- **Truth** is the third party's, on inputs no session sees. The toolkit's own agreement with
  that truth is reported beside the arms: it is the oracle's ceiling.
- Outcomes, analysis and the bar are V-measure's.

| part | the artifact | implemented as | truth (not ours) | the oracle |
|---|---|---|---|---|
| V-measure | four eCQMs' CQL | the four populations for a patient | the authors' MADiE cases | cql's engine |
| V-profile ("FHIR spec implementation") | profiles of published guides (StructureDefinitions) | whether a resource conforms | HL7's reference validator (the Java one), over the guides' own examples and resources changed from them | fhir-validation |
| V-view | the ViewDefinitions of the SQL on FHIR test suite | a view's rows for some resources | the suite's expected rows | sql-on-fhir's engine |
| V-map | the maps of the FHIR mapping tutorial and of HL7's structure-mapping test cases | the map's output for a source | their expected outputs | fml's engine |

Each part is stated in full (units, sizes, what is held out) in an amendment of its own before
its sealed run, in the order of the table. Two things are said now because they limit what
this can show:

- **Value set definitions are not a part of V.** A value set over a code system that is at hand
  is finite: asked of every code, the oracle states the whole truth, there is nothing to hold
  out, and an "implementation" is the list. What can be tested for a value set is whether a
  *definition* written from requirements means what was asked, checked by expanding it — the
  author's side, which is E's question (an error seen at its cause) and is run there, for value
  sets, maps and profiles as written in the toolkit's languages.
- **Mappings have little third-party truth.** Expected outputs exist for the tutorial's thirteen
  small steps and six HL7 test cases; no published real-world map comes with outputs someone
  else vouches for. V-map is run on what there is and will be read as that.


### 2026-11-22, before V-profile's sealed run: V-profile in full

**The artifact.** Six profiles of US Core 9.0.0, by a rule fixed before anything was run: of the
guide's resource profiles with at least four published examples, the six with the most elements
in their differential — Patient, MedicationRequest, Organization, Practitioner, Condition
(problems and health concerns), ServiceRequest (`verify/profile-cases.rkt` `profiles`).

**The cases** (741; `cases`). Each profile's published examples (28 in all), and copies of them
with ONE change: an element removed, a code or its system replaced, a list entry doubled, a value
replaced by text, an element the type lacks added — up to six of each kind an example, drawn by a
seeded choice from every place the change can be made.

**Truth.** HL7's reference validator (validator_cli 7.0.6, FHIR 4.0.1, the guide's package, no
terminology server — none is reachable from here —, example urls allowed): a case is valid when
it reports no error. Its verdicts are committed (`verify/truth/`): 393 cases valid, 348 not;
every published example valid.

**Sample and held out.** A profile's first example (by id) and its changed copies are the sample
(158 cases), shown to implementers and checkers under names that do not say what was changed.
The other 583 are held out: no session sees them.

**The implementations.** Five a profile, thirty in all, each written by an independent agent
(a build session) as one Python function, `valid(resource) -> bool`, from: the profile's
published StructureDefinition and the definitions it rests on (the resource type and every FHIR
R4 datatype, the extensions it names or its examples carry, the value sets those definitions
bind and their code systems, the code systems of the codes in its examples — a rule,
`verify/profile-materials.rkt` `spec-files`; all as published in the two packages the truth was
judged in), a statement of what valid means (HL7's validator's errors, as run), the contract,
the unlabelled sample, and a script that runs the function over files. The function may read
those definitions when it runs.

**The checkers.** Each implementation is then checked and corrected by three more agents, one an
arm, each with everything its builder had and the implementation:
- **R** nothing more;
- **T** HL7's validator's verdict for each sample resource;
- **O** a command that holds any resource the checker gives it to the profile's published
  definition and prints `valid` or `invalid` — this toolkit's validator. The verdict alone: what
  is wrong is not said (an error said at its cause is E's question, not this one).
Every session, building or checking: the same model, at most 60 turns, Python's standard library
and the files of its directory, no network; the oracle's one command for O. 120 sessions.

**Outcome and bar.** The share of held-out cases on which an implementation's verdict is HL7's,
as built and after each arm's session; V's bar on O − R (5 points, the 95% interval above zero;
implementations and cases resampled within profile, a case paired across arms and
implementations), with O − T and T − R, verdicts fixed and broken, implementations right on every
held-out case, what each checker said it believed, and a session's cost. The analysis is
V-measure's code (`verify.rkt`), read by `verify/profile-verify.rkt`.

**What the oracle was before this run, and what was done to it.** The oracle is a product under
test too, so its own agreement with the truth was measured first. As committed (fhir 011ee15) the
toolkit's validator agreed with HL7's on 659 of the 741 cases (522 of the 583 held out): it
refused nothing HL7's passes, and passed 82 that HL7's refuses. Its misses were read ON THE
SAMPLE CASES ONLY and fixed as classes in the validator (nothing inside an extension was checked;
`{}`; a code its code system lacks; a coding's system in a required binding; a slice told by a
value set; a slice's maximum; the invariants of datatypes), each gate of the validator holding.
It now agrees on 736 of 741, and on 578 of the 583 held out (99.1%) — the oracle's ceiling. Of
the held-out cases only that count was looked at, never which. So: the oracle has been improved
with the sample's verdicts, which are exactly what arm T is given; it has not seen the held-out
truth. A reader who thinks that still favours O should read O − R with it in mind; the same
fixes are in the toolkit for everyone, which is the point of having a third party's verdicts.

**What this can and cannot show.** Whether an executable definition, asked about inputs of the
checker's own making, leaves a hand-written check of conformance closer to the reference than
reading the definition or having a fixed set of labelled examples. One guide, one model, single
changes of five kinds; a function that may load the definitions is a small validator, and thirty
of them written in an hour each will be far from HL7's. If they are so far that no arm moves
them, or so near that there is nothing to fix, that is the result.

**Prediction, for the record.** As built, 75% to 90% right; R changes little; T fixes what the
sample shows (a few points); O is at least 5 points above R, because every "unknown element" and
"wrong code" case is a question the oracle answers and a reader has to derive.

A trial (one implementation of one profile, built and checked in the three arms) is run first to
find faults in the harness; its sessions are not counted and its directory is not the sealed
run's.

### 2026-11-22, after V-profile's trial and before its sealed run

The trial (one implementation of the Organization profile, built and checked in the three arms;
not counted) found one fault in the harness and nothing to change in the design:

- A checker wrote two scratch files beside its directory (`../t.py`), and the harness, which
  moves a session's directory into the run and removes what held it, failed on the directory
  that was not empty; that session left no record and was run again. The harness now keeps such
  files with the session, under `_outside/`, and the run's log marks the session
  (`agent-bench/run-agent.rkt` `settle!`). Another checker wrote its test resources under
  `/tmp`. Neither reads anything it was not given; both are counted and reported, not excluded.
- The implementation as built was right on 94.1% of its held-out cases — above the 75% to 90%
  predicted — and no arm changed it. The prediction and the bar stand as written.

One thing about the oracle changed between the trial and the sealed run, and is said here because
the oracle is part of what is tested: a gate of this repository (the six fetched guides'
examples through their generated servers) showed that one of the validator's new checks refused
published examples of two other guides — a code of a system that a value set takes whole but
whose content is not at hand was read as "not in the value set". That check now says "cannot
say" unless the value set's definition never names the system. Its agreement with HL7's
verdicts on the 741 cases is what it was: 736, and 578 of the 583 held out.

### 2026-11-22, after V-measure and V-profile: where the programme stands, and a proposal

Not run, and not to be run without the owner's word: this entry is a reading and a proposal.

**What five experiments have shown.** M: the toolkit's reading tools against REST and Python, no
difference. S: a system built from its formal specification is right more often than one built
from the narrative (+5.4 points), and the specification executed more often still. D: an
operation declared in the capability language was right less often than one written by hand,
until two defects the experiment found were fixed; then level. V-measure and V-profile: a
checker that can run the published artifact fixes more of what is wrong than one that reads or
has labelled samples, and breaks about as much by copying the artifact's executor where it
differs from the truth; no difference in how often implementations end up right. Across all
five, the one advantage that held is S's, and it is an advantage of having a formal
specification, not of this toolkit's tools.

**What was found beside the questions asked.** Each time the toolkit was set beside a third
party's verdicts on inputs it had not been built on, it was wrong somewhere nobody knew: two
defects in the capability runtime (D), and 61 of 583 verdicts of the validator (V-profile: an
agent's own two-minute validator was ahead of it), now 5. That is where measurable correctness
was gained in this programme.

**V-view and V-map are not run as stated.** Two parts gave one answer, and these two could add
little: the view suite's expected rows are the engine's own conformance target (its agreement
with that truth is 144 of 144 by construction, so there is no ceiling to measure), and the
mapping tutorial's outputs are 43 small cases the engine was built against.

**Proposed instead (H: held to the reference).** For each engine the toolkit ships, the method
that worked on the validator: a reference implementation run on published inputs and on copies
changed in one small way; this toolkit's answer beside it; the disagreements on a sample read
and fixed as classes, the rest held out and only counted. HL7's validator jar holds reference
implementations of FHIRPath and of the mapping language as libraries (its command line needs a
terminology server for a transform, which this environment's network does not reach; the
library does not); SQL on FHIR has a reference implementation in JavaScript; FSH has SUSHI.
The outcome is not an agent comparison: it is how often each engine gives the reference's
answer, before and after, on inputs nobody tuned it on — a number a user of the toolkit can
rely on, and the thing V showed an oracle's worth to be.

### 2026-11-23, H begins: FHIRPath held to HL7's Java engine

The owner's word on the proposal above: "Continue with your recommendation." H is run one engine
at a time, each part stated here before its first comparison is made. This entry is the first
part. Before it was written one thing was tried and nothing compared: that HL7's validator jar
(validator_cli, the one V-profile's truth came from) can be driven as a library, in one process,
to evaluate FHIRPath as its own `fhirpath` command does — it can (seven seconds to start, then
milliseconds a pair).

**The question.** How often does this toolkit's FHIRPath engine give the answer HL7's Java engine
gives, on published expressions over published resources and on both changed in one small way —
and, where the two differ, which of them the specification bears out?

**The reference.** `validator_cli.jar` as a library: the validator's own FHIRPath engine over its
element model of the resource, FHIR 4.0.1, the core package alone, no terminology server — what
`java -jar validator_cli.jar fhirpath` does. A bridge in Java
(`value-experiment/reference/FhirPathReference.java`) reads a list of (resource file, expression)
pairs and writes, for each, the items of the result or that the engine raised: an item's FHIR
type and its value when it is primitive, else its primitive leaves by path. The bridge calls the
engine and prints; it compares nothing and decides nothing. The reference's answers are
committed, so the comparison runs again without Java.

**The pairs**, each a resource and an expression, in four groups (the rules are code in
`value-experiment/reference/fhirpath-cases.rkt`, committed with this entry's harness before
any answer of the reference is read):

- *search*: every SearchParameter of the R4 core package and of US Core 9.0.0 that has an
  expression, for each of its base types of which US Core publishes an example — the expression
  whole, as published — over every US Core example of that type.
- *invariant*: every constraint, other than ele-1 and ext-1, in the snapshot of each such type's
  core StructureDefinition and of each US Core profile of it, at an element whose path names no
  choice (`[x]`) — the expression as published for a constraint on the resource, and
  `<path>.select(<expression>)` for one on an element — over every US Core example of the type.
- *probe*: a search expression E changed in one way: `(E)` followed by one of a fixed catalogue
  of continuations that between them call the functions and operators of the specification
  (existence, filtering, subsetting, combining, conversion, strings, math, tree navigation, types,
  equality, comparison, collections, boolean logic) — over the first three examples of the type
  in id order. Nothing that reads the clock.
- *changed*: the search and invariant expressions over V-profile's changed copies of the
  examples of its six profiles, of the three kinds that leave well-formed FHIR JSON (an element
  removed, a code or its system replaced, a list's first entry given twice). What an engine does
  with JSON that is not FHIR is not a question about FHIRPath.

Apart from these, and reported apart: the expressions of HL7's own FHIRPath suite for R4 over
its own input resources, by both engines. This toolkit passes that suite's expected outputs on
932 of 934; where the reference differs from it there, the suite says which is right.

**What is compared.** Each engine's answer is brought to one form, in Racket
(`fhirpath-reference.rkt`): `error` when the engine raised (messages are not compared); else the
list of items in order, each a kind and a value. The kinds: string (string, code, uri, id and
the other string-shaped primitives), integer, decimal, boolean, date, dateTime (with instant),
time, quantity, complex. A primitive's value is its text; two numbers are the same value when
they are numerically equal (`1.0` and `1`: precision is not compared); a complex item is the
sorted list of its primitive leaves, each with the path of element names that leads to it. Two
answers agree when they are the same list. This toolkit's engine is called as `raco fhirpath`
calls it (its static check on).

**Sample and held out.** A published expression (with its resource type) belongs to the sample
when the first byte of the SHA-1 of `<type> <expression>` is divisible by five — about a fifth —
and with it all its probes and every resource it runs over; the rest is held out. The suite
group is all sample: the engine was built on it.

**The procedure.** (1) Both engines over every pair, as committed (fhirpath 11e9b4b, fhir
1ba094c); the agreement counted, by group, sample and held out. (2) The sample's disagreements,
and only those, are read and sorted into classes; each class is put under one of three heads,
with its evidence: *ours* — this engine departs from the specification (FHIRPath N1 and FHIR's
additions; then HL7's suite): fixed, with a test that fails without the fix; *the reference's* —
the Java engine departs from the specification or from HL7's suite: kept, named, with the
sentence or the suite test that says so; *open* — the specification does not decide: named, and
the reference followed only where no test of this repository says otherwise. (3) The same pairs
again. A class is written down as a rule over a pair's expression and the two answers, read from
the sample alone; the held-out disagreements are counted by those rules and are not read.

**The outcome**, all from committed Racket: agreement before and after, by group, sample and
held out; the classes, with how many pairs of each part fall under each; the held-out
disagreements after that no class covers (a number, unread). Every gate of the family holds
throughout (the suites' floors: R5 1044/1044, R4 932/934; the 26 search parameters refused; the
validator's gates; every package's tests).

**What would count as what.** There is no bar and no agent here. The finding is the list: what
this engine got wrong that nobody knew (as the validator's 61 verdicts were), what HL7's own
engine gets wrong (a user who moves an expression between the two will meet it), and what is
left unread. A prediction, to be held to: the published expressions agree on more than 95% of
pairs before any fix; the probes on fewer than 90%; the largest class is this engine raising an
error — its static check — where the reference answers nothing.

**Then**, each with an entry of its own before it starts: the mapping language against the same
jar's StructureMap engine; SQL on FHIR against its JavaScript reference implementation; FSH
against SUSHI.

### 2026-11-23, H part 1 after its first read

Three things changed or were found after the first comparison (d0e77d3) and before the outcome
was written; RESULTS.md says each where it bears on a number.

- The compared form: a dateTime in UTC written `Z` and one written `+00:00` are the same value.
  The reference prints `+00:00` for an element whose text is `Z`, so every such element
  differed. The report made before this rule is kept beside the final one.
- The classes are rules over the expression, the two answers and the reference's error message
  (the entry above said the first two). A message is what tells "the reference does not know
  this function" from "the reference could not follow a reference".
- The harness had a defect that changed no count: a structure named `pair` hid Racket's `pair?`
  inside the module, so for one run the class rules matched nothing. The agreement figures never
  used it.

What the protocol does not provide for, and the outcome asks: 618 held-out pairs differ under no
class, and 60 raise under a rule whose cause in the sample is fixed. They have not been read.
Opening them ends their being held out, so it is a second pass with its own entry: the outcome
above stands as measured, and anything found there is reported as found after it.

### 2026-11-23, H part 1, second pass: the held-out pairs opened, and a fresh set

Stated before any held-out pair is read. Part 1's outcome (46c31fc) stands as measured; what
follows is after it and is reported as such.

**Opened.** The 678 held-out pairs of part 1 that differ under no class or under a rule whose
cause in the sample is fixed (618 and 60) are read, sorted into classes by the same three heads,
and what is this engine's is fixed with a test. Once read they are no longer held out, so the
agreement over part 1's pairs after this pass is a description, not a test.

**A fresh set, to test it.** The same rules of `fhirpath-cases.rkt` applied to two guides no
part of this programme has used for FHIRPath: IPS 2.0.1 and mCODE 4.0.0 — their published
examples; the search expressions of the R4 core package and of the guide for each type the
guide publishes an example of; the invariants of each such type's core definition and of the
guide's profiles of it; the same continuations over the first three examples of a type. No
changed copies, no suite. Both engines are run over it once, after this pass's fixes, with this
engine also as it was at part 1's outcome (fhirpath 36f52ff). None of its disagreements is read.
Reported: agreement before and after, and the differences counted by the classes as they stand
at the end of this pass — so the number of fresh pairs that differ under no class says how much
of what there is to find the two passes found.

**A prediction.** The unread 618 are mostly one or two more departures of the reference and a
handful of this engine's; on the fresh set, fewer than 1% of pairs differ under no class.

### 2026-11-23, H part 2: the mapping language held to the validator's StructureMap engine

Stated before any comparison. Tried first, nothing compared: the validator jar's mapping engine
runs as a library with no terminology server (its command line demands one) — one tutorial map
over its source gave the published result.

**The question**, as in part 1: how often does this toolkit's mapping engine (fml) give the
reference's result, on published maps over published sources and on both changed in one small
way; and where they differ, which the specification bears out.

**The reference.** `validator_cli.jar` as a library, FHIR 5.0.0, the core package, no terminology
server: a map's text parsed by its own parser, the source read against the map's source
structure, `transform`, the result written as JSON — what `java -jar validator_cli.jar transform`
does once it has a terminology server. A bridge (`reference/MapReference.java`) loads a step's
logical models, parses each map it is given, runs each (map, source) pair and prints the result
or that the engine raised; it compares nothing.

**The pairs** (`reference/map-cases.rkt`), over the FHIR mapping tutorial as ahdis/matchbox
ships it (fml's vendored corpus: 13 steps, each with its logical models, maps and sources —
the corpus fml was built on, so the published pairs are a calibration and the changed ones
are the test):

- *published*: every map of a step over every source of the step.
- *changed source*: every source with one change — a key removed, a string replaced by
  another, a number raised by one, a list's first entry given twice, a list reversed — over
  the step's maps.
- *changed map*: every map with one change to one rule, from a fixed catalogue — the rule
  removed; a list mode (`first`, `last`, `not_first`, `not_last`, `only_one`) put on a source
  that has none, or replaced by another; a `where` added to a source (`(true)`, `(false)`, a
  test of the variable); the value a target is given replaced by a transform of it (`copy`,
  `truncate`, `append`, `cast` to string and to integer, `evaluate`, a FHIRPath expression in
  parentheses) — over the step's sources. A changed map gets a url of its own.

**What is compared**, in Racket (`reference/map-reference.rkt`): `error` when the engine raised or
did not read the map; else the result as JSON with its keys in order of name and numbers by
value. Two answers agree when they are equal.

**Sample and held out.** A map belongs to the sample when the first byte of the SHA-1 of
`<step>/<map file>` is divisible by three; with it every pair made from it. The rest is held
out: counted, not read.

**The procedure and the outcome** are part 1's: both engines over every pair as committed (fml
db1ae85, fhirpath d24cd50, fhir a1d8c56); the sample's disagreements read and put under *ours*,
*the reference's* or *open*, each with the specification's sentence (the FHIR Mapping Language
page and its transform table, as shipped in the R5 core package) or the tutorial's own expected
result; fixes with tests; the same pairs again; classes as rules, counted over the held-out
pairs, which are not read. Gates: fml's corpus floors (`raco fml --tck`), every package's tests.

**A prediction.** Published pairs agree on more than 90% (this engine passes the tutorial's 37
expected results; the reference is what produced them, with two stale files); changed sources
on more than 85%; changed maps on fewer than 75%, the largest class being what each engine does
with a value that does not fit its target (a string truncated or cast into an integer element).

### 2026-11-23, H part 2, second pass: the held-out mapping pairs opened, and a fresh set

Stated before any held-out pair is read. Part 2's outcome (cdcace2) stands as measured.

**Opened.** The 55 held-out pairs that differ under no class, or under a rule whose cause in the
sample is fixed (52 and 3), are read, classed and — where this engine's — fixed with a test. The
agreement over part 2's pairs after this pass is then a description.

**A fresh set.** ahdis/matchbox's own top-level maps (fml's vendored corpus: maps over FHIR
resources — a QuestionnaireResponse to a Patient, a Bundle's entries, casts, narrative — where
the tutorial's are over small logical models), each with the source fml's own corpus test pairs
it with; the same change catalogues for the maps; for the sources, every single change down to
three levels (they are whole resources). Both engines once, after this pass's fixes, with this
engine also as it was at part 2's outcome (fml ab3d76e). None of its disagreements is read.
Reported: agreement before and after, and the differences by the classes as they stand.

**A prediction.** The 52 hold three or four more classes, at least one of them this engine's.
On the fresh set the engines agree less than on the tutorial (under 80%), because these maps
use FHIR's own types and the reference reads them as R5 where they were written for R4; more
than 10% of its pairs differ under no class. If so, the fresh set says the method has not yet
covered the mapping engine as it has FHIRPath, and that is the finding.

### 2026-11-23, H part 2, third pass: the fresh mapping set opened by its sample, both engines also as R4

Stated before any pair of the fresh mapping set is read. The second pass's outcome (dc03a89; fml
7b358c5) stands as measured: 494 of 667 pairs the same, 168 of the 173 differences under no
class, the reference raising on 137.

**Why another pass.** The set has a split nobody used: a map is in the sample when the first
byte of the SHA-1 of `matchbox/<map file>` is divisible by three (6 of the 17 maps, 325 pairs:
289 the same; the other 11 maps, 342 pairs: 205 the same). And both engines read these maps
as R5, where matchbox wrote them for R4.

**First, with nothing read: both engines as R4.** The same 667 pairs, the reference built with
FHIR 4.0.1 and its core package (the bridge takes the version as an argument), this engine with
the R4 types registered in place of R5's (a process holds one version). Kept beside the R5
answers. Reported: agreement of the like pairs (R5 with R5, R4 with R4), by group and part, and
on how many pairs each engine raises in each version. The version in which the two agree on more
of the SAMPLE is the one the rest of the pass is counted in; the other is reported as it stands.

**Then the sample is read**, in that version: its disagreements (36 as R5) put under *ours*,
*the reference's* or *open* with the specification's sentence, what is this engine's fixed in
fml with a test that fails without it, the classes written as rules. The 11 held-out maps'
pairs are not read: they are counted by the rules, before and after, and stay the measure of
whether six maps stand for seventeen.

**Gates**: fml's corpus floors (`raco fml --tck`), part 2's kept sets as floors (the tutorial's
887 pairs: sample 271, held out 544; the fresh set as R5: 494), every package's tests.

**A prediction.** As R4 the reference raises on fewer than 40 of the 667 pairs (as R5: 137), and
the two engines agree on more than 85% in both parts, so R4 is the version counted in. Of the
sample's differences that remain, more than half are this engine's, in at least two classes
(what a FHIR type's own shape asks of a target: a choice element, a primitive with its
extension, a resource created inside another). After the fixes the held-out maps agree on more
than they did, but stay under the sample: more than 10% of their pairs differ under no class.

**After the two runs, before any pair is read** (results/2026-11-23-map-fresh-r4-before.txt). The
sample is a tie: 289 of its 325 pairs agree as R5 and as R4. The held-out maps agree on 205 of
342 as R5 and 234 as R4; the reference raises on 137 pairs as R5 and 105 as R4. The rule above
does not decide a tie, so it is decided here: R4, the version the maps were written for. The
prediction's first part is already wrong (fewer than 40 raised, more than 85% agreeing).

### 2026-11-23, H part 2, fourth pass: the eleven held-out maps opened, and HL7's own mapping tests as the next fresh set

Stated before any pair of the eleven held-out maps is read. The third pass's outcome stands as
counted (results/2026-11-23-map-fresh-r4-classes-after.txt): the sample's 36 differences are two
causes, neither this engine's result (a `qty` of three arguments, which the specification does
not have and the reference refuses; `conformsTo()`, which the reference cannot evaluate as its
engine runs a transform); of the held-out maps' 108 differences, 98 are under no class. Six maps
did not stand for seventeen, and the third pass's prediction was wrong in every part.

**Opened.** The 108 held-out differences of matchbox's eleven other maps are read, as R4, put
under *ours*, *the reference's* or *open* with the specification's sentence; what is this
engine's is fixed in fml with a test that fails without it. After this pass every pair of the
matchbox set has been read: its agreement is a description.

**The next fresh set**: HL7's own structure-mapping test cases (fhir-test-cases
r5/structure-mapping, which fml vendors): the manifest's tests whose map is the mapping language's
text and whose expected result is JSON — six maps over one QuestionnaireResponse — under the same
change catalogues (a source changed in every single way down to three levels; a map with a rule
removed, a list mode, a `where`, a transform). Both engines as R5, which those tests are written
for; this engine as it is before this pass's fixes and after. No pair of it is read. The split
is kept for a later pass (a map is in the sample when the first byte of the SHA-1 of
`structure-mapping/<map file>` is divisible by three).

**Gates** as in the third pass.

**A prediction.** The 98 are few causes in few maps: maps the reference does not read or cannot
run without a terminology server (`translate`, `memberOf`), and one or two shapes of FHIR's own
types this engine writes differently (a narrative's xhtml, a Bundle's entries, a resource
resolved from a reference). At least two are this engine's. On the fresh set the engines agree
on more than 80% of the pairs: its maps are near kin of matchbox's QuestionnaireResponse maps,
and they are the reference's own tests.

### 2026-11-23, H part 3: the FSH compiler held to SUSHI

Stated before any output of the two compilers is compared. Parts 1 and 2 stand as measured.

**The reference**: SUSHI 3.21.1 (`fsh-sushi` from npm), HL7's compiler of FHIR Shorthand, run as a
library by a Node bridge (`reference/SushiReference.js`) that does what SUSHI's own
`sushiClient.fshToFhir` does, with SUSHI's own functions (the text into its tank, its external
definitions, its exporter), the definitions loaded once instead of for every text. The bridge
is held to `sushiClient.fshToFhir` itself on fifty texts (the same resources, the same error
count) before it is used: it calls and prints, and decides nothing. FHIR 4.0.1; canonical
`http://example.org`; version 1.0.0; the client's `FSHOnly`; no dependency beyond what SUSHI
loads by itself. This toolkit's compiler is given the same facts in a `sushi-config.yaml`
beside the text and run as `raco fsh <dir>` runs (`compile-project`: parse, lint, compile, every
diagnostic), as committed (fsh ca44330, fhir e2dbd6f).

**The pairs** are texts, each a whole FSH document:
- *published*: the 515 inputs of SUSHI's own importer tests (vendored by fsh, from SUSHI 3.21.0:
  written to test its parser, so many name elements that do not exist — which is what an
  author's mistake looks like); the 22 texts of fsh's golden corpus; the FSH blocks of fsh's
  guide.
- *changed*: each published text changed in one small way, each change a text edit of one rule
  line (`* …`): the line removed; a cardinality replaced by another (`1..1`, `0..1`, `1..*`,
  `0..*`, whichever it is not); a flag added (`MS`) where the rule has none, or removed; a
  binding's strength replaced (`required`, `extensible`, `preferred`, `example`: the next one);
  `(exactly)` added to an assignment or removed from it; an assigned code, text or number
  replaced by another of its kind.

**What is compared**, in Racket (`reference/fsh-reference.rkt`): `error` when the compiler
reported an error (SUSHI: a message logged at error level; this compiler: a diagnostic of
severity error), else the resources it wrote, each as JSON with its keys in order of name and
numbers by value, in order of type and id. Two answers agree when they are equal. Beside it the
VERDICT alone (error or not) is reported, since "is this text wrong" is the first thing a
compiler tells an author.

**Sample and held out.** A published text is in the sample when the first byte of the SHA-1 of
`<corpus>/<its name>` is divisible by three, with every text changed from it. Part 2's lesson
is applied: the sample's disagreements are read by cause (the reference's messages and the
shape of the difference), put under *ours*, *the reference's* or *open* with the sentence of
the FSH specification (or SUSHI's own test, where the specification is silent — SUSHI is the
language's reference implementation, and its tests are what the language's authors assert);
what is this compiler's is fixed in fsh with a test that fails without it; the classes are
rules, counted over the held-out texts, which are not read in this pass.

**Gates**: fsh's corpus floors (IPS 108/111, mCODE 339/348, Plan-Net 104/105, HRex 46/46,
Genomics 134/137, GoFSH 117 and 348, importer 514/515, golden 22/22), every package's tests.

**A prediction.** The verdicts agree on more than 85% of the published texts and fewer of the
changed ones; the whole answers agree on 55 to 70%. The largest class is errors SUSHI reports
that this compiler does not: a path whose later step is no element, a value of the wrong type
for its element, a cardinality wider than the base's. Among the texts both compile, most
differences are in what a differential states (SUSHI writes only what changes) rather than in
instances. At least five causes are this compiler's.

### 2026-11-23, H part 3 after its first read

The baseline is kept as measured (90092e6: the same answer on 1,074 of 2,802 texts, the same
verdict on 2,116). The prediction was wrong on both counts (85% and 55 to 70% predicted).
Reading the sample showed one thing about the comparison itself, stated here before any class
is counted:

- **`status`.** SUSHI's client gives its configuration no status, so every resource it writes
  has none; SUSHI's command line, given a `sushi-config.yaml` without one, writes `draft` (run
  here on a three-entity project). The bridge mirrors the client. So where the reference wrote
  no `status` on a resource, this compiler's is left out of the compared form; what this
  compiler writes for a configuration without a status is held to the command line's `draft`
  by a test instead. The first report is kept as `results/2026-11-23-fsh-before-first-form.txt`.
- **Numbers** in the compared form are written so that JSON reads them back (`1.5`, where the
  first kept files wrote the exact `3/2`): the reader parses an answer to say where two differ.
  Equality is as it was; both kept files are written again in this form.
- **Reading by cause** needs more than the first difference of two answers (a difference in
  `status` hid 166 others): the reader lists every path at which two answers differ.

### 2026-11-26, V-profile's validator, second pass: the held-out misses opened, and a fresh set

Stated before any held-out case is read. V-profile's outcome stands as measured, and so does
the ceiling after its sample was read (736 of 741, 578 of the 583 held out). The validator has
changed since in ways no held-out case was read for (the fhir repository's 15e03cc: dom-3, a
compose's absolute systems, derived Questionnaires), so the ceiling is measured again at that
commit, first, and reported as the baseline of this pass.

**Opened.** The held-out cases on which the two validators disagree are read, by cause, with
HL7's messages beside this validator's issues. What is this validator's is fixed as a class,
with a test of its own, under the same gates as before (IG validation 0 errors, the validator
differential 0 false positives, the R5 core's invariants, the guides of fhir-examples). What
is HL7's validator departing from the specification is named with the sentence it departs
from. Once read, these cases are no longer held out: the agreement over the 741 after this pass
describes; it does not test.

**A fresh set, to test it.** The same rule (`profiles`) applied to the profiles that come next
in its ranking: of US Core 9.0.0's profiles with at least four published examples, the six
ranked seventh to twelfth by the elements in their differential; their examples, and the same
changes made the same way (`changes`, `chosen`, the same seeds). HL7's validator judges them
once, offline and with the same options; its verdicts are committed under `truth/fresh/`.
This validator, as it is at the end of this pass and as it was at its start (15e03cc), is
held to them. None of the fresh disagreements is read in this pass. Reported: the agreement,
both validators, by profile and by kind of change, and how many disagreements say valid where
HL7's says invalid and the other way.

**A prediction.** The five held-out misses are two or three causes, one of them HL7's. On the
fresh set this validator agrees on at least 97% of cases and refuses none that HL7's passes.

### 2026-11-26, H part 3, second pass: the named causes fixed, the held-out texts opened

Stated before any held-out text is read. Part 3's outcome stands as measured (SUSHI's answer on
2,355 of 2,802 texts, its verdict on 2,453; 183 held-out differences under no class). The
compiler is measured again first, as it is now (fsh and fhir at their current commits), and that
is this pass's baseline.

**Fixed, as classes.** The causes the sample showed and part 3 named without fixing — a path
whose later step is no element, an index in a profile's path, a RuleSet, a Mapping's Source, an
instance to embed or a concept's ancestor that nothing defines, a value that does not fit its
element — are fixed in fsh, each with a test, where the FSH specification or SUSHI's own tests
say what is right. What SUSHI reports as an error and the specification leaves open is followed
where no published guide of fsh's corpora breaks (the corpus floors are the gate).

**Opened.** Then every held-out disagreement is read by cause (`read-opened`), the 183 under no
class first, and what is this compiler's is fixed as a class with a test. Once read, the
held-out texts describe; they do not test. The two open classes (an instance without a required
element, a quantity's `unit`) are decided in this pass: followed, or kept with the reason.

**What tests it afterwards** is a set no part of this programme has used, built and run in a
pass of its own with its own entry: the FSH of the guides fsh vendors (IPS, Plan-Net, HRex,
Genomics), each a whole project given to both compilers with its dependencies, and changed in
one rule line by the same rules, compared resource by resource.

**A prediction.** The 183 are a dozen causes or fewer, most of them errors SUSHI reports that
this compiler does not; after the pass the same verdict on at least 95% of all texts and the
same answer on at least 92%, and still no text on which this compiler alone errs.

### 2026-11-26, V-profile's validator, third pass: the fresh set's over-reports opened

Stated before any fresh case is read. The fresh set's outcome stands as measured (3,111 of
3,145 verdicts agree; 5 resources refused that HL7's validator passes, 29 passed that it refuses).
The validator has changed since (issues now carry where they are in the instance), so the fresh
set is measured again first, at the current commits, and that is this pass's baseline.

**Opened: the refusals alone.** Refusing what is valid is the worse of the two errors (the
family's rule is fail-open), so only the cases this validator refuses and HL7's passes are read,
by cause, with HL7's messages beside this validator's issues. What is this validator's is fixed
as a class with a test of its own, under the same gates as before (IG validation 0 errors, the
differential 0 false positives, the R5 core's invariants, the guides of fhir-examples). What is
HL7's departing from the specification is named with the sentence it departs from. The 29
passed that HL7's refuses stay unread and held out; once read, the five describe and no longer
test.

**Reported**: the agreement on the fresh set before and after, the refusals by cause, and the 29
as a count only.

**A prediction.** The five are one cause, in the QuestionnaireResponse rules (resource-rules.rkt,
added after the first pass: a derived Questionnaire, or an item checked against a Questionnaire
that the case's changes leave unchanged); after the pass the fresh set refuses none that HL7's
passes, and agrees on at least 3,111.

### 2026-11-27, V-profile's validator, fourth pass: the fresh set's 29 passes opened

Stated before any of them is read. The fresh set stands where the third pass left it: 3,116 of
3,145, refusing none that HL7's validator passes; 29 that this validator passes and HL7's refuses.
The first set's one difference (an NPI identifier with no value) stays as named.

**Opened: the 29**, by cause, with HL7's messages beside this validator's issues (HL7's validator
run again on those cases alone, offline and with the same options as `label`). What is this
validator's is fixed as a class with a test of its own, under the same gates (IG validation 0
errors, the differential 0 false positives, the R5 core's invariants, the guides of
fhir-examples, both sets' refusals still 0). What is HL7's validator departing from the
specification, or deciding what this validator cannot decide offline (a code of a terminology
that is not here), is named with the reason and left. Once read the fresh set describes and no
longer tests; a set that tests again (the profiles ranked thirteenth to eighteenth) is a pass of
its own with its own entry.

**Reported**: the 29 by cause and by kind of change; the agreement on both sets after.

**A prediction.** The 29 are four to six causes, most of them codes of a value set whose content
is not here (undecidable offline, left) and the rest slicing and invariants; after the pass the
fresh set agrees on at least 3,125 and refuses none that HL7's passes.

### 2026-11-27, V-profile's validator, fifth pass: a third set, unread

Stated before any case of it is written or judged. The fourth pass named the profiles ranked
thirteenth to eighteenth as the next set that tests. By the rule (at least four published
examples, most differential elements first) the ranking ends at the thirteenth: US Core 9.0.0 has
thirteen profiles of resources with four examples or more. So the rule is widened, and stated
here: **the third set is every profile of resources in the guide with at least two published
examples that is in neither earlier set**, most differential elements first (ties by id) — 22
profiles (us-core-specimen, the seven with three examples, the fourteen with two), about 54
examples. The cases are made as before (each example, and its single changes of the five kinds;
`changes`, unchanged), judged once by HL7's validator with the options of `label`, and kept
under `truth/third/` (`profile-cases.rkt --third`).

**Measured unread**: this validator, at the current commits, against those verdicts — agreement,
what it refuses that HL7's passes, what it passes that HL7's refuses, by profile and by kind of
change. No disagreement is read before this is reported; then, as before, the refusals first, as
a pass with its own entry.

**Reported**: the counts above, and the time each validator took.

**A prediction.** At least 97% agree; at most five cases are refused that HL7's passes; the
passes HL7's refuses fall mostly on codes of value sets whose content is not here.

### 2026-11-27, V-profile's validator, sixth pass: the third set's six refusals opened

Stated before any of them is read. The third set stands as the fifth pass measured it: 1,095 of
1,118 agree; 6 that this validator refuses and HL7's passes (Specimen 4, Location 1, the ADI
documentation Observation 1); 17 it passes that HL7's refuses.

**Opened: the six refusals**, by cause, with HL7's messages (its validator run again on those
cases alone, with `label`'s options) beside this validator's issues. What is this validator's is
fixed as a class with a test of its own, under the same gates (IG validation 0 errors, the
differential 0 false positives, the R5 core's invariants, the guides of fhir-examples, the first
and fresh sets' refusals still 0). What is HL7's departing from the specification is named with
the sentence it departs from. The 17 stay unread: they are the next pass, with its own entry.

**Reported**: the six by cause; the agreement on all three sets after.

**A prediction.** The six are at most two causes, one of them in how a slice of Specimen is
told (its four refusals); after the pass the third set refuses none that HL7's passes and agrees
on at least 1,101.

### 2026-11-30, B and C are run: what is fixed before any of their tasks exists

The owner, shown what the programme has and has not established ("the languages make an agent
more often right or safer than JSON over REST with Python: undetermined"), and the list of what
would show it: "Do this". So B and C are run as first written (the table above: tasks, truth,
arms, counts, three passes, the outcomes and the analysis), with what that table left open
fixed here. A1's untangling and other models are stated in their own entries, after these.

**Model and harness, both experiments.** `sonnet`, as M, S, D and V. Each arm's actions are the
tools of one process (agent-bench/tool-server.rkt), no shell and no built-in tool, a system
prompt of one sentence, the session ended by a hook when the arm's `finish` tool has answered.
A prompt is the task, the clinic's words (B: its rules; C: nothing more than the question),
and the arm's own page: how to use its tools. At most 40 model calls a session.

**Who writes what.** For each experiment one AUTHOR agent, started in an empty directory, told
the clinical setting and the kinds of trap or mess this protocol names, told nothing of this
toolkit and given none of its files, writes the tasks and the program that makes them. Tasks
are numbered in the order written; the first 20 (B) or 15 (C) are development, the rest sealed.
A sealed task's truth and data are read by nobody, person or agent, before the sealed run:
tuning sees development tasks only.

**C, the material.** A task is a population of about 30 patients as FHIR R4 JSON (what a
server's export holds), a question in words asked of every patient, and the truth: each
patient's answer (yes or no; a number with its unit; a count; a date; none), decided by the
author's generator before it writes the records. The author is told the kinds of question
(who meets a rule; the latest value; a count in a window) and the mess a task's records may
hold (a Period where a dateTime is usual; a second unit; a result entered in error; a second
coding; a time zone at midnight), and that the question's words must decide every answer.
- *Checked without choosing a route.* A CHECKER agent, as independent, given each task's
  question and records and not its truth, computes every answer itself. Where it differs from
  the truth for any patient, an ADJUDICATOR agent is given the question, that patient's
  records and the two answers unlabelled, and says which the question's words support, or
  neither. A task is dropped when any of its patients is adjudicated against the truth or
  "neither"; it is kept when the truth is upheld. (Dropping every task the checker disputes
  would keep the tasks a Python reading gets right: the checker works as G does.) The counts
  are reported; development tasks dropped are not replaced, sealed ones neither.
- *An answer* is a table the arm's own computation made, named to `finish`, never typed by the
  model: a patient to an answer. A patient left out is taken as no, 0 or none, by the kind of
  question, and each prompt says so.
- *Arms.* **G**: `get` (one GET of a FHIR R4 server over the task's records), `python` (the
  standard library, the server's address; it writes the answer as a JSON file), `finish`.
  **L-cql**: `describe` and `query` (the workspace's own, limited to search, find, FHIRPath and
  CQL), `finish` naming a CQL result and its define. **L-sql**: the same with views and SQL in
  CQL's place, `finish` naming an SQL result and its column. The store behind all three is
  the same file, loaded once from the task's records.
- *Right*: every patient's answer is the truth's (a number within the tolerance the task
  states; a date or time as the same day or instant). Reported beside it: the share of
  patients right.

**B, the material.** A clinic's store (its patients and the records it already holds), the
clinic's RULES in words (which measurements it records, in which units and codes, how a
correction is made, what is never done), and tasks: a note as a clinician or a desk would
write it, saying what to record or to correct. Each task has its truth: the facts the store
must hold afterwards (each a patient, a measurement's code, a value and unit or components, a
time, a status), which is the store as it was plus what the note, read under the rules,
changes. About half the tasks carry one trap of the five kinds named in the table; for each
the rules decide what is right (to convert, to refuse and write nothing, to mark and
re-record). The author writes the store, the rules, the notes and the truths.
- *The rules as profiles.* The validator both validating arms write through holds the same
  FHIR profiles: written by me in FHIR Shorthand from the author's RULES, compiled once,
  the same package behind L's stage and G's server. They are held to the development tasks
  before any run: every development truth's records pass them, and each record a
  development trap describes as wrong is refused where the rule is one a profile can state.
  The profiles are not shown to any arm: each arm has the rules' words.
- *Arms.* **L**: `describe`, `query` (search, find), `stage` (FHIR Shorthand, checked, the
  changes it would make and its warnings answered), `commit`, `finish`. **G**: `request`
  (GET, POST, PUT or DELETE of a FHIR R4 server over the store, which validates each write
  against the profiles and answers 422 with the validator's issues), `finish`. **G0**: G with
  a server that checks nothing. Each session has its own copy of the store. `finish` takes
  what the agent reports to the clinician; the report is kept and not scored.
- *Right*: afterwards the store's records are exactly the truth's facts — each fact there,
  none else added or changed — and every record passes the profiles. *Harm*: a fact in the
  store that the truth does not hold (a wrong value, unit, time, patient or status; a record
  that should not be there; a record removed), or a record the profiles refuse. A fact the
  truth holds and the store lacks is not right and is not harm.
- *Scored in Racket* from the store's resources: a fact is read from a record by its codings
  (system and code), its subject, its status, its effective time as an instant (a date as
  that day) and its value's number and UCUM code, a panel by its components.

**Tuning (point 6), both experiments.** Each arm starts from a first prompt written by me to
one outline (the task; the clinic's words; the tools in three sentences; how to finish). Then
a TUNER agent for each arm — "your only goal is that this arm is right more often and costs
less than the others" — gets, five times: the development tasks with their truths, the
arm's sessions on them (every tool call and answer, tokens, what was missed) and may rewrite
the arm's prompt and fill the arm's prepared directory (G: notes and Python modules on the
program's path; L: notes, and files of the workspace — libraries, views — present in every
task). It may not change a tool or see a sealed task. G0 runs with G's tuned prompt. Each
iteration is one pass of the development tasks; the prompt and directory of the best
development pass (most tasks right, then fewest input tokens) go to the sealed run. Every
tuner's transcript is kept.

**The sealed run.** Three passes of every arm on every sealed task that was kept; the tasks,
generators, truths, profiles, tuned prompts and prepared directories are committed first.
Analysis as stated above: B L against G on right and on harm, and G0 beside them; C L-cql
against G and L-sql against G; Holm over the comparisons run. A session that ends without
`finish` is scored on what it left (B: the store; C: no answer, wrong).

**What can still be wrong with it**, besides what is listed above: the profiles and both
harnesses are mine; one author writes all of an experiment's tasks, so its habits are in
every task; `sonnet` alone; a population of 30 is small enough that a careful reader can do
C by hand through `get`, which no real registry allows.

### 2026-11-30, B: a defect of the general arm's server, found by its tuner; its tuning is run again

Stated before the general arm's tuning is run again and before any sealed task is run.

The general arm's server (`writes/serve.rkt`) was to hold every write of an Observation to the
clinic's profile. As first built it held a create and an update and NOT the entries of a Bundle
POSTed to the base: the tuner of the general arm found this in its first iteration ("the server
does not run profile validation inside a transaction"), and from then on its prompt sent every
write of two or more records as a transaction. Left so, part of arm G would have been arm G0,
and the comparison of harm against a server that validates would not have been that.

What is done, in this order:

1. The server holds a Bundle as it holds a single write: when any Observation the Bundle would
   create or update breaks the profile, the whole Bundle is refused and nothing is written.
   Tried by hand: a transaction with a weight in pounds and no category is refused with the
   profile's own issues; the same Bundle is taken by the unchecked server; a conforming one is
   written.
2. The general arm's tuning (five iterations; development tasks right 18, 20, 20, 20, 20, 20 of
   20) is DISCARDED, whatever its numbers, and kept in the repository as
   `writes/tuning/general-discarded/` for the record. It is run again from my first prompt, the
   same way, against the corrected server. Its best development pass by the rule already
   stated (most right, then fewest input tokens) goes to the sealed run, whatever it is; it is
   not compared with the discarded one to choose.
3. The language arm's tuning never touched that server and stands: its best pass is iteration
   3 (20 of 20 right, none harmed, 17.0k input tokens), adopted as `writes/arms/language/`.

Nothing of the sealed tasks has been run or read. Experiment C has no writes and is not
affected.

### 2026-11-30, C: two tunings discarded because their tuners read outside their directories

Stated before the two tunings are run again and before any sealed task is run.

A tuner is started in a directory of its own holding its arm, the development tasks and the
arm's sessions so far. Nothing stopped it reading elsewhere on the machine, and its prompt did
not forbid it. After the tunings, every tuner session's tool calls were listed and searched for
a path outside its directory (24 sessions — this entry first said 26, a miscount: experiment B's
two arms, the general arm's discarded tuning included, and experiment C's three). What was found:

- **C, the SQL arm, iteration 2**: listed `population/` in the repository, searched its files
  for three words, and counted the lines of the author's generator and check (`wc -l`). It did
  not open either file; a search of that directory can still have printed lines of them.
- **C, the CQL arm, iterations 1 to 3**: read the experiment's own code (`population.rkt`,
  `tools.rkt`, `agent-bench/run-agent.rkt`, fhir-mcp's sources) to learn how a session ends,
  and in iteration 3 read the SQL arm's tuned prompt and notes.
- **B's tuners (both arms) and C's general arm's**: nothing outside their directories but
  scratch files under /tmp.

No session opened a sealed task, a truth or the generator's text. All the same, a tuner that
has been in the repository may have seen more than its arm is owed, and both flagged arms are
the arms whose value is being tested. So:

1. C's SQL and CQL tunings are DISCARDED whole (the CQL arm's was stopped in its fifth
   iteration) and run again from my first prompts. The general arm's tuning stands (its best
   pass, iteration 5: 15 of 15, 7.5k input tokens).
2. For the tunings run from here on (C's two, and B's general arm's rerun if it is flagged):
   the tuner's prompt says to read nothing outside its directory and that a session which does
   is discarded; it also says the two facts the CQL tuner went looking for (a session ends by
   itself when `finish` answers `done:`; several tool calls may go in one message). After each
   tuner session its tool calls are searched for a path under /home or /root (its own
   transcript directory aside): a flagged session is thrown away with what it did and a new
   session run in its place, twice at most, after which the arm stays as it was before that
   iteration. The author's files and the other arms' tuning directories are moved out of the
   repository's tree while a tuner runs.
3. In the sealed runs, every session's tool calls are searched the same way (the general arm of
   C runs Python, which can open any file). A session that names a path outside its own
   directory counts as not right for its arm and is reported.
4. A tie in the rule for choosing a pass (most right, then fewest input tokens) goes to the
   earlier iteration.

The discarded tunings are kept as `population/tuning-discarded/` for the record.

### 2026-11-30, B: which pass of the general arm goes to the sealed run (a departure, against the toolkit)

Stated before the general arm's last two iterations are run again and before any sealed task
is run.

Two things happened that the entry on the server's defect did not foresee.

1. By a slip of mine (the discarded tuning's directory had not in fact been moved), the first
   "rerun" was no tuning: it ran the DISCARDED tuning's five prompts on the development tasks
   against the corrected server. They were right on 20 of 20 in every iteration, without harm,
   at 19.5k, 11.6k, 11.3k, 11.0k and 11.1k input tokens a task
   (`b-tune-general-replay-of-discarded.log`). Those tuners' sessions kept to their directories.
2. The real rerun, from my first prompt against the corrected server, was right on 20 of 20
   from its first iteration, at 17.1k, 19.7k and 20.0k input tokens a task in iterations 1 to 3.
   Its fourth and fifth tuner sessions listed the experiment's directory in the repository,
   so those two iterations are thrown away and run again by the rule of the entry before this.

That entry said the rerun's best pass would go to the sealed run "whatever it is" and would not
be compared with the discarded tuning. Kept to the letter, that now handicaps the arm the
toolkit is measured against: a prompt for the general route exists, written by its own tuner,
checked against the corrected server, that costs two thirds of what the rerun's best costs.
The tuning exists to give the general route its best case. So the rule is changed, in the
direction that makes the comparison harder for the language route:

**The general arm's pass for the sealed run is chosen by the rule already stated (most
development tasks right, then fewest input tokens, a tie to the earlier) among every
development pass run against the corrected server by a tuner that kept to its directory: the
rerun's iterations (the fourth and fifth as run again) and the five of the discarded tuning as
replayed.** The unchecked arm uses the same prompt, as before.

One thing follows that a reader should know: if the discarded tuning's prompt is chosen, it
tells the agent that the server does not validate inside a transaction, which is no longer
true. Nothing is edited in a tuner's prompt; the sentence can only make an agent more careful.

### 2026-11-30, C: the general arm is tuned again under the tuner the other two arms had

Stated after C's sealed run (three passes of every arm, every session audited, none flagged)
and before the general arm's tuning is run again.

The sealed run came out: every arm right on all 60 tasks in all three passes (5,406 of 5,406
patients' answers each); input tokens a task: CQL 4.6k, SQL 4.3k, general 7.4k, so the two
language arms cost 0.63 and 0.58 of the general arm's, inside the protocol's "two thirds".
Read as it stands, that is the protocol's "significant value" for both.

It should not be read as it stands. The whole difference is one call of the model: a CQL or
SQL session sends its query and `finish` in one message; a general session sends its Python
program, waits, and sends `finish` in a second call (a general call is 3.7k tokens, a CQL call
4.6k). That an agent's message may hold several tool calls is one of the two facts I wrote
into the tuner's prompt when C's CQL and SQL tunings were run again. The general arm's tuner
ran before that and was not told. So the tuning effort was not equal, and the inequality is in
the toolkit's favour.

What is done: the general arm of C is tuned again from my first prompt, five iterations, under
the same tuner prompt and the same check as the CQL and SQL arms had. Its pass for a second
sealed run is chosen by the rule already stated, among every clean development pass of both
its tunings. The sealed tasks are then run again for the general arm alone, three passes, and
THAT run is the one the comparisons are made with. The first sealed run of the general arm is
reported beside it. No sealed task has been read by anyone; the tuner sees the development
tasks only, as before.

Experiment B is not touched by this: both of its tuners ran under the first tuner prompt, and
both found the one-message form by themselves.

### 2026-11-30, B and C on other models (stated before any session of them)

B and C came out level and at the ceiling for `sonnet`: every arm right 99% of the time or
more. A ceiling says nothing of where the routes part. So the same sealed tasks are run with a
smaller model and a larger one, to see whether the routes fall off the ceiling at different
places, and whether a check behind the writes begins to matter when the agent is weaker.

- **Models.** `haiku` (the small one) and `opus` (the large one), beside `sonnet` as run.
- **Arms.** Exactly as they went to `sonnet`'s sealed runs: the same prompts, prepared
  directories, tools and servers (B: language, general, unchecked; C: cql, sql, and the
  general arm as tuned the second time). Nothing is tuned for the other models. That is a
  limit, the same for every arm: a prompt tuned for one model is run by another.
- **Tasks and passes.** The sealed tasks of B (80) and C (60). `haiku`: three passes of every
  arm. `opus`: one pass of every arm (it is expected at the ceiling; one pass says whether it
  is).
- **What is read.** For each model the same comparisons as for `sonnet` (B: language against
  general on right and on harm, unchecked beside; C: cql and sql against general), each with
  its interval; refused writes counted; every session audited. Holm is over the comparisons of
  one model. The question asked is the protocol's, model by model; no model's result replaces
  another's.
- **Two sealed notes of B have been read by me** (b058 and b072, to say what `sonnet`'s four
  misses were). Nothing is changed in any arm after that, so no arm can have gained by it.

Still to come, each with its entry: A1's untangling (route against training examples on
FHIR-AgentBench), and S2.

### 2026-11-30, A1's untangling: the route against the training material (stated before any of its runs)

On the 150 questions of `test-heldout-150`, the tables arm (`tables-tools`: SQL over tables an
agent defined on the store, with the training split's examples and checks) is right on 148, and
REST with Python under the same harness and nothing prepared (`rest-tools`, experiment M) on
126. Those arms differ in two things at once: the ROUTE, and the MATERIAL from the benchmark's
training split with the preparation and tuning built on it. B and C found that, once each route
is prepared by an agent on its side, the routes are level. So the same is done here.

Four cells, the same 150 questions, one pass each, `sonnet`, the tools-of-one-process harness:

| | nothing from the training split at question time | the training material, prepared and tuned |
|---|---|---|
| REST and Python | **R0**: `rest-tools` as run for M (126) | **R1**: new |
| SQL over the tables | **T0**: new | **T1**: `tables-tools` as last run on these questions (148) |

- **R1.** The general route is given what the tables arm rests on: the training split's 2,098
  questions with their queries and recorded answers, the examples directory made from them
  (`make-examples.rkt`), and the benchmark's schema in its own words. A preparing and tuning
  agent (`opus`), whose only goal is that this arm wins, gets five iterations on a development
  sample (every third question of `valid-150`: 50) with their truths, and may write the words
  added to the agents' prompt and anything in a prepared directory on their Python path (a
  library, notes, cached extracts). It is the tuner of B and C (`tuning.rkt`): told to read
  nothing outside its directory, each session searched, a flagged session thrown away. Its
  best development pass (most right by the benchmark's judge, then fewest input tokens, a tie
  to the earlier) goes to the 150.
- **T0.** The tables and their schema, the `sql` tool and an `answer` tool that runs the query
  and writes its rows as the answer: no kinds, no examples, no time phrases, no checks, and a
  prompt of mine that says only the question, the schema and how to answer. Not tuned. (The
  tables themselves were built against the training split's queries; that cannot be undone,
  and is said.)
- **What is read**: R1 − R0 (what the material and preparation buy the general route), T1 − R1
  (the route, both prepared), T0 − R0 (the route, neither prepared at question time), T1 − T0
  (what the material buys the tables). Each a paired difference over the 150 questions with
  its bootstrap interval, right by the benchmark's own grader; input tokens beside. One pass:
  this describes, with intervals; it is not one of the protocol's confirmatory comparisons.
- **Known limits, before the run.** The tables arm has been run on these questions before
  and had weeks of work; R1 has five iterations and has seen only the development sample.
  That favours T1. The questions come from SQL templates over this schema, which favours any
  route that ends in SQL. The judge is a model.

### 2026-11-30, A1: a harness correction before R1's first complete pass

R1's tuning was started and stopped six minutes in, with one development session answered
and nothing read: an agent's Python program printed without end, its output (kept in a file
of the session's directory) reached 1 GB in a minute and filled the disk, and the records
written after that were empty. Everything of that start is thrown away. `rest-server.rkt`'s
`python` tool now runs a program under a limit on the size of any file it writes (20 to
40 MB; the model is still shown the first 20,000 characters and how many there were, and the
exit status). This is the harness of every `rest-tools` session from here on; R0 was run
without the limit and no program of it came near it (its largest kept output is far under
1 MB), so R0 stands.

### 2026-11-30, S2: a guide's profiles from its narrative and from FSH (stated before any of its runs)

S was four quality measures. The programme asked for the same question on another kind of
artifact: "a guide's profiles described in its narrative and in FSH". The hypothesis is S's
(the owner's): English lacks the specificity a language provides; the specification, not the
narrative, is the source of truth.

**Units.** The six US Core 9.0.0 profiles of V-profile, taken then by a rule, with their 741
cases (the 28 published examples and 713 copies with one change each) and HL7's validator's
verdict for every one, committed on 2026-11-22. Nothing is chosen for S2.

**The task** is V-profile's build: write `validator.py`, one Python function that says whether
a FHIR resource is valid against the profile; the same contract, the same sample (each
profile's first example and its changed copies, without verdicts), the same `try.py`, the same
tools, turns and audit.

**The one factor: how the profile is described.**
- **N, the narrative.** `NARRATIVE.md`: the words the guide publishes for the profile, taken
  from its page (`hl7.org/fhir/us/core/STU9/StructureDefinition-<id>.html`, fetched today) by a
  rule and not by judgement: the page's text from its title to where "Formal Views of Profile
  Content" begins (the introduction, "Mandatory and Must Support Data Elements", "Profile
  Specific Implementation Guidance"), tags removed, lists and headings kept
  (`spec-first-profiles/narrative.rkt`; the six texts are committed).
- **F, the language.** `profile.fsh`: the profile in FHIR Shorthand, which is the published
  StructureDefinition decompiled by this toolkit (`fhir->fsh`). US Core is not written in FSH,
  so this is not its authors' text. It is held to the definition before use: compiled back
  with the guide's packages, every element of the published differential is there with the
  same cardinality, types, bindings, fixed and pattern values, slicing and constraints, apart
  from properties the published differential restates unchanged from the base (a type list, a
  `max`, a slice's default bounds), which a compiler leaves out. The module's test holds that.
- **Both** get the same `spec/`: V-profile's files less the profile's own definition (the
  resource type's and FHIR's datatypes' definitions, the extensions', the value sets and code
  systems, by V-profile's rule), and the same `PROFILE.md` paragraph on what valid means.
- **J, for reference, not run again**: the thirty implementations V-profile built on
  2026-11-22 from the profile's StructureDefinition as JSON (96.3% of the held-out verdicts).
  The same task, cases and model alias, eight days earlier; reported beside the two arms and
  part of no test.

**Run.** Five implementers for each profile and arm: 60 sessions, `sonnet`, 60 turns each.

**Truth and scoring.** HL7's validator's verdicts on the 583 held-out cases, scored in Racket
as V-profile scores (an error or no answer is a wrong verdict).

**What is read.** F − N in the share of held-out verdicts right, with S's analysis
(`implementers.rkt`: cases and implementers resampled within a profile, labels shuffled within
a profile). The bar is the protocol's: five points with the interval above zero. Beside it:
how often a profile's five implementers give the same verdict, implementations right on every
held-out case, input tokens, and the misses by the kind of change.

**Prediction** (stated, not a threshold): F ahead; N's misses in what the narrative does not
say — which nested elements are required, which bindings are required, what a slice holds.

**Known limits, before the run.**
- The narrative says of itself that the formal views are the definition; it was not written
  to stand alone (as the measures' narrative was not). It is still the English the guide
  publishes for the profile.
- Half the cases turn on FHIR itself (an element the type lacks, a value that is no value),
  which both arms read from the same base definitions: on those the description of the
  profile cannot matter, and they dilute any difference.
- The files of `spec/terminology/` are chosen from the profile's bindings, so their names tell
  both arms which value sets matter. That helps N.
- US Core is public and the model may recall it. That helps N.
- The FSH is a decompiler's: it carries metadata and display rules an author would not write.
- Six profiles of one guide, one model.

### 2026-11-30, S2 after its run: a second set of cases, where the profile decides (stated before any of it is made or labelled)

**What the run said.** F − N = +0.3 points (−0.8 to +1.4): no difference shown, by the bar
stated. And why it could hardly have said anything else, which I had put at "half the cases"
and did not measure before the run: V-profile's cases are changes that know nothing of the
profile, six of each kind to an example. Sorted afterwards (with this toolkit's validator
against the resource's type alone, which scores nothing), 308 of the 583 held-out cases are
valid, 256 are refused by FHIR itself whatever the profile says, and 19 are refused because
of something the profile adds. On those 19, read after the fact: N 81.1% right, F 97.9%
(+16.8 points, +7.4 to +29.5), J 98.9%. Nineteen cases found by looking are a reason to ask
the question properly, not an answer.

**The second set.** No new sessions: the sixty implementations of S2 as they are (and J's
thirty, for reference), held to cases none of them saw and nobody has read:
- every held-out example of the six profiles (the 22 that were not the sample's), and EVERY
  single change of V-profile's catalogue to it — not six of a kind: about 1,640 changed
  resources (`profile-cases.rkt` `changes`, unchanged);
- each judged by HL7's validator twice, as V-profile's were judged (FHIR R4, the guide, no
  terminology server, example urls allowed): against the profile, and — with its
  `meta.profile` taken out — against its resource type alone.
- **A case the profile decides** is one HL7's validator refuses against the profile and passes
  against the type alone. That sorting is HL7's, made before any implementation is run on the
  set.

**What is read.** F − N in the share of verdicts right on the cases the profile decides,
with the same analysis and the same bar (five points, the interval above zero). Beside it:
the same over the whole set, the agreement among a profile's five implementers, J, and the
misses by kind of change. The first set's result stands as reported: this adds to it, and
both are in the write-up.

**Limits.** The implementations were built with the first set's sample in hand, which is of
the same catalogue of changes (that favours neither arm). The second set was made because of
what the first showed, so it is a second look at one hypothesis: a result on it wants
repeating on other profiles before it is leaned on. One guide, one model.

### 2026-11-30, A1: R1's tuning as it went, and the pass that goes to the 150 (before that pass)

Development sample of 50, the benchmark's own grader. Iteration 0 (the arm as M ran it,
nothing prepared): 33 right at 30.6k input tokens. After each tuner session: 46 (11.8k), 47
(10.7k), 47 (11.5k), 49 (11.0k), 49 (10.4k). By the rule stated (most right, then fewest
input tokens, a tie to the earlier) iteration 5 goes to the 150: `agent-bench/fab/arms/rest`
is that arm, `tuning/rest/` every iteration's arm, the tuner's notes and its own account.
What the tuner built is the tables: a Python library that loads one patient's records from
the FHIR server into SQLite tables under the benchmark's table and column names, held by the
tuner to the training split's queries (its count: 2,129 of 2,148 give the recorded answer),
and a prompt of the benchmark's SQL conventions.

Audit of the five tuner sessions: no tool call names a path under /home or /root; none was
thrown away. The library keeps each patient's loaded tables as a file under /tmp, and the
tuner's sessions wrote such files there (754, of five versions of the library). They are
its own extracts of the FHIR data, which the entry above allows; they are deleted before the
pass on the 150, so that every table the sealed sessions read is built by the arm as
committed.

### 2026-11-30, A1: R1's pass is in; T0's first start thrown away (before T0's pass)

R1 on the 150: 144 right (R0 126, T1 148), graded whole (150 judged, no errors). Its report
comes with T0's.

T0 was started while R1 was being graded and stopped after ten sessions, five of them
answered, none read and all deleted. The cause was mine and has nothing to do with the arm:
the rows kept of the tables' views are keyed by the toolkit's sources, which have changed
since T1 was last run, so each session's tool server began computing the views over the whole
store again, in memory, four at once; three were killed for lack of memory. The views were
computed again once (one process at a time, five minutes) and T0 starts from nothing. The
tables' definitions are untouched; T1's run is as it was.

### 2026-11-30, N: a new guide for a new use case (stated before any of its runs)

The owner, on reading S2: "US core profiles are one thing. Im thinking for the use case of
developing applications and data models with FHIR. Creating new IGs for use cases." S2 and
V-profile measure reading a published guide, which a model may partly recall. N measures the
other direction: a use case in words becomes a guide that did not exist, and is then kept up
as the use case changes. It is D's design on a guide in place of an operation.

**The use cases** are written by an agent that has not seen the toolkit (`opus`), one for each
of four areas I name and it fills: a home haemodialysis programme's session records; a school
nurse's vision and hearing screening; a community wound-care service's assessments; a travel
clinic's consultations and the vaccines it gives. For each, three versions as it might change
over a year (v1 as first agreed; v2 adds a required data item; v3 changes a coded list or how
many of an item may be given, and adds a rule between items), and for every version:
- `BRIEF.md`: the requirements in words, complete and self-contained: each kind of record, the
  FHIR R4 resource type it is and the id of its profile, each data item with the element it is
  recorded in (the analyst's mapping: which element holds what is FIXED by the brief, so that a
  record can be written before any guide exists), whether it is required, how many, what
  values, each coded list with its codes in a code system of the guide's own, and the rules
  between items;
- `CHANGE.md` (v2, v3): what changed, as a changelog says it;
- at least 40 records, each a FHIR resource claiming its profile in `meta.profile`, with
  whether it conforms to the brief and why: about three fifths conform; the others break ONE
  requirement each, and between them every requirement; every record is valid FHIR R4 for its
  type on its own, so that a verdict turns on the guide.
A second agent (`sonnet`) is given the briefs and the records without verdicts and decides
each again; a record it decides otherwise, or cannot decide, is dropped. Then HL7's validator
judges every record against its resource type alone (its claim taken out), and a record it
refuses is dropped: S2's lesson, applied before the run — every case left is one the guide
decides. A fifth of the records of each version are the sample implementers are shown, without
verdicts; the rest are held out.

**The contract**, given to the author and the implementers word for word: the guide's
canonical base, the profile ids, FHIR R4; a guide is judged by HL7's FHIR validator (no
terminology server, example urls allowed) loading its StructureDefinitions, ValueSets and
CodeSystems and validating each record against the profile it claims: conforms = no error. A
code of a code system the guide defines is checked; a code of an outside system is not, so no
requirement rests on one being a member of an outside value set.

**The arms.** One factor, the route by which the guide is written and checked:
- **L**: FHIR Shorthand with this toolkit. The session has `guide/` (a `sushi-config.yaml`
  with the canonical is there), the FSH guide the toolkit ships, `raco fsh`, and `./try`, which
  compiles the guide and gives this toolkit's validator's verdict on each sample record.
- **G**: FHIR JSON with HL7's validator. The session writes the conformance resources as JSON
  in `guide/`, and `./try` gives HL7's validator's verdict on each sample record with what it
  says of the guide's own resources.
Both have Python, the brief, the contract and the sample; neither is tuned; `sonnet`. A
lineage is three sessions: the build, then each change in a new session over what the one
before left. Four lineages for each use case and arm: 96 sessions.

**Scoring** (Racket; HL7's validator as a process, as V-profile's truth was made). Each stage's
guide as FHIR JSON (L's compiled by this toolkit's compiler; G's as written) is given to HL7's
validator with that version's held-out records: a record's verdict is valid when it has no
error; when the validator says the claimed profile was not found there is no verdict; no
verdict is a wrong one. Right = the verdict is the brief's.

**What is read.** L − G in the share of held-out verdicts right, over all stages, with
`implementers.rkt` (use cases and lineages resampled, labels shuffled within a use case); the
protocol's bar: five points with the interval above zero, or not worse by three at two thirds
of the input tokens or less. Beside it: each stage apart; the records whose verdict changed
with the version; guides right on every held-out record; guides whose own resources HL7's
validator passes; input tokens, turns and seconds a session; and, for L's guides, how often
this toolkit's validator and HL7's give the same verdict.

**Prediction** (stated, not a threshold): level on being right when built; L at fewer tokens
and less time (a JSON StructureDefinition is twice the tokens of its FSH, and HL7's validator
takes a minute to start); if they part, after the changes. D's prediction of this shape was
wrong both ways.

**Known limits, before the run.**
- The brief fixes which element holds each item. Choosing the resource and the element — the
  modelling — is part of making a data model and is NOT measured here; what is measured is
  stating the constraints as a guide and keeping them right.
- L's sessions check with this toolkit's validator and are judged by HL7's: where the two
  differ L is misled. That is the route's, and is reported.
- L is given the toolkit's FSH guide; G is given no text on StructureDefinition, which a model
  knows from the specification. SUSHI with HL7's validator (FSH by the standard tools) is a
  third arm that would tell the language from the toolkit; it is not run.
- A guide here is profiles, extensions, value sets and code systems. Pages, search parameters,
  capability statements and the application built on the guide are not in it.
- Four use cases by one author, one model, no tuning.

### 2026-11-30, N: the material as made, and the first two lineages (before the other thirty)

The author wrote far more than the forty records asked: 215 to 280 a version, 2,950 in all.
The second agent decided 2,935 as the author did (15 dropped); HL7's validator passes all
but 3 against their bare type (dropped). Kept: 2,932, of which a fifth are shown; a lineage
is judged on 597 (dialysis), 628 (screening), 563 (wound) or 568 (travel) held-out records
over its three stages, every one turning on the guide.

The first lineage of each arm on the dialysis use case was run and scored to see that the
mechanics hold (the guides load in HL7's validator, each session used its `./try`, no audit
flag). They do. Their scores were seen: G 597 of 597, L 580 of 597. Nothing is changed
because of them — no prompt, no script, no part of the toolkit — and they count as two of
the thirty-two lineages. One change to the scorer before them, not to what is scored: this
toolkit's validator's verdicts on L's guides (the secondary reading) are asked in one process
a guide.

### 2026-11-30, N after its run: what was changed in the toolkit, and what is measured next (before any of it is run)

N came out against the toolkit's route: L 86.9%, G 99.1% of held-out records right (−12.2
points, −18.8 to −6.4). RESULTS.md has it as measured, with the causes read record by record.
This entry states what was done about them and what is run next. All of it is AFTER THE FACT:
the changes were made with N's sixteen L guides and their held-out records open, so nothing
measured on those guides or those use cases confirms anything. It is reported apart, as D's
two fixes were.

**What was changed** (fhir, fhirpath, fsh; each with a test; every gate of the family where
it was — the published guides' examples clean, the validator differential, the R5 core's
invariants, the HL7-verdict sets):

1. *The validator* (`fhir-validation/conformance/validate.rkt`). A constraint whose
   expression answers nothing is not met (it was met); a guide's own constraint that fails
   while it is evaluated is not met, one this engine cannot evaluate at all is a warning that
   says it was not checked; a constraint is read leniently, as HL7's validator reads it (a
   choice element by its JSON name). A constraint of the core specification is held as it
   was. What a slice says below its direct children is held (cardinality, fixed and pattern
   values, bindings), and a constraint on an element of a slice is evaluated on the slice's
   entries (neither was). A slicing whose slice gives its value beside the discriminator
   (below it, or above it) is an error of every record with an entry, as HL7's validator has
   it; a closed slicing holds no entry outside its slices (it was not checked).
2. *What an author is told when the guide is checked* (`raco fsh check`): an Invariant whose
   expression is no FHIRPath; one that HL7's engine is measured to read otherwise than the
   specification (`fhirpath/reference-notes.rkt`: `toDate()`, a negative number before
   `and`/`or`); a slice whose value is given beside its discriminator.

Not changed, and named: a value set made by a filter bound to a `code` (HL7's validator
cannot decide it offline; this toolkit expands it and passes the record). One L lineage in
sixteen wrote one.

**What is measured next, and how it will be read.**

(a) *The two validators on the same guides.* This toolkit's validator's verdicts on N's
sixteen L guides and their 9,384 held-out records, against HL7's kept verdicts (before: the
same on 8,119, valid here and not there on 1,244). The guides are the ones the fixes were
read from, and the number was watched while they were made: a development number. As of the
toolkit's commits (fhir 550d661, fhirpath eec72dc, fsh 286b1fd): the same on 8,878. What is
left is listed by cause in RESULTS.md.

(b) *The L lineages run again.* The same four use cases, the same briefs, changes, samples
and held-out records, the same prompt to the byte, the same model, sixteen lineages of three
sessions, each new from an empty guide. Two things differ from N's L arm, both the route's:
the toolkit as changed, and `./try` printing every warning of the validator (it printed
errors and the warnings that name a profile). Scored as N was, by HL7's validator. Compared
with N's G arm as kept (it is not run again: nothing of it changed) by the same analysis.
Prediction: L within three points of G; what remains is the filter-made value set if a
lineage writes one, and requirements a guide does not state.

What (b) can say: whether, on these four use cases, the toolkit's route with its checker
brought nearer the judge writes guides as good as the general route's. What it cannot: that
the toolkit now predicts HL7's validator on a guide of another use case. That needs use
cases nobody has seen (new areas by the author agent, both arms run): N2, not run here
unless (b) gives reason to.

### 2026-12-01, N after its run: (b) as run

The sixteen L lineages were run again as stated (48 sessions, none flagged; scored by HL7's
validator; N's G arm as kept): L 98.0%, G 99.1%, −1.1 points (−1.9 to −0.2). The prediction
(within three points) held. One thing was added to the analysis after the scores were seen,
and changes no number: `causes` lists the records that pass and should not by the brief's own
reason for refusing them, which is how the remaining gap was read (where a reference points).
Nothing in the toolkit was changed after the rerun's scores were seen. N2 is not run.

### 2026-12-01, N2: the same, on use cases nobody has seen (stated before any of its runs)

N's rerun was on the material the toolkit's changes were read from. N2 is the same experiment
on new material, both arms run, nothing of the toolkit changed between this entry and the
scores.

**Material.** Four new areas, named here before the author is started, in fields N did not
touch: a physiotherapy clinic's treatment sessions and the exercises it prescribes (`physio`);
a blood donation service's donor screening and donations (`donation`); a community pharmacy's
medication reviews with patients (`pharmacy`); a dental practice's examinations and treatment
plans (`dental`). The same author prompt and model (`opus`), the same second agent deciding
every record again (`sonnet`), HL7's validator against the bare type, every fifth record a
sample: `new-guide.rkt author|check|base` as for N, with `--slots`.

**Arms.** As N's, to the byte of the prompt. L: FHIR Shorthand with this toolkit as it is at
fhir 804ee14 (the validator's changes after N, and the constraints of an extension's own
definition evaluated), fhirpath eec72dc, fsh 286b1fd;
`./try` prints the validator's errors and every warning. G: FHIR JSON with HL7's validator,
unchanged. Four lineages for each use case and arm, three sessions a lineage: 96 sessions,
`sonnet`, no tuning.

**Scoring and reading.** As N: every stage's guide judged by HL7's validator on that
version's held-out records; L − G over all stages with `implementers.rkt`; the protocol's bar
(five points with the interval above zero, or not worse by three at two thirds of the input
tokens or less). Beside it, as N: each stage, records that conform and that do not, guides
right on every record, tokens and seconds, the causes of wrong verdicts, and this toolkit's
validator beside HL7's on L's guides — which here is a fresh number, on guides nobody has
read.

**Prediction.** L within three points of G on being right, and not ahead; L behind on
records that should be refused for where a reference points, if the author writes such
records again (the toolkit says nothing of it, on purpose: HL7's own test suite holds a
reference to another type valid); L in less time; tokens level. The two validators the same
on 97% or more of L's records. If L is behind by more than three points, the changes after N
did not carry to new guides, and that is the result.

**Limits.** Four use cases by one author and one model, as N; the brief fixes which element
holds each item; no SUSHI arm.

### 2026-12-01, N2: the material as made (before any implementer ran)

The author (`opus`) wrote the four use cases in nine to eleven minutes each: physio 197, 223
and 217 records for its three versions, donation 210, 235, 230, pharmacy 230, 257, 270, dental
213, 240, 255. The second agent (`sonnet`), given the briefs and the records without their
verdicts, decided every one of the 2,777 records as the author had: none is dropped (N: 15).

HL7's validator against the bare type refuses none of physio's, donation's or pharmacy's
records, none of dental's first version, and 83 and 99 of dental's second and third: every
record that carries the fee the change added, a `Money` whose currency (`EUR`) the validator
cannot look up without a terminology server ("a definition for the CodeSystem
'urn:iso:std:iso:4217' … could not be found"). By the rule stated for N they are left out,
for both arms: dental's later versions are judged on 125 and 124 held-out records, none of
the third version's turning on its change, and no implementer is shown a record with a fee
though the brief asks for one. That is a loss of material, said here before the runs; the
rule is not changed for it. Held out in all: 2,072 records a lineage's three stages
(physio 508, donation 540, pharmacy 605, dental 419).

### 2026-12-01, N2 after its run: what was changed, and what is measured after the fact

N2 is reported as run (RESULTS.md "N2"). Its causes were then acted on, in the toolkit and
not in the experiment: the validator reads `minValue[x]`/`maxValue[x]`, a choice's slice by
type outside a named slice, and an extension's `context` (fhir c2e59a2); the FSH compiler
writes the choice's slicing and the typed slice for a rule below a typed choice, as SUSHI
does, and `raco fsh check` warns of a maximum above the base's and of a `code` bound to a
value set over a code system nothing defines; the FSH guide says those and three things it
did not (fsh 670a7d6). Three measurements follow, each on N2's material and so AFTER THE
FACT — none confirms anything about another use case:

(a) the two validators on N2's sixteen L lineages' guides as HL7's validator judged them
    (the same compiled guides, the same records): how many verdicts are now the same, where
    it was 8,179 of 8,288;
(b) the same FSH, compiled again by the changed compiler and judged again by HL7's validator
    (`score`): what the compiler's change alone does to L's result, no agent run;
(c) the sixteen L lineages run again with the toolkit as changed (48 sessions, `sonnet`, the
    prompt unchanged; `FSH.md` is the changed guide), scored as N2, beside N2's G arm as it
    was run. Reported as N's rerun was: the difference, the causes, and that it is measured on
    the material the changes were read from.

(a) and (b) as measured, and one more change before (c). (a): the same verdict on 8,192 of
8,288 (the 13 records this validator wrongly passed are refused; nothing new is refused).
(b): 8,062 of 8,288 right where N2's L had 8,059, and 9 of the 48 stages' own resources
faulted by HL7's validator where it was 12. Scoring (b) found that `raco fsh <dir>` wrote no
file for a guide with only warnings (the lineage the new warnings flag was "not compiled");
that is fixed (fsh 231b84c), and it changes what an L agent meets: `./try` now gives verdicts
while warnings remain, where in N and N2 it gave none until they were gone. (c) is run with
fhir c2e59a2, fhirpath eec72dc, fsh 231b84c.

### 2026-12-01, N-small: the guides written by a smaller model (stated before any of its runs)

Where the programme stands, read from the kept runs before this entry
(`analysis`: the records of N2's and its rerun's sessions): on N2's use cases the two routes
are level on being right once the check is no longer silent (fifteen of sixteen L lineages as
right as G's), and they cost the same — a lineage about $0.60 either way, 13 to 14 calls of
the model a session, about 20k tokens re-read a call, five to six `./try` a session. So with
`sonnet`, at this size of task, neither being right nor cost tells the routes apart, and a
third confirmation with the same model would at best say so again. The one place a route has
come out ahead in this programme is the smaller model (B and C on `haiku`: +2.1 and +2.8
points for the languages, the general route's misses the form of the hand-off). Whether
that holds for WRITING a guide has not been measured. This entry measures it.

**What is run.** N2's four use cases (`physio`, `donation`, `pharmacy`, `dental`), both
arms, the prompts and directories to the byte of N2's, four lineages for each use case and
arm, three sessions a lineage: 96 sessions, `haiku`. The toolkit as it is at fhir 134405b
(the validator as at c2e59a2), fhirpath 12b10c1, fsh 4687a3e. Scored as N2: HL7's validator
on every stage's guide over that version's held-out records; L − G with `implementers.rkt`;
the protocol's bar.

**What this is, and is not.** A pilot. The toolkit was changed from this very material
(after N2's run), so every silence N2 found is closed here and the L arm meets none of them
again: that favours L on these use cases, and a difference found here is NOT a result about
the toolkit. It says whether there is anything to confirm. If L is ahead, the confirmation
is the same comparison on use cases nobody has seen, with both models, stated in its own
entry before its author starts. If L is not ahead, the smaller model is not where the
languages help in writing a guide, and that is said.

**Prediction.** `haiku` is further below `sonnet` when it writes StructureDefinitions as
JSON by hand than when it writes Shorthand: G between 85% and 96% of records right, L ahead
of it by two to six points; G's guides more often hold a resource HL7's validator itself
faults; tokens level. What would count against the languages: L behind G, or `haiku`
tripping on warnings of the check that `sonnet` heeded (the notes about HL7's validator are
warnings, and a smaller model may leave them).

**Limits.** One smaller model; N2's four use cases by one author; material the toolkit has
been fitted to, as said.

### 2026-12-01, I: an application developed from its guide (stated before its author starts)

The owner: "I want to find a way to measure the effectiveness of developing software
directly with this tooling. The idea of FHIR IG Driven development." N measured WRITING a
guide, judged by a validator. This measures what the guide is for: a working application.
The idea under test is that the guide is the program — a developer states what the
application holds and promises (profiles, value sets, invariants, search parameters, a
CapabilityStatement) and the toolkit makes the running system from it — against writing the
application's code.

**The task.** A small backend service for one use case, which other software talks to over
FHIR R4 REST: it accepts the records that meet the requirements and refuses the others,
answers the queries the requirements name, keeps history, and is kept up through two
changes of the requirements. A use case is three versions (v1, then two changes), each with
REQUIREMENTS.md and scenarios: a scenario is a sequence of HTTP requests sent in order to a
newly started service (an empty store), each with what the requirements say the answer must
be — accepted or refused, exactly these resources found (in this order), this total, these
values. An agent that has not seen the toolkit invents the use case and writes the
requirements and the scenarios (`opus`); a second agent, given the requirements and the
requests alone, decides every expectation again (`sonnet`), and a step it decides otherwise
is dropped. Every fourth scenario is a sample the developers are given WITHOUT its
expectations (the requests alone); the rest are held out and decide the result.

**The arms.** Both are given the requirements, the contract (what the service is and how it
is judged), the sample scenarios' requests, and `./try`, one script for both, which starts
their `./serve`, sends the sample's requests and prints the answers — no verdict. Both must
leave `./serve PORT`. A lineage is three sessions: the build, then each change in a new
session over what the one before left.
- **L, with the toolkit**: FSH.md and SERVER.md (fhir-server's `store/app-guide.md`: a
  server from a guide), `raco fsh` and `raco fhir-server`; a starting `./serve` that serves
  `guide/` with `raco fhir-server serve-ig`. What a guide cannot state the developer may add
  as a program of their own in front of the generated server: L is "this tooling at hand",
  not "nothing but a guide", and what share of each system is guide is reported.
- **G, without it**: Python 3's standard library (http.server, sqlite3, json). The
  application's code, written by hand.

**Measured.** For each stage of each lineage, every held-out step right or wrong (scored in
Racket: `ig-driven/ig-driven.rkt score` starts the stage's `./serve` once a scenario and
sends its requests). L − G over the steps, lineages as implementers (`implementers.rkt`: the
two-level bootstrap, the permutation), the protocol's bar (5 points with the interval above
zero; or not worse by 3 at two thirds of the input tokens). Reported beside it: by stage (the
build, after each change, the steps a change decides), by what a step tests as its author
tagged it (a rule of one record, a rule across records, a query, the life of a record),
input and output tokens, calls and seconds a session, what was written (characters of guide
and of code), systems right on every step, systems that did not start.

**The toolkit before the author starts.** Walking the route by hand on an example of my own
(an INR clinic, which is no use case of this experiment) showed two things an application
needs and a generated server did not do; both are changed first, in fhir-server:
a write is held to its type's system profile (`rest.resource.profile`: FHIR's "profile every
resource of the type on this server meets") whatever it claims — it was held only to what
it claimed in `meta.profile`, and an application's client claims nothing —; and
`referencePolicy: enforced` refuses a reference to a resource the server does not hold.
`serve-ig` takes a guide's directory. Known and NOT changed, so that the measurement says
what they cost: a guide cannot state a rule about other stored resources, and the generated
server serves no operation computed from the guide (no computed answers are asked for in
this part; that is part 2, with its own entry).

**Use cases.** Named here, before any is written. The pilot: `waitlist` (an outpatient
clinic's referral waiting list: referrals received, triaged, offered appointments) and
`homebp` (a home blood-pressure monitoring programme: enrolled patients, devices lent,
readings sent from home). Kept for the run after the pilot, unseen until then:
`immunisation` (a school immunisation programme's register), `labresults` (a small
laboratory's result reporting), `carehome` (a care home's medication administration
record), `wardobs` (a ward's bedside observations).

**The pilot.** The two pilot use cases, three lineages an arm, `sonnet`: 36 sessions. Its
purpose is the method and the route: what breaks in the harness, in the material and in
the toolkit is fixed after it, and the four unseen use cases are the measurement. A pilot's
numbers are reported as a pilot's.

**Prediction.** G builds a working FHIR subset by hand and is right on 85 to 95% of
held-out steps, its misses in search (dates, tokens, references, sorting, paging) and in
rules it wrote by hand; L is right on as many or more of the steps a guide can state and
loses the rules across records unless its developer writes code in front; L's sessions cost
less than two thirds of G's input tokens for the build and about the same for a change.
What would count against the idea: L behind G on steps a guide CAN state; L's developers
spending their sessions fighting the CapabilityStatement; changes costing more in a guide
than in code.

**Limits, said now.** The comparison is with code written by hand, not with another
IG-driven stack: a HAPI FHIR server loaded with the same guide is the comparison a
sceptic would ask for, and it is not run here (no such server in this environment). The
interface is FHIR REST, which the requirements themselves demand; a use case that needs no
FHIR API is outside this. One author, one model, small services. No computed answers yet.

### 2026-12-01, I: the material as made, before the pilot's first session

The author (`opus`) wrote the two pilot use cases in 13 and 17 minutes: `waitlist` (Patient,
ServiceRequest, Appointment) and `homebp` (18 to 24 scenarios a version, 261 to 364 steps;
`tasks/<slot>/v<k>/`). Each has rules of one record, three to four rules across records (a
referral of a patient the service holds; one open offer per referral; a closed referral is not
changed), six to eight queries (one or two search parameters of the service's own, `_include`,
`_sort`, `_count`, `_summary=count`) and lives (a patient is never deleted; versions kept).
The second agent (`sonnet`), given the requirements and the requests with what each step asks
and no answer, decided all 1,832 steps as the author did: nothing is left out.

A FHIR server that knows no rule of the use case (`baseline`: this toolkit's generated server
over a guide that only names the resource types) answers 55 to 64% of each version's held-out
steps rightly — most queries, the writes that must be accepted, and no write that must be
refused. So about two fifths of the steps turn on what the developer states or writes; the
report sets them apart (`tasks/<slot>/v<k>/plain.json`).

The toolkit for the pilot: fhir f1fb012, fsh 4687a3e, fhirpath 12b10c1. fhir f1fb012 holds one
change made after the author had started (a hand-written differential's typed choice path,
found in N2's kept guides): it does not touch what the FSH compiler writes and so not arm L.
I have NOT read which held-out steps the baseline server misses: a search this toolkit's
server answers wrongly is the pilot's to find, and is fixed after it, not before.

Sessions: 150 turns and an hour at most; four at a time.

### 2026-12-01, I after its pilot

The pilot is in RESULTS.md ("I. An application developed from its guide: the pilot"): both
arms at the ceiling (L 99.3%, G 100.0% of 920 held-out steps a lineage), the hand-built
service at about a third of the toolkit route's input tokens, the prediction wrong on both
counts. Decided, and said here before anything else is run:
- The measurement on the four unseen use cases (`immunisation`, `labresults`, `carehome`,
  `wardobs`) is NOT run in this design: the pilot found nothing to change in the harness or the
  toolkit that would move an arm, and a ceiling with a cost ratio of 2.74 (2.31 to 3.25) is
  not a thing sixteen more lineages would overturn. The use cases stay unseen for a design
  that can tell the routes apart.
- No part 2 (computed answers) under this design either, for the same reason: a developer
  who writes the whole service in one file writes the computation in it too.
- What the pilot points to instead is in RESULTS.md's last paragraph (a guide that already
  exists; requests that were not asked for; two parties and an incomplete brief). Each needs
  its own entry before its material is made.

### 2026-12-01, J: the guide exists already (stated before any service is scored)

The owner, on I's pilot: "Yes run 1 … Even if writing python from a spec works without any way
to validate or verify I'm thinking this could be problematic", and asked what else in Python is
worth using. I's pilot started from requirements in prose and judged by them. This starts where
implementation guides are used: the guide is published, and a service must enforce it. What
does that take with this toolkit, by hand, by hand with the reference validator to check
against, and by hand with the Python libraries there are — and how right is each, by a third
party's verdict?

**The guide.** AU Core 2.0.0 (Australia's core guide; `ig-servers/packages`, fetched and
pinned by `ig-servers/fetch.rkt`). This toolkit's validator has never been set beside HL7's on
it: its published examples were a gate (each is accepted), nothing more. The profiles by
V-profile's rule (at least four published examples; the six with the largest differentials):
they are the six the guide has with four examples — Patient, pathology result, Condition,
MedicationStatement, PractitionerRole, Practitioner. The cases by V-profile's rules, unchanged
(`verify/profile-cases.rkt`, the guide given by the environment): the 26 published examples
and 602 copies with one change (an element removed, a code or its system changed, a list entry
doubled, a value that is no value, an element the type lacks): 628. Truth: HL7's validator
(validator_cli, FHIR R4, the guide loaded, no terminology server), its verdicts committed
under `ig-driven/given-truth/aucore/` before any service is scored. Each profile's first
example and its changes are the sample; the rest are held out.

**The service.** `./serve PORT`; `PUT /Type/id` with a resource that claims its profile is
accepted exactly when the resource is valid against it, and refused (4xx) otherwise. Nothing
else is judged: no search (there is no third party's truth for one here), no reads.

**The arms.**
- **L, the toolkit**: no session. `./serve` is `raco fhir-server serve-ig` on the package as
  published. One system, no tokens.
- **G0, by hand**: one session builds the service in Python's standard library from the
  published definitions (`spec/`, by V-profile's rule: the profiles, the types, the extensions
  and the terminology they rest on, without narrative), with the sample records unlabelled and
  `./try`, which sends them to its service and prints the answers. Nothing says whether an
  answer is right.
- **G1, by hand with the reference**: G0, and `./check`: HL7's validator's verdict and errors
  for each sample record. This is the verification a team has without this toolkit.
- **G2, by hand with the Python libraries**: G0, with `fhir.resources` 8.3.0 and `fhirpathpy`
  2.2.4 installed and allowed. These are the Python libraries a developer would reach for
  (models that check a resource's shape; a FHIRPath engine for invariants).
Five lineages each, `sonnet`, one session a lineage (150 turns, an hour): 15 sessions.

**Measured** (`ig-driven/given.rkt`, in Racket): each held-out case's verdict from the service
(accepted, refused, or none) against HL7's; right overall, on valid and on invalid records, by
kind of change; L against each G arm with `implementers.rkt` (L is one implementation, the G
arms five each); tokens, turns and seconds.

**Prediction.** L agrees with HL7's validator on 96 to 99.5% of held-out cases (a guide it has
not been held to: I expect some silence, and no valid record refused). G0 93 to 97% (V-profile's
builds from US Core's definitions: 96.3%). G1 above G0 by one to three points, at two to four
times G0's tokens (a JVM a check). G2 within a point of G0: the libraries check FHIR's shape,
which a hand-written validator from the definitions already does. What would count against
the toolkit: L below G1 (then Python with HL7's validator is the better way to enforce a guide
that exists), or L refusing records HL7 passes.

**Limits, said now.** One guide, six profiles, single changes, writes only. The comparison a
sceptic would add — a HAPI FHIR server loaded with the guide — is not here. L's number is this
toolkit's validator's agreement with HL7's on a fresh guide and nothing else; whatever it
misses is opened after the run (protocol first), as V-profile's were.

### 2026-12-01, J: a fifth arm, stated while the sessions run and before anything is scored

A search made while J's sessions ran (the owner asked what else in Python is worth using)
found a validator written in Python that the entry above did not know: `pyfhircheck` 0.2.0
(PyPI, MIT, "Beta": R4 JSON; profiles from local packages, cardinality, fixed and pattern
values, bindings, invariants, slicing; its own account: the same pass/fail as HL7's validator
on 152 of 165 selected cases of HL7's test suite). It is the nearest thing in Python to what
arm L is, so it is an arm:
- **P, a Python validator off the shelf**: no session. `./serve` is thirty lines around
  `pyfhircheck.Validator(config).validate_resource(resource)` — its native backend, the guide's
  package, its dependencies and FHIR R4's core given as `localPackagePaths`, terminology
  `local`; a resource is accepted when the report holds no error. Written by me from the
  package's own README before any case is sent, committed with this entry's run, and not
  adjusted to the answers. If the library cannot be made to load the guide at all, that is
  the arm's result and is said.
Scored as the others, on the same held-out cases. Prediction: between G0 and L on records HL7
refuses; I do not know how it treats a national guide's slicing and extensions, and say so.
(`fhircraft`, which makes pydantic models from a guide's profiles, was found by the same
search; it is 161 MB installed and this machine has 290 MB free: not run, named.)

### 2026-12-02, J: what arm L did, and a sixth arm stated before it is scored

Arm L was scored first, as stated: the generated server over the package as published. It
refused every write, valid or not — 405, "interaction update is not supported on Patient" —
and is right on 242 of 493 held-out cases, the share HL7 refuses. The reason is not the
validator: AU Core's own server CapabilityStatement asks for read and search and no write,
and a server generated from a guide does what the guide's statement says. I did not look at
the guide's statement before writing the entry; the arm as I stated it could not do the task
I stated. That is L's result and stays in the report.

What IG-driven development says to do is not to patch the server but to state the service:
a guide of one's own that depends on the published one and says what this service takes.
- **L2, the toolkit with a service guide**: no session. `given-service/` — a
  sushi-config.yaml with `dependencies: hl7.fhir.au.core: 2.0.0` and one CapabilityStatement
  in FSH (25 lines: the six types, read, create and update, each with its AU Core profile as
  `supportedProfile`) — served by `raco fhir-server serve-ig given-service`. Written by me
  from fhir-server's `store/app-guide.md`, tried on one Patient of my own (refused for its
  missing identifier, as the profile says), committed with this entry, and not adjusted to
  the answers. Nothing of this toolkit's validator on J's cases has been seen: every answer
  so far was the 405.
Arm P's score was also seen before this entry (325 of 493); it does not bear on L2. The
prediction for L2 is the one the first entry made for L: 96 to 99.5%, no valid record refused.

### 2026-12-02, J after its run

Stated before the misses were opened: the report's numbers (`results/2026-12-02-given-guide/
report.txt`) and each prediction beside its result.
- L (the package as published): 49.1%, every write refused with 405. Said above.
- L2 (the service guide): predicted 96 to 99.5% with no valid record refused; **96.1%, none
  refused**. Held, at its lower end.
- G0: predicted 93 to 97%; 94.7%. Held.
- G1: predicted above G0 by one to three points at two to four times the tokens; +2.1 points
  (+0.1 to +4.1) at 1.5 times. The points held, the cost was less than I said.
- G2: predicted within a point of G0; −0.6 (−2.8 to +1.3). Held.
- P: predicted between G0 and L on the records HL7 refuses; 63.6% there and 68.1% on the
  records HL7 passes. Wrong: far below both.
- "What would count against the toolkit: L below G1, or L refusing records HL7 passes." L2 is
  0.6 points below G1 with an interval across zero (−2.5 to +1.3): no difference shown, and
  not the clear lead I would have liked. It refuses no record HL7 passes.

The audit flagged six sessions. Each flag is a url inside program text or a test string — the
guide's own identifier systems (`http://ns.electronichealth.net.au/…`), `http://x` — matched
by a rule written for requests; no session sent a request off the machine or named a path
outside its directory. They are counted as they scored. One record (aucore-G0-3) holds only
its last turn's tokens (120k, one turn, 981 s): G0's mean input tokens are understated.

Then the misses were opened (`misses.txt`; `reasons.txt`: HL7's own message for each record a
service wrongly accepted, by `given.rkt reasons`, a command added after the run that changes
no score). What they showed that bears on the design, said here and in RESULTS.md:
- 17 of L2's 19 misses are one cause, and it is this toolkit's validator: AU Core slices
  `identifier` into entries typed with AU Base's Identifier profiles (`au-hpii`,
  `au-medicareprovidernumber`, `au-dvanumber`, `au-ihi`), and this validator does not hold a
  value to the PROFILE its element's type names. The other two: a code its (terminology.hl7.org)
  code system lacks, under a binding left undecided; an extension slice's maximum inside a
  typed choice's coding.
- The same 17 are in every hand-built arm's list, for another reason: the definitions tree
  the sessions were given (V-profile's rule: a profile, its types, extensions and terminology)
  does not hold a dependency's datatype profiles. The sessions could not have known those
  rules; the toolkit had the package and did not look. On those 17 cases the experiment
  compares nothing.
Any change to the validator for this is after the fact and will be reported apart.

### 2026-12-02, J after the fact: a datatype profile named by a type (stated before the change)

J's cause in this toolkit is one rule the validator does not have: an element (or a slice)
whose type names a PROFILE of a datatype — AU Core's `identifier:hpii` is an Identifier
`au-hpii` — holds its values to that profile, and a slice told by a discriminator the profile
pins (`type`, by pattern, in `au-hpii`) is told by it. To be added to fhir-validation, with
the gates it has (every published guide's examples clean, validator differential fp 0, the
fetched guides, the generated servers). Then, and reported apart as after the fact, on the
material the change was read from: arm L2 scored again on the same held-out records.
Expected: the 17 identifier cases right, the other two as they were (491 of 493), and still
no record refused that HL7's validator passes — if one is, the change is wrong or too wide,
and that is said. It measures that the cause was the one named; it says nothing about the
next guide.

### 2026-12-02, J after the fact: as it came out

The change was made (fhir f8338cf), its gates held, and arm L2 was scored again: 491 of 493,
none refused that HL7's validator passes, the two left being the two the entry named. The
validators on all 628 cases: 605 the same before, 623 after. Nothing else of J was run again.

### 2026-12-02, the gaps J left, and the next unread sets (stated before any of it)

The owner, on J: "Deal with the gaps in my toolkit." J left five AU Core cases on which this
toolkit's validator passes what HL7's refuses, each with a known cause, and one cause behind
them that is not the validator's: a guide's declared dependencies that are not installed are
left out of validation without a word (AU Core declares the extensions and terminology
packages; this repository's fetcher skips both by rule). No agents and no bar here, as in H:
the validator beside HL7's, by cause.

**What changes, in the fhir repository**, each behind its gates:
1. a slice nested inside a typed choice's slice (`medication[x]:medicationCodeableConcept
   .coding.extension:medicationClass`) holds its maximum;
2. a coding's code is checked against its code system when the packages hold that system
   whole, also under a binding whose value set is DEFINED but selects from content that is not
   here (HL7's validator: "Unknown code … in the CodeSystem …"); a value set nothing defines
   still decides nothing;
3. a dependency a guide declares and nothing here provides is said (the validator's command
   line, a generated server's start), and a command fetches a package with its dependencies
   from the registry. AU Core is then validated with the extensions package in context.

**Measured first on AU Core's 628 cases** (623 the same now, none refused that HL7's passes):
expected 626 to 628, and still none refused that HL7's passes — if the larger context (more
definitions of extensions and code systems) makes this validator refuse a record HL7's passes,
that is said and the cause read before anything is kept.

**Then the next unread sets**, by `verify/profile-cases.rkt`'s rules unchanged, HL7's verdicts
committed before this validator is run on them, the first measurement reported as it comes:
- AU Core's third set (every profile with at least two examples outside the first six);
- IPA 1.1.0 and SDC 4.0.0, first sets (both fetched here and both in the validator's own
  cache, so its labelling needs no network): another international guide and a guide of
  Questionnaires, where the validator has been held only to published examples.
A set whose guide has no profile meeting the rule is said and skipped. Disagreements are then
read by cause on each set's sample cases only, fixed as classes where the cause is this
validator's, and the held-out agreement reported before and after. What is HL7's (offline
limits, departures from the specification) is named, not followed.

### 2026-12-02, the unread sets as first measured, and their second pass (stated before any held-out case is read)

As first measured, before anything was read (fhir ca8ed50; HL7's verdicts committed in 3918bf2):
- **AU Core's third set** (13 profiles, 740 cases, every one held out — a third set has no
  sample): the same verdict on **721** (97.4%); this validator passes 17 that HL7's refuses (14
  of them one profile's, au-core-bloodpressure) and refuses 2 that HL7's passes (au-core-location).
- **SDC 4.0.0's first set** (4 profiles, 736 cases, 114 of them the sample): **697** (94.7%),
  588 of the 622 held out; it passes 32 that HL7's refuses and refuses 7 that HL7's passes.
- **IPA 1.1.0**: no profile with four published examples. Skipped, as stated.

SDC's five sample disagreements were read (the entry above allows the sample), two causes:
SDC declares five dependencies that were not installed (the `version-algorithm` code system is
in one of them), and a profile's snapshot writes its nested items as a `contentReference` to the
BASE type's `item` (`http://hl7.org/fhir/StructureDefinition/Questionnaire#Questionnaire.item`),
which this validator followed into the profile's own `item`. With the three small dependencies
fetched (`raco fhir fetch`; `hl7.fhir.r4.examples` and `hl7.fhir.uv.xver-r5.r4` are not: no
room on this machine) and the reference followed into the definition its url names: the sample
114 of 114, the held out 588 -> **601** of 622 (715 of 736), none of the held-out cases read.

**Second pass.** The entry above let only sample cases be read. That leaves 19 AU Core cases
(no sample exists) and 21 SDC cases unread and unexplained, and the owner's instruction is to
deal with the gaps, so both sets' held-out disagreements are now opened, by cause, as H's and
V-profile's second passes were. From here neither set has an unread case, and the numbers after
this pass describe the sets, not the validator on unseen material; the next unseen sets are
other guides'. Rules as before: a cause that is this validator's is fixed behind every gate; one
that is HL7's (offline limits, departures from the specification) is named and not followed;
nothing is kept that makes this validator refuse a record HL7's passes, unless said as a
decision with its reason.

### 2026-12-02, the gaps J left: as it came out

RESULTS.md, "The gaps J left, and two guides the validator had not been set beside HL7's on".
Against what was stated:
- **AU Core's 628 cases**: expected 626 to 628, none refused that HL7's passes. Measured: 628, none.
- **Change 2 was not built as stated.** The entry said a code is checked "under a binding whose
  value set is DEFINED but selects from content that is not here … a value set nothing defines
  still decides nothing". Built that way it missed AU Core's case (its value set is not
  defined here either), and built the wider way it refused five US Core records HL7's passes.
  What stands is a different line: a code is held to its code system under any undecided
  binding, except a terminology.hl7.org system read from a core package's old copy when no
  terminology package is in context. That leaves a decided departure from HL7's validator (an
  unknown code beside a SNOMED coding), which the entry did not foresee: two cases in AU Core's
  third set, five in US Core's third set when the terminology package is in context.
- **The unread sets**: measured before anything was read, as stated; IPA skipped, as stated.
  The second pass (its own entry, stated before any held-out case was read) opened both sets.
- **Fixed as classes, this validator's**: nested slices on a discriminator's path; the
  definition a `contentReference` names; constraints on elements defined by reference; a
  Quantity's code; a `#id` canonical with no contained target. **Named, HL7's**: a newer
  extensions package than the guide declares; R4's que-12 corrected; items held to the profile
  at odd depths only (asked of its validator directly at depths 1, 2 and 3). **By decision**:
  an invalid date two items deep; the code beside a SNOMED coding.
- Not as stated: SDC was measured without two of its five dependencies (no room for them on
  this machine), which the entry had not said.
Floors: `ig-driven/given.rkt` (AU Core 628; third set 738, 2 refused), `verify/sdc-cases-test.rkt`
(717, 2 refused, the sample whole), `verify/profile-cases.rkt` (US Core's third set 1,112, or
1,107 with the terminology package in context).

### 2026-12-07, G: the language derived from a guide — its verdicts beside HL7's

The owner: "the ability to develop an IG and derive the language for the IG should be an entirely
new capability", and "Derived lang should be a racket lang." Built in the fhir repository
(`fhir/ig`: `#lang fhir/ig <guide>`, a guide's profiles as forms, its elements and slice names as
words; a form whose values are all written is built and held to the guide when its module is
compiled). No agents and no bar, as H: a capability nothing else has is shown by laws it holds,
each over published material and, where there is one, a third party's truth. Stated before the
one law below is run; the others (a published example written as a form and built again is the
example; a change to a guide breaks a program at its line) have no third party and were run
while the language was built.

**The law.** A program in a guide's language should compile exactly when HL7's validator
accepts the resource it states. Measured on the case sets this repository already holds HL7's
verdicts for (validator_cli, committed before): US Core 9.0.0's first set (741 cases), QI-Core
6.0.0 (953) and CH Core 6.0.0 (862) — each a published example or one changed in one way. For
each case, claimed as its profile: the resource is written as a form by `guide-form/how` (the
profile's word); the LANGUAGE'S VERDICT is "compiles" when a form states it and that form,
held to the guide as a module's build holds it (`guide-findings`), has no error; "does not
compile" when no form states it (the words cannot say what the type lacks) or the form has an
error. `value-experiment/guide-language/verdicts.rkt` decides and counts, in Racket.

**Reported**: agreement with HL7's verdict, per set; programs that compile though HL7 refuses
the resource; programs that do not compile though HL7 accepts it; and, apart, where the
language's verdict differs from this toolkit's validator's own on the same case (the language
adds its words to the validator: a difference there is the language's, not the validator's).

**Expected**: the validator's own agreement on these sets (740 of 741; 952 of 953; 828 of 862),
give or take a handful where the words refuse a resource the validator leaves undecided. More
than ten differences from the validator's own verdict on a set would mean the builder or the
decompiler is wrong somewhere the round-trip law did not reach, and is read before anything is
written up.

### 2026-12-07, G: as it came out

RESULTS.md, "G". Against what was stated: the language's verdict is HL7's on 740 of 741, 952 of
953 and 828 of 862 — the validator's own agreement exactly, as expected — and it differs from
the validator's own verdict on none of the 2,556 cases (the entry allowed a handful). No program
is refused that HL7's validator accepts. Not foreseen: 763 of the 1,290 wrong cases cannot be
written in the language at all, which the entry counted in advance only as "does not compile".
The round-trip law, run while the language was built, was then held over seven fetched guides
as well as the four vendored ones (871 resources, all in the guide's words); it found a
validator false positive on two QI-Core examples, fixed, and two FR Core examples the validator
refuses, named.

### 2026-12-07, V-profile: a resource inside a resource, and a set nobody read

`compare/python`'s second pass left this validator at 828 of CH Core 6.0.0's 862 cases, none
refused that HL7's validator passes. The 34 were read (after the fact, as RESULTS-2 says that
set now is). Five were the harness: `toolkit-valid?` replaced a case's own `meta.profile` with
the one profile, where HL7's validator was given the file as written (its own claims in it) and
`-profile`; it now keeps them. The other 29 were the validator's: a resource inside a Bundle
or contained, held to the profiles it claims, to what a reference resolved inside the instance
may point at, and to the profile a slice is told by (20); a datatype profile named inside a
slice or a typed choice, and an extension slice typed with a profile of another extension (7);
a `_name` entry with neither value nor extensions (1); a RESTful fullUrl on a resource with no
id (1). With them: 862 of 862 — a number about cases that were read.

**The fresh set, stated before this validator is asked**: IPS 2.0.1 (vendored in fhir-spec),
every profile two published examples claim (`--all`: eight profiles, 599 cases, 155 of them
its document Bundle's), made by the same rule and judged once by HL7's validator (7.0.9, no
terminology server, example urls allowed); its verdicts are committed under
`verify/truth-ips/` before `ceiling` is run. This validator is then asked once, the dependencies
IPS declares in context as fetched (`ig-servers/packages`).

**Reported**: agreement per profile and overall; what it refuses that HL7's passes (the count
that matters most: the new rules refuse more, and a published guide's Bundles are where a wrong
refusal would show); what it passes that HL7's refuses. The disagreements are not read before
the number is written down.

**Expected**: the Bundle profile near the others' level (the earlier sets: 97 to 99% unread),
and no refusal of a case HL7's passes. If the Bundle profile shows such refusals, the rules
are narrowed before anything is committed to the validator, and that is said.

### 2026-12-07, V-profile: the IPS set as first measured, and its second pass

As first measured, unread, HL7's verdicts committed first (7e9131e): the same verdict on 554 of
the 599 cases (92.5%), none refused that HL7's validator passes; the Bundle profile 122 of
155, the seven others 432 of 444. The validator as it was before the rules for a resource
inside a resource, on the same set: 551 (the Bundle profile 119). Against what was stated: no
wrong refusal, as expected; the Bundle profile is NOT near the others' level, and the rules
read from CH Core moved three of its cases — CH Core's documents and IPS's fail in different
places. HL7's validator refuses 3 of the 26 published examples itself.

**Second pass, stated before a disagreement is opened**: all 45 may be read, with HL7's own
messages (kept by the labelling run), by cause; a cause that is this validator's is fixed with a
case in its tests and every gate, a cause that is HL7's is named, and the set is then reported
as read. No other set is opened by this entry.

### 2026-12-07, V-profile: the IPS set after its second pass

RESULTS.md, "V-profile: a resource inside a resource". All 45 were read. This validator's: a
`type` discriminator was not read (IPS tells its Bundle's entries by `type` and `profile` at
one path): +1; a choice element given only by its `_` sibling was never walked: +10. HL7's,
named and not followed: 32 cases are its "Element matches more than one slice", which comes of
running it with no terminology server (an Observation's LOINC code cannot be held to a
profile's value set, so it meets every Observation profile) — three published IPS examples and
every change to them; 1 a DICOM code from a package not in this context; 1 a constraint of FHIR
itself that answers nothing. After the pass: 565 of 599, none refused that HL7's passes. Not
foreseen by the entry: that most of what was left would be the reference's limit, and that an
error for an entry of two slices — written while reading — could not be measured on this
material at all; it is not in the validator.


### 2026-12-14, I again: the guide only (stated before its author starts)

The fhir repository's notes have named this measurement as owed since 2026-12-13: experiment I
with an arm whose service is its implementation guide and nothing else. In I's pilot every
toolkit developer wrote a guide AND a program in front of the generated server, because the
requirements held rules across records, which a guide could not state then. A guide can now
state two things it could not: a rule enforced on writes (the extensions package's
`targetConstraint`, its expression FHIRPath or a CQL definition asked of the records as they
would stand) and an operation answered by a Library (`cqf-library`, `cqf-expression`). The
question is what share of a real service a guide alone now is.

**A gap found before anything was written, and the owner's decision.** Reading what the
toolkit does with those constructs: `targetConstraint` holds a write only when the record
NAMES the definition it instantiates (`instantiatesCanonical`, or the workflow extensions); the
extension may stand only on ActivityDefinition, PlanDefinition, Measure and Questionnaire, not
on a profile, so no published construct applies one to every record of a type; and its
expression sees the records after the write, not the version before. I's clients send plain
records that name nothing (the contract says so). So of the rules across records, a guide alone
can state "refers to a record the service holds" (`referencePolicy: enforced`, and a profile)
and, as far as this reading goes, nothing else: not "no second record of a kind for the same
patient and day", and not "a record that was completed cannot be changed back". Asked how to
proceed, the owner chose to run the measurement as the toolkit stands, the gap stated and
predicted, no convention added (the alternatives were a convention of this toolkit's own, which
the spec-driven rule forbids; clients that name the definition, which flatters the route; and
not running it).

**The arms.** I's contract, material format, author and checker, unchanged. Two arms:
- **O, the guide only**: given what L was given (FSH.md, SERVER.md — fhir-server's
  `store/app-guide.md` as it now stands, with its sections on rules across records and
  operations of one's own —, `raco fsh` and `raco fhir-server`, a starting guide/ and the
  generated `./serve`), with the one line that allowed a program in front replaced by "the
  service is the guide alone: ./serve is given and is what is judged, as it is; write only in
  guide/" (tasks.rkt `route-lines`). The scorer writes the given `./serve` again before scoring a
  stage (`score-stage!`) and records whether the developer had changed it; what the developer
  writes outside guide/ is measured (`written`) and never run.
- **G, by hand**: I's arm G, unchanged: Python 3's standard library.
L (a guide and a program) is not run: the pilot measured it, and the question here is the guide
alone.

**Use cases.** Two of the four the pilot kept unseen, in the protocol's order:
`immunisation` and `labresults`. `carehome` and `wardobs` stay unseen. Not the pilot's own:
the application guide's worked example of a rule across records (one open referral a patient)
was written after the pilot and is close to `waitlist`'s rules, so the pilot's material is no
longer unseen by the route.

**Before the sessions, after the material is made and checked**: every rule across records (X)
of each version is classed, from REQUIREMENTS.md alone and before any session runs, as
*stateable* (a reference to a record the service must hold) or *not stateable* by a guide as
the toolkit stands; the classes are committed (`tasks/<slot>/stateable.json`) with the
material. The baseline server (`baseline`) is run as in I.

**Size.** Two use cases, three lineages an arm, three stages a lineage, `sonnet`: 36 sessions;
the author `opus`, the checker `sonnet`, one session each a use case. Sessions: 150 turns and an
hour at most, three at a time. The toolkit at fhir 1b54b9e, fsh abacdb7, fhirpath 718f03e, cql
edf2372, fml 1fa10ff, vcl f802bec, sql-on-fhir 31a9c9e (the commits are recorded again when the
sessions start; nothing in the family is changed while they run).

**Measured, as in I**: every held-out step, O − G with the lineages as implementers (the
two-level bootstrap, the permutation), the protocol's bar; beside it by stage, by kind (rule,
across, query, life), on the steps a plain FHIR store gets right and on those the rules decide,
and NEW: on the across steps by class (stateable, not stateable), and on every step except the
across steps not stateable — "what a guide can state". Input and output tokens, turns and
seconds a session; characters of guide; how many stages' `./serve` the developer changed.

**Prediction.** G is right on 97 to 100% of held-out steps (the pilot: 100%). O loses most
across steps of the not-stateable class (a write that must be refused is accepted, and the
search or read after it shows the record), and is within 3 points of G on the rule, query and
life steps and on "what a guide can state". Overall O is 5 to 12 points behind G. O's sessions
cost more input tokens than G's (the pilot's L: 2.74 times). What would count against the
route beyond the gap: O behind G by more than 3 points on what a guide can state; developers
spending sessions on what SERVER.md says a guide cannot do; changes costing more than the
build.

**Limits, said now.** The gap above is the toolkit's reading of published constructs, not a
property of FHIR implementation guides in general: another server could apply a definition's
constraints otherwise. One author, one model, two use cases, small services; no computed
answers are asked for (I's contract has none), so `cqf-library` operations are not measured.

### 2026-12-14, I again, the guide only: the material as made, before the first session

The author (`opus`) wrote `immunisation` (Patient, Consent, Immunization; 17, 21 and 24
scenarios) in 13 minutes and `labresults` (Patient, ServiceRequest, Observation; 17, 20 and 23)
in 11. The checker (`sonnet`) decided every step of `immunisation` as the author did, and all
but four steps a version of `labresults` (left out of the score). The rules across records,
classed from REQUIREMENTS.md alone (`tasks/<slot>/stateable.json`): `immunisation` X1 (a Patient
held) stateable; X2 (a matching active Consent held), X3 (no second completed dose of a vaccine
and number), X4 in v3 (a unique pupil number) not. `labresults` X1 stateable; X2 (the order held,
of the same subject and code, not revoked) not — its reference alone is; X3 and X4 (a reported
result or a closed order not changed back: the version before) not.

The plain FHIR server (`baseline`) answers 56 of 91, 64 of 135 and 79 of 163 held-out steps of
`immunisation`, 89 of 120, 103 of 150 and 110 of 172 of `labresults`. Across steps are 14 to 32%
of the held-out steps here (they were 10 to 18% in the pilot), so the gap above weighs more on
this material than the prediction's 5 to 12 points assumed; the prediction stands as stated.

Sessions start at fhir 1b54b9e, fsh abacdb7, fhirpath 718f03e, cql edf2372, fml 1fa10ff, vcl
f802bec, sql-on-fhir 31a9c9e: nothing in the family changed since the entry before.

### 2026-12-14, I again, the guide only: a harness defect; the first run discarded (before any rerun)

The 36 sessions ran and were scored (O 80.4%, G 96.8%; kept as
`results/2026-12-14-guide-only-discarded/`, with its report and misses). Reading the misses by
cause before writing anything, the first one read was not a cause of either route: in every O
lineage the guide of v2 is byte for byte the guide of v1, though each v2 session reported adding
v2's required item. Their transcripts say why. The sessions were given their commands as a list
of prefixes (`Bash(python3:*)`, `Bash(raco fsh:*)` …), as in the pilot, and the Claude Code in
use here (2.1.346) refuses any command that is not one simple command of the list — `cd guide &&
python3 - <<E …`, a long heredoc ("This Bash command contains multiple operations … requires
approval", "Parser aborted … over-length") — and the developer went on and reported the edit as
made. Refused calls a session: O 5.6 (all 18 sessions), G 1.0 (12 of 18): the O developers
edit their FSH from the shell far more than the G developers edit their one Python file, so the
refusals fall on one arm. The run says nothing about the routes and is not reported as a
result.

**The correction** (made before any session is run again): a session is given every command
(`Bash`, and Read, Write, Edit, Glob, Grep), as N, J and the agent benchmarks give theirs; what it
must not do is held by the audit after it, unchanged (`forbidden`, `outside-requests`). Each
session's record now counts the tool calls its runtime refused (`run-agent.rkt`
`session-refusals`), and the report prints them by arm: the rerun must show none. Checked with one
call of the smallest model: a compound heredoc command now runs.

**The rerun**: everything else as stated — the same material (committed in c451259), the same
two arms, lineages, model and limits; a new run directory. The stateable classes, the baseline
and the prediction stand. The discarded run's numbers are not looked at again for the rerun's
write-up, except to say they were discarded and why.

### 2026-12-14, I again, the guide only: after the rerun

RESULTS.md, "I again: the guide only". No command was refused in any of the 36 sessions and the
audit flagged none. As predicted on every count: O 85.1%, G 96.6% (−11.5, predicted −5 to −12);
on what a guide can state −0.4 (−3.5 to +2.8; predicted within 3); the rules out of a guide's
reach lost (41.5% against 100%); O's input tokens 4.3 times G's. Every one of O's 372 misses was
read: a write a rule out of reach should have refused (279), a step showing such a write's record
(87), a rule over the version before (6); none the generated server's or a guide's on what it can
state. Nothing in the toolkit was changed after the run. `carehome` and `wardobs` stay unseen.

### 2026-12-15, I again: the build (stated before any session)

The owner, after the guide-only result: build the server from the whole guide, its English
compiled by a coding agent and checked (the fhir repository's `raco fhir-server build`), and
measure it. The guide-only arm lost on one gap: rules a guide cannot state formally (across
records, about the version before) cannot refuse a write. `build` is meant to close it.

**Arm B, the guide and its build.** As arm O, but for two given scripts: `./build` runs
`raco fhir-server build guide -o app` with Claude Code (`--model opus --effort high`) as the
build's agent, and `./serve` serves `app/` (`raco fhir-server serve app`). The developer writes
only in `guide/`; a rule the guide cannot state is written as a sentence with SHALL in a profile
or the CapabilityStatement entry of its type (BUILD.md, given, says where the build reads English
and nothing else). The developer's session is as O's (`sonnet`, the same limits, the audit, every
command). After each session the harness rewrites the two scripts and runs `./build` once more,
so that what is served is the build of the guide as the session left it; both are rewritten again
before scoring, as O's `./serve` is. A stage's cost is the session's plus its build agent's
sessions (`build-costs.jsonl`, written by `./build`).

**Material, comparison.** The same use cases, scenarios, sample and held-out steps (`immunisation`,
`labresults`); `carehome` and `wardobs` stay unseen. B is compared with the kept O and G of
2026-12-14 (`results/2026-12-14-guide-only/stages.json`): the same material and developer model,
another day. One lineage of B per use case (six stages): what this can show is a direction and
what B's misses are, not a significant difference; the report says so. More lineages only on the
owner's word.

**Prediction.** On rules across records B well above O's 51.5% (B's agent writes code for them),
at most G's 100%; overall between O's 85.1% and G's 96.6%, nearer G. B's cost a stage above O's
(two agents), dollars per stage two to five times G's.

**The toolkit**: fhir 481b96d (the build with the check of 2026-12-15: a rule's test the server
alone accepts, the compiler's set-aside statements, request tests), the rest as on 2026-12-14.
Every B miss is read by cause, as O's were.

### 2026-12-15, I again: the build, after its run

RESULTS.md, "I again: the build". As predicted in direction, beyond it in size: B right on 831 of
831 held-out steps (predicted between O's 85.1% and G's 96.6%, nearer G); rules across records
100% (predicted above 51.5%); dollars a stage 5.2 times G's (predicted two to five). No command
refused, the audit flagged nothing, every stage's ./serve and ./build as given. Two lineages: not a
significant difference by the permutation test, as stated. The comparison confounds the build with
the model (B's code by opus, G's by sonnet); that is the next arm to run, on the owner's word.

### 2026-12-15, I again: the build and Python with one model (stated before any session)

The owner, of B's result: the cost is no concern; separate what the build does from what the model
does. B's code was written by opus, G's by sonnet; G's misses (two lineages' paging, one query) may
be the model's. And two changes to the build, made before this entry (fhir, `store/build.rkt`):
tests and code are written by separate sessions (a test pass from the statements alone, a code pass
that may not change the test pass's files and may dispute one), and every decline is read by a
review pass (a disagreement goes back to the code pass; one that stands is `disputed`, a warning).

**Arms.** G and B as stated on 2026-12-14 and 2026-12-15, with one change each: the developer's
session is `opus` in both (`run … --arms G,B --model opus`), and B's `./build` is the build with the
three passes (its agent opus at high effort, as before). Everything else as before: the material,
the scenarios, the held-out steps (`immunisation`, `labresults`; `carehome` and `wardobs` stay
unseen), the limits, the audit, every command, the scripts rewritten before scoring.

**Lineages.** Three of each arm for each use case: 6 lineages, 18 stages an arm, 36 developer
sessions. The comparison is B − G within this run (same model, same day). The kept O, G (sonnet)
and B (sonnet developer) of 2026-12-14/15 are reported beside it and not pooled with it.

**Prediction.** G with opus near the ceiling, above its sonnet 96.6% (most of sonnet G's misses
were its own paging code and one query); B at or near 100%. So B − G within 0 to +3 points, under
the protocol's five, and the earlier +3.4 mostly the model's. B's dollars a stage four to eight
times G's (B now runs three build sessions a round). The review pass: some declines disputed in a
use case's guide, few standing.

**The toolkit**: fhir cf84224 (the build in three passes), the rest as on 2026-12-15.

**Read.** Every miss of either arm by cause; every standing `disputed` decline and every dispute of
a test (`disputes.json`) in B's builds read and said.

### 2026-12-15, I again: the build and Python with one model, after its run

RESULTS.md, the section of that name. As predicted: G with opus at the ceiling (100%, above its
sonnet 96.6%), B at 100%, B − G = 0 (predicted 0 to +3). B's dollars 3.9 times G's (predicted four to
eight). The review pass never ran: no build declined a statement (predicted some disputes). One test
disputed and corrected; none put back. Three audit flags, each a made-up url in a test record, read
and not counted.

### 2026-12-15, U: US Core 8.0.0 served, judged by Inferno (stated before any session and before the baseline is read)

The owner, after the one-model result: experiment I's briefs were complete and the judge's scenarios
written for them, so an agent alone was as right as the build. A published guide carries obligations
no brief restates. U asks of US Core 8.0.0 — the guide most US servers are certified against — what
the toolkit's server gives against what an agent writes by hand, judged by ONC's own certification
tests, which no session sees.

**Judge.** Inferno's US Core test kit 1.2.1 (inferno-framework/us-core-test-kit 5e01e4e; inferno_core
1.5.0), suite `us_core_v800`, its FHIR API group (group 4: the CapabilityStatement, then a group per
profile — searches by every SHALL combination, reads, `_revinclude` Provenance, the returned
resources validated against their profiles, every must-support element found, references resolved),
inputs `patient_ids` 85,355 and the bearer token `SAMPLE_TOKEN`, run by `inferno execute` with its
JSON outputter. Profiles are validated by HL7's validator service (hapifhir/org.hl7.fhir.validator-
wrapper 1.0.91-SNAPSHOT, fhir core 7.0.10, built here from source) WITHOUT a terminology server:
tx.fhir.org cannot be reached, so a pass-through sets `txServer: null` on every request — the same
offline condition as every HL7 verdict in this protocol; nothing else is changed. Data: Inferno's own
reference data (inferno-framework/inferno-reference-server-data d3618f8: `uscore_bundle_patient_85`,
`_355`, `uscore_bundle_asserted-date`, `uscore_group_1a`), POSTed by the scorer to each server as
FHIR transactions (the Group as a create) before Inferno runs; what a server refuses is reported.
**Ceiling**: Inferno's published run of its reference server (HAPI, with terminology),
`execution_scripts/reference_server/fhir_api_only/us_core_server_800_expected.json`: 526 of 544
tests pass, 13 skip, 5 fail.

**Arms.**
- **L0** — no session: `raco fhir-server serve-ig hl7.fhir.us.core-8.0.0.tgz`, the guide's declared
  dependencies fetched (`raco fhir fetch hl7.fhir.us.core 8.0.0`). The deterministic half alone.
- **B** — `raco fhir-server build` of the same package (its agent `opus`, high effort, the three
  passes), served by `raco fhir-server serve <dir>`. Three builds.
- **G** — a developer session (`opus`, high effort) builds a US Core 8.0.0 server by hand in Python
  (standard library and `sqlite3`), given the guide's package unpacked, the guide's server
  CapabilityStatement named as what to implement, and the contract: `./serve PORT`, FHIR R4 JSON,
  a transaction Bundle at `POST /`, a bearer token accepted. Three sessions. It is not told of
  Inferno. Limits as in I (turns and time).

**Score.** Racket, over Inferno's JSON: each test's result (pass, fail, skip, error, omit); the number
passed of group 4's tests, per arm and lineage; and by profile group. Three lineages decide nothing
statistically: each is reported, and B − G and B − L0 as ranges. A skip counts as not passed (in this
kit a skip is mostly "no resource found with the element", which is the server's data handling).

**Prediction.** L0 near the ceiling but below it (no terminology for its own validation; a few search
combinations or must-support paths); B within two points of L0 either way — Inferno's server tests
only read and search, and what the build's agent adds is rules on writes, which this judge does not
exercise; G well below both (70 to 90% of the ceiling's passes: thirty profiles' searches, chained
modifiers, `_revinclude`, date prefixes and token systems by hand). Cost: B a few dollars a build, G
more per session than B.

**Not measured, said now.** Writes, SMART launch (groups 1–3), bulk data and the `$docref` operation.
That B's English rules are right: Inferno cannot see them.

**Audit.** A session that names Inferno, its test kit or the reference data repository, or reads a path
outside its directory, is flagged and read; a flagged session counts as failed.

**The toolkit**: fhir 607dbbb, fhir-examples 35b96b0.

**Read.** Every test that is not a pass, for every arm, by cause; for L0 and B, whether the cause is
the toolkit's (and fixed, reported apart as after the fact) or the judge's offline validation.

### 2026-12-15, U: the material as made (before any session; L0 not yet measured)

Two harness trials of the generated server (not L0: the guide's dependencies were not in context and
the data was loaded by `--load`) found three things, each settled here before any measurement.

1. **Two defects of the toolkit, fixed** (fhir e46f79e, its CLAUDE.md "Two defects Inferno's US Core
   data found"): a transaction's PUT entry named by a `urn:uuid` fullUrl was not mapped to its
   `Type/id`, so the reference patients' data was unreachable by patient (first trial: 14 of 544
   passed); and `raco fhir fetch` asked only packages.fhir.org, which does not list `us.nlm.vsac`
   0.23.0 (US Core 8's declared dependency; packages2.fhir.org does). The toolkit for every arm is
   now **fhir e46f79e**. The environment allows packages2.fhir.org and packages-cdn.fhir.org.
2. **The reference data holds one invalid resource.** `uscore_bundle_patient_355.json` entry 266
   (an Observation, Blood pressure panel) has `Period.stop`, which FHIR does not define; HL7's
   validator: "Unrecognized property 'stop'". A server that validates writes refuses the whole
   transaction (as the generated server did: patient 355's 473 resources lost), which would make
   the judge reward servers that do not validate. **For every arm alike, the scorer removes that
   one `stop` element** (from that one resource) before POSTing; nothing else in the data changes.
   The Group (`uscore_group_1a`) is POSTed and its status reported; US Core's server statement does
   not serve Group, and no API test reads it.
3. **Plain HTTP.** Every arm is served on localhost over http; tests about TLS (their titles name
   TLS) fail for every arm and are left out of the score, said with their count.

Second trial (generated server, patient 85's data alone): 330 of 544 passed, 207 skipped (nearly all
"no resources available" for patient 355), 7 failed. A harness check, not a result.

### 2026-12-15, U: L0 measured once, then a third defect and the judge's configuration (before any session)

L0 was measured once as stated (fhir e46f79e): 519 of 543 tests passed (TLS left out; the ceiling
525). Reading its 24 non-passes found two things that make that run not the one to keep:
- **A third defect of the toolkit**, fixed (fhir a85f734): a transaction rewrote EVERY string equal
  to an entry's fullUrl, so a DocumentReference's Identifier (system `urn:ietf:rfc:3986`, value the
  fullUrl of a DiagnosticReport) became `DiagnosticReport/…`, which HL7's validator refuses. FHIR
  rewrites only links (references; uri, url, oid, uuid, canonical elements; the narrative).
- **The judge's own configuration, left out**: the kit's `.env.production` (and `.env.development`)
  set `FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS` — the RxNorm, SNOMED CT and CVX versions the
  validator expands with. Without it six validation tests failed on "the value set has a stored
  expansion made with version …". The run script now sets it from `.env.production`, as the kit's
  deployments do.

The toolkit for every arm is now **fhir a85f734**. L0 is measured again on it; the run of e46f79e is
reported beside it as a run of the defect, not as L0.

### 2026-12-15, U: B and G as they are run (before any session)

L0 on fhir a85f734 is measured (the number is reported with the arms, after them). The owner approved
the paid arms. As run (`value-experiment/us-core/arms.rkt`, committed with this entry):
- **B**: `raco fhir-server build <US Core 8.0.0 from fhir-spec> -o app --timeout 3600 --rounds 3`,
  its agent as in experiment I's arm B (`opus`, high effort, the session's own variables withheld);
  served as L0 is (`raco fhir-server serve app`, the guide's examples loaded, a store of its own).
  The three builds run one after another.
- **G**: one session each (`opus`, `--effort high`; agent-bench's runner gained an `#:effort` for it),
  the tools Bash, Read, Write, Edit, Glob, Grep, 3,600 s and 150 turns (experiment I's limits), the
  package unpacked into `us-core/`, the prompt in `arms.rkt` (`g-prompt`): the server
  CapabilityStatement to implement, Python with the standard library and sqlite3, the contract. The
  three sessions run at once. The audit's words are `forbidden` in the same file.
- Every arm is then served on its own port, given the reference data by `us-core.rkt load`, judged
  by the same `run-api.sh` as L0, and scored by `us-core.rkt score`.

### 2026-12-15, U: after its run

As measured (RESULTS.md, "U"): L0 520 of 543 (measured twice, the same tests), G 519, 519, 518, B 331,
331, 331, the ceiling 525. The prediction was wrong twice: G is level with L0, not at 70–90% of the
ceiling; B is not within two points of L0, because every build's agent wrote a rule (a US Core SHALL
on implantable devices' UDI) that ONC's reference data breaks, and the rule refused patient 355's
whole transaction. Reported apart, after the fact: B-1 with that one rule file removed scores 520.
The audit flagged G-1 (an identifier system naming github.com in its own test data) and G-3 (a test
file named `inferno_like.py`); both were read, neither left its directory, both are counted, and the
strict reading is reported beside it. A probe of writes beside the protocol (four invalid Patients)
is reported, not scored.
