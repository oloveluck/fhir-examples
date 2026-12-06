# How to describe agentfhir beside the alternatives

Written 2026-12-06 from the two passes of this comparison (RESULTS.md, RESULTS-2.md) and the
owner's own experiments (`../../value-experiment/RESULTS.md`). Every claim below names the
measurement it rests on. Where the evidence is against a claim, that is said, because a claim
someone can disprove in an afternoon costs more than it earns.

## In short

- **Lead with validation.** It is the one place where agentfhir is far ahead of every other
  Python library on evidence that holds up: 98.1% agreement with HL7's own validator on two
  guides it had never seen, against 79.8% for the next library, with no Java. It is also the job
  Python developers say they cannot do today.
- **Second: one package for the whole specification.** Nobody else on PyPI does validation,
  FHIRPath, terminology, FSH, the mapping language, CQL and SQL on FHIR views together, and
  nothing else found compiles FSH from Python at all.
- **Third, and worded carefully: for agents.** What is proven is the feedback (a refusal that
  says where), the size of what a model reads and writes, and end-to-end benchmark results. What
  is NOT proven is that an agent is more often right with these tools than with REST and Python.
  The owner's own controlled experiments say it is level.
- **Do not lead with speed or with analytics.** It is slower for one small call, slower to
  start, and fhir4ds is as right on views.
- **It cannot be marketed yet: it is not on PyPI.** That is the first thing to change.

## Who a Python developer already has

| what they need | what they reach for | how big | where agentfhir stands |
|---|---|---|---|
| typed resources | fhir.resources | 2.6M downloads a month | works WITH it: its objects go into every call. Do not position against it. |
| talking to a server | fhirclient, fhirpy | 377k, 235k | not a client; complementary |
| FHIRPath | fhirpathpy | 149k | more of the suite (933 against 796 of 934); slower per small call |
| validating against a guide | HL7's Java validator behind a wrapper | — | this is the opening |
| analytics (views, CQL) | fhir4ds (AGPL), Pathling (Spark, Java) | small | level on views; MIT; no JVM |
| "FHIR for AI agents" | HealthChain (232 stars), FHIR MCP servers | small | they have no profile validation; that is the wedge |

Everything except the first four rows is a small, young field (most under 67k downloads a month,
tens of stars). The crowd is at fhir.resources, and its users have been told by its maintainer
that there is "no support for profile validation built-in".

## What can be said, with what behind it

**1. Validation against an implementation guide, as HL7's validator decides it, without Java.**
- Evidence: RESULTS-2.md, 2. QI-Core 6.0.0 and CH Core 6.0.0, 1,815 published and changed
  examples, HL7's verdicts committed first, each library asked once, agentfhir never tuned on
  either guide. agentfhir 1,780 (98.1%), fhir.resources 1,449 (79.8%), pyfhircheck 1,172
  (64.6%), fhircraft 788 (43.4%; 88.9% of the 886 it could decide). agentfhir refused no
  resource HL7's validator accepts.
- Words that hold: "Agrees with HL7's Java validator on 98% of 1,815 test resources from two
  implementation guides it had never been run on, and rejected nothing the reference accepts.
  The next Python library: 80%."
- Say with it: offline (no terminology server, as the reference was run); two guides; single
  changes of five kinds. On US Core, where it has been held to the reference, 99.5%.
- Do not say: "equivalent to the HL7 validator", "100%", or the US Core number without saying it
  was tuned there.

**2. An error says where.**
- Evidence: RESULTS-2.md, 3. Of 978 invalid resources, agentfhir's report carries a location at
  the changed element for 905 (92.5%); HL7's validator 814 (83.2%; 97.2% counting a name in the
  message), pyfhircheck 421, fhir.resources 609, fhircraft 393.
- Words that hold: "Every problem comes back as one line with its place. On 978 invalid
  resources, 92% of reports point at the exact element that was wrong."
- This is the claim that connects validation to agents: a model can only repair what it is told
  about, at a place it can find.

**3. The whole specification in one package.**
- Evidence: RESULTS.md's coverage table; the survey (RESULTS-2.md, 5): no Python package found
  that compiles FSH; profile validation elsewhere is partial or a Java sidecar.
- Conformance, each from the suite's owner: FHIRPath 933 of 934 (HL7, R4), SQL on FHIR 144 of
  144, terminology 601 of 601 (tx-ecosystem), CQL 1,820 of 1,823 (cqframework), the mapping
  tutorial 37 of 37.
- Words that hold: "FHIRPath, validation, terminology, FHIR Shorthand, the mapping language, CQL
  and SQL on FHIR views in one install, each held to its official test suite."
- Do not say "the only" without "that we found".

**4. Installs like a Python package; no Java, Node or Racket.**
- Evidence: RESULTS-2.md, 4. An 81 MB wheel with no dependency, installed in a second, the same
  933 of 934 with nothing else on the machine. HL7's validator took about 20 s to load a guide
  before its first verdict (1 min 46 s the first time) and then 25 to 200 ms a resource;
  agentfhir validates a US Core resource in 2.4 ms after a 1.3 s start.
- Not true until it is published.

**5. Quickest where there is work to do.**
- Evidence: one expression over 5,000 Patients in one call 51 ms (fhirpathpy 66, fhir4ds 77); a
  view over 5,000 loaded Observations 76 ms, 7 ms asked again (fhir4ds 141); validation 2.4 ms
  against 6.3 and 14.1.
- Always with the other half: one small FHIRPath question is 0.11 ms here and 0.015 ms in
  process elsewhere, and a first answer takes about a second.

**6. MIT.** fhir4ds, the nearest on analytics, is AGPL-3.0 or a commercial licence. A fact, not
an argument; say it once in a table.

**7. Checked, traced writes** (staging against profiles, a Provenance for every commit, FSH
changes of 26 tokens where the JSON is 535). Measured in the fhir repository's notes, not in this
comparison; no alternative here does it, so there is nothing to compare with.

## What must not be said

- **"Agents are more accurate with agentfhir."** The owner's controlled comparison (experiment
  M: same model, same harness) found the reading tools level with a plain REST server and
  Python (125 and 126 of 150). B and C found no significant difference on writing and computing.
  The route as a whole won once, narrowly (J), and lost once before fixes (N).
- **"Fastest."** Not for the commonest call.
- **"Better at analytics than fhir4ds or Pathling."** Views are a tie; Pathling was not run.
- **"Pure Python" or "no dependencies"** without saying a compiled engine is inside the wheel.
- **Benchmark results as a comparison with other agents.** MedAgentBench 300 of 300 and
  FHIR-AgentBench 1,203 of 1,203 in scope are real and reproducible, and far above the numbers
  in those benchmarks' papers, but they were reached by tuning on the benchmarks' own training
  and development questions with a newer model. Present them as "what an agent built on this
  reaches, and at what cost in tokens", with the method, never as "beats".

## Who to speak to first

1. **Python teams who must validate against a guide** (US Core, QI-Core, national cores) in a
   pipeline or CI and do not want a JVM. The pain is documented, the alternative is a sidecar,
   and the advantage is measured on guides they can name. One command should be the whole pitch:
   `pip install agentfhir`, three lines, the error at its line.
2. **People building LLM applications on FHIR.** Their real problem is a model writing invalid
   or wrong-profile resources. Offer: a validator in the loop that says where (claim 2), pydantic
   classes and JSON Schema made from a profile for structured output (216 of 216 US Core
   examples round trip; fhircraft 197), and an MCP server that stages and validates before it
   writes. Against HealthChain and the MCP servers the line is simple and true: they pass
   requests to a server; this checks what the model wrote against the guide first.
3. **Authors of guides and measures who live in Python** (FSH, CQL, maps without Node or Java).
   Smaller audience, no competitor at all.

Analysts who want tables are a later audience: the product is good there, the lead is not.

## One sentence, three proofs

> **agentfhir: the FHIR specifications as one Python package. Validate against any
> implementation guide with the verdicts HL7's own validator gives, and no Java.**

- 98% agreement with HL7's validator on guides it had never seen; the next Python library, 80%.
- 92% of its error reports point at the exact element.
- FHIRPath 933/934, SQL on FHIR 144/144, terminology 601/601, CQL 1,820/1,823: one install.

For the agent audience, the same facts in their order:

> **Give your agent a FHIR validator it can read.** Every problem is one line at its place;
> profiles become pydantic classes and JSON Schema; writes are staged, checked and traced.

## The name

"agentfhir" promises the thing that is least proven and hides the thing that is most. That is
workable if the first screen of the README proves the validator and then says why that is what an
agent needs. It is not workable if the first screen claims agents do better. Keeping the name
and changing the opening costs nothing; the opening today ("A FHIR implementation designed for
agents … six languages") asks a reader to care about languages before they have a reason to.

## Before saying any of it loudly

1. **Publish to PyPI.** The name is free, the wheel builds and passes its tests installed clean,
   and the workflow has a publish job that has never run. Until then every claim above ends in
   "if you build it yourself".
2. **Validate resources inside a Bundle against the profiles the Bundle names.** 33 of the 35
   misses on the fresh guides are this one gap (CH Core's document profiles). Closing it would
   put both unseen guides at the reference's verdicts but for two cases.
3. **Start-up.** 1.3 s from the wheel is the first thing a newcomer feels; the fhir notes
   already describe the layout that starts in 0.4 s.
4. **Put the comparison where a reader can run it**: one page on the docs site with the tables
   of RESULTS-2.md and the commands. The Python README's own table still shows the first, narrower
   run and the older fhirpathpy.
5. **Get listed where implementers look**: the SQL on FHIR implementation registry (144 of 144
   would sit beside Aidbox and fhir4ds; this toolkit is not there), HL7's lists of FHIRPath and
   validator implementations, an announcement on chat.fhir.org with the validation table.
6. **Say what is inside.** Healthcare buyers ask what a binary in a wheel is. One paragraph: the
   engine is open source in the same repository, the wheel is built by a public workflow from
   pinned commits, and nothing leaves the machine.
7. Smaller: an unknown element is reported twice; a build that embeds an uncompiled module
   starts three times slower and says nothing (RESULTS-2.md, 4); no Windows wheel (a limit to
   state, since many analysts are on Windows).

## Against each alternative, in a line

- **fhir.resources**: keep it; agentfhir checks its objects against the guide it cannot know.
- **fhirpathpy**: enough for simple paths in process; agentfhir when you need the rest of the
  suite (138 of 934 tests fail there) or an error for a misspelt element.
- **fhircraft**: the same ambition in pure Python and MIT; today its classes do not build for 8
  of 21 profiles of the two fresh guides, and it agrees with HL7's validator on 89% of what it
  does decide.
- **pyfhircheck**: refuses 44% of valid resources on the fresh guides.
- **fhir4ds**: choose it for CQL-as-SQL at scale in DuckDB if AGPL suits you; it does not
  validate, compile FSH or map. Equal on views.
- **Pathling**: choose it if you already run Spark.
- **HL7's Java validator**: the reference, and what agentfhir is measured against. Keep it for
  the last 2% and for terminology servers; use agentfhir where a JVM and a twenty-second load
  do not fit.
- **FHIR MCP servers**: they reach a server; pair one with agentfhir's checks, or use
  agentfhir's own MCP server over a store.
