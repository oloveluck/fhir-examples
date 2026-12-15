# Results

## M. The toolkit's tools against the harness alone (2026-11-22)

The comparison of the protocol's amendment, run as stated there: one pass of each arm over the
150 questions of `agent-bench/fab/test-heldout-150.json`, which neither arm (nor the workspace
and MCP arms whose tools the toolkit's arm uses) had been run on; the same harness (the tools of
one process, no shell, the same system prompt, the same `python` and `answer` tools); the data
alone; the benchmark's own grader.

```
$ racket value-experiment/analysis.rkt fab toolkit=<m-mcp-tools> harness=<m-rest-tools> tables=<fab-tables19-held-a>
toolkit against harness, 150 tasks both ran
  right           toolkit 83.3%, harness 84.0%
  difference      -0.7 points (95% interval -4.0 to +2.7); McNemar p = 1.0
  input tokens    toolkit's are 0.85 of harness's (95% interval 0.69 to 1.05)
  verdict         no difference shown, and a clear null (the intervals are inside the protocol's bounds)
  by task         right under both 122, under toolkit only 3, under harness only 4, under neither 21
  a toolkit session: input tokens 25.5k (median 15.8k, 90th percentile 45.2k), output tokens 553, 3.4 tool calls, 7.9 s
    its calls: 254 query search, 150 answer, 62 describe, 30 query sql, 18 query find, 3 query fhirpath
  a harness session: input tokens 29.9k (median 17.7k, 90th percentile 62.1k), output tokens 736, 3.6 tool calls, 8.1 s
    its calls: 212 get, 174 python, 150 answer
tables on the same tasks (150 of them run): right on 148, 10.0k input tokens a task; of the 21 neither arm is right on, right on 19
```

| | the toolkit's tools (`mcp-tools`) | the harness alone (`rest-tools`) |
|---|---|---|
| right, as scored | 125 of 150 | 126 of 150 |
| input tokens a question, mean (median; 90th percentile) | 25.5k (15.8k; 45.2k) | 29.9k (17.7k; 62.1k) |
| output tokens | 553 | 736 |
| tool calls a question | 3.4 | 3.6 |
| seconds | 7.9 | 8.1 |
| citations: precision, recall | 0.92, 0.78 | 0.90, 0.79 |

Every figure here is printed by committed Racket: the comparison, the questions by arm, the
sessions' costs and calls and the third arm by `analysis.rkt` (above), the citations by
`agent-bench/report.rkt` from the benchmark's own grader. (The 90th percentiles and the
toolkit's calls a question were first written from a scratch script as 45.4k, 65.1k and 3.5; they
are `analysis.rkt`'s now, whose percentile is stated in its `quantile`.)

**The answer to the question asked: no.** For answering questions of a patient's record, the
toolkit's reading tools through MCP (search with digested rows, `find`, the census, SQL over the
search indexes, the reading card) add no significant value over an agent that has a plain FHIR
REST server and Python in the same harness. They are equally right — the interval excludes a
difference of 5 points either way — and the toolkit's 15% fewer input tokens is not shown to be
a difference (the ratio's interval reaches 1.05) and is far from the two thirds the protocol
asks. By the protocol, a clear null ends M: no extension, and no tuning of the harness arm
(which was the untuned one).

What the agents did: with the toolkit, 254 searches, 62 describes, 30 SQL statements, 18 finds
and 3 FHIRPath queries; with the harness alone, 212 GETs and 174 Python programs. The two miss
mostly the same questions: 122 right under both, 3 under the toolkit only, 4 under the harness
only, 21 under neither.

**Where a difference does lie, and what it is not yet evidence of.** The `tables-tools` arm,
run earlier on these same 150 questions, has 148 right at 10k input tokens, and is right on 19
of the 21 that neither arm here answers. That arm differs from both in three things at once:
the benchmark's relational schema defined over the store as views (the toolkit's doing), an
example query of the question's kind from the benchmark's training split, and checks read from
that split. M does not say which of the three carries it; the protocol's A1 (a general-route
arm prepared from the same training material, and SQL on the original relational database as
the ceiling) is the comparison that would.

So, of what the toolkit claims for an agent, what is measured stands as follows.

| claim | measured |
|---|---|
| generic reading tools beat REST and Python | no: level (this result) |
| writing in a language costs fewer tokens than writing the JSON | yes: a profile at half the tokens for the same facets; a change as rules 26 tokens, as a JSON Patch 50, whole 535 (`results/2026-11-16-dsl-vs-json.md`) |
| writing in a language is more often right | no: level on profiles (1427 and 1431 of 1431) and on edits (60 of 60 every arm) |
| tables defined over the store make questions answerable | 148 of 150 here, but not separated from the training examples given with them |
| checked writes are safer | not measured (the protocol's B) |

Not covered by M: writing data, computing over a population, MedAgentBench, and the same tools
from a shell.

An earlier start of the run was discarded: the REST server had stopped before it began, and
the first sessions of the harness arm could reach no data. The run script checks the server
before and after each arm since.

## S. Narrative first against spec first (2026-11-22)

The protocol's second amendment, run as stated there. Four clinical quality measures published
by their steward, each described two ways by that steward: the English narrative of its Measure
resource, and its CQL. Five independent implementers for each measure and description wrote a
Python function from it (40 sessions, one model, the same tools, prompt, terminology, sample
patients and contract). Each function was run over the measure's test cases that were not in
its sample (151 of the authors' 190) and held to the authors' expected results.

The scoring is Racket (`spec-first.rkt score`): it reads each case and its expected result from
the measure's published test cases, decides what an answer must look like, what counts as yes,
how long a patient may take, and whether the answer is the expected one. An implementation is a
Python function, so one thing is Python: `call-measure.py`, 40 lines that load the function,
call it for the patient given and pass back what it returned or raised. (The run was first
scored through the implementers' `try.py`; scored again this way, all 1,900 case results of
the 40 implementations are the same, and so are the report and the list of misses.)

```
$ racket value-experiment/spec-first/spec-first.rkt report <run>
implementations: 20 from the narrative (N), 20 from the specification (S)
held-out cases: 151

measure    N right (each implementer)          N agree  S right (each implementer)          S agree
breast  93.5% 91.3% 87.0% 87.0% 84.8%  73.9%  97.8% 97.8% 100.0% 97.8% 97.8%  97.8%
cervical  91.3% 91.3% 91.3% 91.3% 91.3%  100.0%  100.0% 100.0% 100.0% 100.0% 100.0%  100.0%
pressure  91.7% 93.8% 97.9% 97.9% 97.9%  89.6%  100.0% 97.9% 100.0% 100.0% 100.0%  97.9%
diabetes  97.1% 94.1% 97.1% 97.1% 94.1%  97.1%  97.1% 97.1% 97.1% 97.1% 91.2%  88.2%

right        N 93.0%, S 98.4%: S − N = +5.4 points (95% interval +2.1 to +9.3; permutation p = 0.0)
agreement    N 88.1%, S 96.0%: S − N = +7.9 points (95% interval +2.6 to +13.2)
every case   implementations right on every held-out case: N 0 of 20, S 10 of 20
cost         an implementation: N 139.1k input and 9.2k output tokens, 8.3 turns, 55 s; S 250.1k and 13.9k, 12.6 turns, 84 s
verdict      the specification's implementers are right more often (the protocol's "significant value")
```

| the measure described as | right, held-out cases | implementers giving the same answers | implementations right on every case |
|---|---|---|---|
| its English narrative, implemented by hand (N) | 93.0% | 88.1% of cases | 0 of 20 |
| its CQL, implemented by hand (S) | 98.4% | 96.0% of cases | 10 of 20 |
| its CQL, executed (X: this toolkit's engine, no model) | 99.3% (150 of 151) | one answer by construction | — |

**The hypothesis holds on these four systems.** Implementers given the formal specification
are right more often than implementers given the English (5.4 points, the interval 2.1 to 9.3;
in 20,000 shuffles of the arm labels within measure none gave a difference as large) and agree
with each other more often (7.9 points, 2.6 to 13.2). It meets the protocol's bar, narrowly: 5
points with the interval above zero. No implementation from the narrative got every held-out
case right; half of those from the specification did.

**What the English left open** (`results/2026-11-22-misses.txt` lists every case by its
authors' name). Two kinds of failure, and the second does not show as disagreement:

- *Implementers read it differently.* Breast cancer screening's exclusions (frailty with
  advanced illness, hospice, a nursing home): the five narrative implementers agree on 74% of
  the cases. "Taking dementia medications during the measurement period or the year prior",
  "an indication of frailty", "living long term in a nursing home" each became different code.
- *Implementers read it the same way, and it is not what the measure means.* On four cases all
  five narrative implementers gave the same wrong answer. "A visit during the measurement
  period": the CQL says which encounter statuses are a visit (`finished`, `arrived`, `triaged`,
  `in-progress`, `onleave`); four of the five took a visit to be a finished one, the fifth a
  finished or in-progress one, and a woman whose encounter is `arrived` is out of every one's
  initial population. "Advanced illness diagnosis during
  the measurement period or the year prior": the CQL says the diagnosis *starts* in that
  window; all five counted a condition that began the day before it and was still active.
  Nothing in the narrative decides either, and agreement among readers does not reveal it.

**What the specification did not fix by being read.** The spec arm's own misses are
translation slips, not open questions: four of five missed that an order marked
do-not-perform is not an order (the CQL says so, through a function two libraries away in
130 KB of text). The specification executed does not make that mistake. The rest of the spec
arm's misses are mostly one oddity of the test data: two diabetes cases whose result is
exported as a concept where the case's own description gives a number. No single reading of
such a result gets both cases, each spec implementer got one of the two wrong, and so does
the executed CQL (its one miss in 151). So the order is narrative 93, specification
read 98, specification run 99: most of the gain is in what is written down, the rest in not
re-implementing it.

**What it costs.** A specification is longer than its narrative: an implementer from the CQL
read 250k input tokens against 139k and took 84 s against 55. That is the price of the
description once, to an implementer; a system that executes the specification pays neither.

**What this does not show.**

- Four measures of one kind, one model, five implementers each. The interval is about these.
- The bar is met at 5.4 against 5: a result to repeat on other systems before leaning on it.
- The measures are public. A model that has read the CQL may recall it under the narrative arm
  (which works against the difference found), or under both.
- It compares descriptions, not ways of working: nothing here says an agent given this
  toolkit's tools does a task better (M above says it does not, for reading). It says a system
  whose source of truth is a formal specification is built more consistently and more correctly
  than one whose source of truth is prose, and that the same specification run is better still.

## D. The definition as the implementation (2026-11-22)

The protocol's third amendment, run as stated there. Three clinical calculator operations — an
eGFR equation, a corrected QT interval, an anion gap — each written by an agent that has not
seen this toolkit, in four versions (as first published, then a new required input, an input
constrained, an output changed), with 752 test requests; a second agent, given the requests
alone, decided every one again and left four undecided, which were dropped. Five implementers
for each operation and arm built a server and, in three later sessions, brought it up to each
change: 30 lineages, 120 sessions, one model. Each of the 120 servers was started and sent the
requests of its version that its implementer had not been shown (549 over the three operations:
146, 254 and 149 a lineage).

```
$ racket value-experiment/definition-first/definition-first.rkt report <run>
lineages: 15 declared in the capability language (L), 15 by hand in Python (G); four sessions each
requests scored: 549 (v1 111, v2 137, v3 157, v4 144)

operation version  L right (each lineage)              G right (each lineage)
a v1  90.6% 90.6% 90.6% 90.6% 90.6%    100.0% 100.0% 100.0% 100.0% 100.0%
a v2  89.5% 89.5% 89.5% 89.5% 89.5%    100.0% 100.0% 100.0% 100.0% 100.0%
a v3  92.1% 92.1% 92.1% 92.1% 92.1%    100.0% 100.0% 100.0% 100.0% 100.0%
a v4  92.1% 92.1% 92.1% 92.1% 92.1%    100.0% 100.0% 100.0% 100.0% 100.0%
b v1  91.5% 91.5% 91.5% 91.5% 91.5%    100.0% 100.0% 100.0% 100.0% 100.0%
b v2  96.7% 96.7% 96.7% 96.7% 96.7%    100.0% 100.0% 100.0% 100.0% 100.0%
b v3  93.8% 93.8% 93.8% 93.8% 93.8%    100.0% 100.0% 100.0% 100.0% 100.0%
b v4  94.0% 94.0% 94.0% 94.0% 94.0%    100.0% 100.0% 100.0% 100.0% 100.0%
c v1  93.8% 93.8% 93.8% 93.8% 93.8%    100.0% 100.0% 100.0% 100.0% 100.0%
c v2  100.0% 97.4% 97.4% 97.4% 97.4%    100.0% 100.0% 100.0% 100.0% 100.0%
c v3  100.0% 94.9% 94.9% 94.9% 94.9%    100.0% 100.0% 100.0% 100.0% 100.0%
c v4  100.0% 97.4% 97.4% 97.4% 97.4%    100.0% 100.0% 100.0% 100.0% 100.0%

right, every version    L 94.0%, G 100.0%: L − G = -6.0 points (95% interval -8.1 to -4.1; permutation p = 0.0)
right, after a change   L 94.5%, G 100.0%: L − G = -5.5 points (95% interval -7.8 to -3.4; permutation p = 0.0)
right, as first built   L 91.9%, G 100.0%: L − G = -8.1 points (95% interval -13.5 to -3.6; permutation p = 0.0)
  requests that conform                  L 100.0%, G 100.0% (320 requests)
  a required input missing               L 100.0%, G 100.0% (32 requests)
  an input more times than its maximum   L 100.0%, G 100.0% (37 requests)
  a value under a key of another type    L 22.8%, G 100.0% (43 requests)
  a code outside its binding, or a rule  L 100.0%, G 100.0% (117 requests)
  requests about the change              L 99.5%, G 100.0% (184 requests)
after the fact: without the values under another type's key
                        L 100.0%, G 100.0%: L − G = +0 points (95% interval +0.0 to +0.0; permutation p = 1.0)

input tokens, a lineage      L 512.6k, G 208.7k: L/G = 2.46 (95% interval 2.24 to 2.66)
input tokens, the changes    L 405.7k, G 141.4k: L/G = 2.87 (95% interval 2.51 to 3.2)
input tokens, the build      L 106.9k, G 67.3k: L/G = 1.59 (95% interval 1.41 to 1.81)
a lineage, L and G: output tokens 8.4k and 5.9k; seconds 100 and 49 (the changes 74 and 25); model turns 35.13 and 20.2
  the session of v1, L and G: input tokens 106.9k and 67.3k; model turns 7.53 and 7.33; seconds 26 and 25
  the session of v2, L and G: input tokens 103.3k and 43.5k; model turns 7.53 and 3.93; seconds 21 and 8
  the session of v3, L and G: input tokens 233.6k and 52.2k; model turns 14.33 and 4.87; seconds 38 and 9
  the session of v4, L and G: input tokens 68.7k and 45.6k; model turns 5.73 and 4.07; seconds 14 and 8
  input tokens a session, a, L and G: v1 92.2k and 65.8k; v2 112.3k and 41.1k; v3 98.4k and 46.8k; v4 69.7k and 46.3k
  input tokens a session, b, L and G: v1 110.1k and 67.3k; v2 66.9k and 42.8k; v3 54.4k and 63.4k; v4 64.2k and 45.0k
  input tokens a session, c, L and G: v1 118.4k and 68.7k; v2 130.8k and 46.7k; v3 548.1k and 46.5k; v4 72.3k and 45.5k
the implementation, L and G: 48 and 106 lines at the end; 23 and 18 lines touched by the three changes
servers that did not start: L 0 of 60 stages, G 0 of 60
lineages right on every request: L 0 of 15, G 15 of 15

verdict, every version   the declared servers are right less often
verdict, after a change  the declared servers are right less often
```

| | declared in the capability language (L) | by hand in Python (G) |
|---|---|---|
| requests answered as the definition and the statement say | 94.0% | 100.0% |
| … after a change to the definition | 94.5% | 100.0% |
| lineages right on every request | 0 of 15 | 15 of 15 |
| input tokens, a lineage (the build; the three changes) | 513k (107k; 406k) | 209k (67k; 141k) |
| seconds of sessions, a lineage | 100 | 49 |
| the server, lines | 48 | 106 |

**The hypothesis does not hold, and the result goes the other way.** The servers built by hand
answered every request of every version as the definition says, in all fifteen lineages. The
declared servers were right less often (6.0 points, the interval 4.1 to 8.1) and cost two and a
half times the input tokens. The prediction — level when first built, apart after the
definition changes — was wrong on both counts: the arms were apart from the first build, the
other way, and no change made a hand-built server fall behind its definition.

**Where the declared servers failed: one kind of request, and it is the toolkit's doing.**
Every miss is a value sent under the key of another type than the definition declares
(`valueString` where a decimal, an integer, a code or a date is declared): 43 of the 549
requests, of which the declared servers refused 23%. The capability runtime reads a POSTed
Parameters the way it reads a GET query, where every value is text, and converts it — so
`"valueString": "1.2"` for a decimal input is taken as 1.2 and answered 200. The implementer
has no say in it: the check runs before the handler, and the handler is given the converted
value. On everything else the declaration is meant to give — a required input missing, an
input given too often, a code outside its binding, a rule of the statement, the outputs after
each change — the declared servers were right on every one of the other 506 requests, in every
lineage. So were the hand-built ones.

**Why the declared route cost more.** Not the build (107k tokens against 67k: the guide is
read once) but the changes: 406k against 141k, and most of that is one session of one
operation. The anion gap's third version changed an input from a decimal to a Quantity; that
session took 548k tokens declared and 46k by hand. The guide says how to *answer* a Quantity
and nowhere how a handler *reads* one: four of the five implementers of that operation printed
the value and took it apart with regular expressions. One of them had also noticed the
wrong-type requests among its examples and got them right from the second version on, by
printing the whole request and parsing that. The other change sessions cost the declared arm
from a little less to nearly three times the hand-built one's (54k to 131k against 41k to
63k): the guide is read again by each new session.
No session read outside its directory (the audit found nothing in 120 sessions).

**What the declaration did buy.** Half the code (48 lines against 106), and the server
publishes the definition it implements. Neither is something the suite scores, and neither
made the server more often right.

**What this says about the claim.** "The definition makes the implementation" is true of
this toolkit in the narrow sense that the declared checks ran and were right. It is not an
advantage an agent needs: a model writes those checks by hand, from the definition, correctly
and for fewer tokens, and keeps them right through three changes. And a check the framework
owns is a check the implementer cannot fix: where the framework was lenient, every server
built on it was wrong the same way, which is the other side of "by construction".

**What it does not show.** Calculators with flat parameters; operations over stored data,
with nested parameters or resources, are not covered, and the cost of hand-written checks
grows with the definition. One model, which writes far more Python than Racket. Fifteen
lineages an arm; the hand-built arm's 100% leaves no variance to estimate from, so its
interval is the declared arm's. The toolkit was used as it was at fhir `c587dcb` (and the
language repositories' commits of the same day); the two gaps this run found are fixed after
it, and that is reported apart, below.

### After the run: the two gaps closed, and the same servers scored again

Not part of D's result: the tasks had been seen by then. Reported because the servers are the
same 120 the implementers left, and nothing in them was touched.

- The capability runtime now holds a POSTed value to the type its key names (a `valueString`
  for a declared decimal, code or date, a `valueDecimal` for a declared Quantity, is a 400
  naming the key to send) and converts only what came as text in a GET query. Number kinds
  stay interchangeable, as FHIR leaves a server free to take them.
- A handler reads the parts of an input that is not one value with `field` and `fields`
  (`(field q 'value)`, `(field q 'code)`), and the guide has a tested example of an operation
  that takes a Quantity.

Scored again under that toolkit (`results/2026-11-22-report-after-the-fix.txt`), every
declared server answers every request as its definition says: 100.0% in all fifteen lineages,
level with the hand-built ones. The cost is the run's (the sessions happened before the fix),
so what the fix would do to the 548k-token session is not measured.

So D, read with what followed it: declaring an operation is not more often right than writing
it by hand, and was less often right while the framework had a leniency no implementer could
correct; with that closed the two are level, and the declared route costs an agent more
tokens, mostly reading the language's guide in every session. The experiment found no
advantage for the declared route. What it did was find two defects in it, which a suite
written by someone who had not seen the toolkit caught and its own tests had not.

## V-measure. Verifying against the source of truth: measures (2026-11-22)

The protocol's amendments "after D: V" and "V is every kind of artifact" state it. S's forty
implementations of four quality measures (twenty written from the narrative, twenty from the
CQL), each checked and corrected by three more agents — one that can only read what the
implementer had (R), one that also has the authors' expected answers for the sample patients
(T), one that can also run the measure's published CQL over any patient it writes and see the
four answers (O: cql's engine; nothing of the CQL's text beyond what the implementer had) —
and held to the authors' 151 held-out cases before and after. 120 sessions, one model, at most
60 turns each; no session's commands named anything outside its directory (the audit: 0
flags). The bar was set on the twenty written from the narrative: O above R by 5 points, the
interval above zero.

`racket verify.rkt report verify/results/2026-11-22-measure-run.json` (the scored run, kept as
one file), as printed:

```
implementations checked in every arm: 40 (20 written from the narrative, 20 from the CQL); held-out cases: 151

right on the held-out cases          before    after R    after T    after O
  all                                95.7%     96.0%      96.0%      96.1%
  written from the narrative         93.0%     93.6%      93.2%      93.0%
  written from the CQL               98.4%     98.4%      98.7%      99.2%
  breast                             93.5%     94.6%      93.5%      94.3%
  cervical                           95.7%     95.7%      95.7%      98.3%
  diabetes                           95.9%     95.9%      96.8%      95.3%
  pressure                           97.7%     97.7%      97.9%      97.3%

read (R): of 65 answers wrong before, 5 right after (7.7%); of 1445 right before, 0 wrong after
tested (T): of 65 answers wrong before, 6 right after (9.2%); of 1445 right before, 2 wrong after
oracle (O): of 65 answers wrong before, 31 right after (47.7%); of 1445 right before, 25 wrong after
implementations right on every held-out case: before 10; after R 10, T 10, O 17 (of 40)

read (R): said the implementation is right 22 times, and it was right on every held-out case 7 times; said errors remain 18 times (they did 15 times); no verdict 0
tested (T): said the implementation is right 17 times, and it was right on every held-out case 4 times; said errors remain 23 times (they did 17 times); no verdict 0
oracle (O): said the implementation is right 25 times, and it was right on every held-out case 12 times; said errors remain 10 times (they did 8 times); no verdict 5

written from the narrative: O − R = -0.7 points (95% interval -4.4 to +2.8; label swap p = 0.717)
written from the narrative: O − T = -0.3 points (95% interval -4.1 to +3.2; label swap p = 0.9307)
written from the narrative: T − R = -0.4 points (95% interval -1.9 to +0.7; label swap p = 0.6218)
written from the CQL:       O − R = +0.8 points (95% interval -0.8 to +2.6; label swap p = 0.061)
all:                        O − R = +0.1 points (95% interval -2.3 to +2.3; label swap p = 1.0)
all:                        O − T = +0.1 points (95% interval -2.5 to +2.6; label swap p = 0.9289)
all:                        T − R = -0.1 points (95% interval -0.9 to +0.7; label swap p = 1.0)

a session, read (R): 304.7k input and 5.3k output tokens, 12.2 turns, 45 s
a session, tested (T): 272.4k input and 4.6k output tokens, 11.0 turns, 40 s
a session, oracle (O): 2134.9k input and 35.4k output tokens, 43.0 turns, 265 s

verdict (written from the narrative, O against R)   no difference shown
```

**The bar is not met: no difference shown.** After an oracle's checker the implementations are
right as often as after a reader's (O − R: −0.7 points on those written from the narrative,
−4.4 to +2.8; +0.1 over all forty). The prediction (V's amendment: O clearly above R) was
wrong.

What the average hides is that the arms did very different things:

- **Reading and labelled samples changed almost nothing.** R fixed 5 of the 65 wrong answers
  and broke none; T fixed 6 and broke 2. A checker with nothing to run the measure on mostly
  re-reads the code and agrees with it (R said "right" of 22 implementations; 7 were).
- **The oracle's checkers found half of what was wrong, and broke nearly as much.** They fixed
  31 of the 65 wrong answers (48%), and the implementations right on every held-out case went
  from 10 to 17 of 40 (R: 10, T: 10). They also turned 25 right answers wrong, at seven times
  the tokens (2.1M input a session against 0.3M).

`racket verify.rkt broken verify/results/2026-11-22-measure-run.json` tells the 25 apart:

```
read (R): 0 answers right before and wrong after
tested (T): 2 answers right before and wrong after
  another patient of a measure where, for a sample patient, the specification executed does not give the authors' answer: 2, in 2 implementations (diabetes-S-1, diabetes-S-3)
oracle (O): 25 answers right before and wrong after
  the session was cut off at the turn limit (no verdict written): 8, in 1 implementations (pressure-N-3)
  the specification executed does not give the authors' answer for the patient: 8, in 8 implementations (diabetes-N-1, diabetes-N-2, diabetes-N-3, diabetes-N-4, diabetes-N-5, diabetes-S-2, diabetes-S-4, diabetes-S-5)
  another patient of a measure where, for a sample patient, the specification executed does not give the authors' answer: 4, in 4 implementations (diabetes-N-1, diabetes-N-2, diabetes-N-4, diabetes-N-5)
  neither: 5, in 3 implementations (breast-N-1, breast-N-3, pressure-N-1)
```

- **12 of the 25 are the oracle's own disagreement with the truth, copied.** On two of the
  diabetes measure's 43 patients the CQL executed says "not in the numerator" where the authors
  expect "in" (cql's own test names both: the published bundle holds the HbA1c value as a
  SNOMED concept where the case's description gives a percentage, so there is no number to
  exceed 9%). One of the two is a sample patient, so every diabetes checker with the oracle saw
  it; eight of the ten diabetes implementations were changed to agree with the oracle on the
  other, and four of those were made wrong on a similar patient besides. (The same
  disagreement is why T broke two answers: its checkers were shown the authors' answer for
  that sample patient, which the CQL they were given does not produce.)
- **8 are one session cut off.** Five oracle sessions reached the 60-turn limit and wrote no
  verdict; one of them left its implementation half-changed (pressure-N-3: eight answers).
- 5 are neither.

So, read plainly: **an executable source of truth is what lets a checker find errors at all**
— without one, checking was close to a no-op — **and it is trusted completely, so whatever it
gets wrong is written into every implementation checked against it.** Here its two wrong
answers of 190 (by the authors' labels; by the data, arguably the labels') cost as much as its
fixes gained. An oracle's value in verification is bounded by its own agreement with the truth
more tightly than its 150 of 151 suggests, because its errors are systematic and its checkers
generalise from them.

What this does not show: that the gain and the loss would balance on another artifact. They
balance here because the implementations were already 93% to 98% right (65 wrong answers of
1,510), so one copied disagreement outweighs many fixes. The profile part is run for that
reason on implementations that start much further from the truth.

Costs: `a session` lines above. Limits: four measures, one model, the twenty implementations
written from the CQL had 12 wrong answers among them to fix; a patient the checker writes is
not a patient the authors wrote, and the held-out cases reward only fixes that generalise.
Files: `verify/results/2026-11-22-measure-*`; the sessions' directories are not kept in the
repository (262 MB), the scored run is.

## V-profile. Verifying against the source of truth: conformance to a profile (2026-11-22)

The protocol's amendment "V-profile in full" states it, and the one after it what the trial
changed. Six US Core 9.0.0 profiles; 741 resources judged by HL7's reference validator (their 28
published examples, and 713 copies with one change each), 158 of them a sample and 583 held out.
Thirty implementations of `valid(resource)` in Python, five a profile, each written by an
independent agent in one session from the profile's published definition and what it rests on;
then each checked and corrected by three more agents: R reads, T has HL7's verdicts for the
sample, O can ask this toolkit's validator whether any resource it writes is valid (the verdict,
nothing else). 120 sessions, one model, at most 60 turns each; the audit found no session whose
commands named the network, the toolkit or HL7's validator; two wrote scratch files outside
their directory (one R, one O), which are kept and change nothing they were given.

`racket profile-verify.rkt report verify/results/2026-11-22-profile-run.json`, as printed:

```
implementations built: 30; checked in every arm: 30, of 6 profiles; held-out cases: 583
the oracle itself, on those held-out cases: 578 of 583 as HL7's validator (99.1%)

right on the held-out cases            as built   after R    after T    after O
  all                                  96.3%     97.3%      97.2%      97.7%
  patient                              100.0%     100.0%      100.0%      100.0%
  medicationrequest                    93.4%     94.1%      95.7%      94.5%
  organization                         93.1%     93.5%      94.9%      94.9%
  practitioner                         93.3%     100.0%      93.3%      100.0%
  condition-problems-health-concerns   96.0%     96.5%      97.9%      96.7%
  servicerequest                       99.3%     99.5%      99.3%      99.7%

read (R): of 109 verdicts wrong as built, 33 right after (30.3%); of 2806 right as built, 2 wrong after
tested (T): of 109 verdicts wrong as built, 27 right after (24.8%); of 2806 right as built, 0 wrong after
oracle (O): of 109 verdicts wrong as built, 48 right after (44.0%); of 2806 right as built, 5 wrong after
implementations right on every held-out case: as built 10; after R 13, T 10, O 13 (of 30)

read (R): said the implementation is right 21 times, and it was right on every held-out case 10 times; said errors remain 9 times (they did 6 times); no verdict 0
tested (T): said the implementation is right 21 times, and it was right on every held-out case 8 times; said errors remain 9 times (they did 7 times); no verdict 0
oracle (O): said the implementation is right 17 times, and it was right on every held-out case 6 times; said errors remain 13 times (they did 6 times); no verdict 0

O − R = +0.4 points (95% interval -0.3 to +1.2; label swap p = 0.1932)
O − T = +0.5 points (95% interval -0.5 to +2.3; label swap p = 0.9774)
T − R = -0.1 points (95% interval -1.9 to +1.2; label swap p = 0.991)

a session, build: 316.3k input and 16.6k output tokens, 17.2 turns, 114 s
a session, read (R): 451.7k input and 10.7k output tokens, 18.8 turns, 103 s
a session, tested (T): 497.8k input and 11.1k output tokens, 20.4 turns, 79 s
a session, oracle (O): 645.3k input and 14.3k output tokens, 24.5 turns, 109 s

verdict (O against R)   no difference shown
```

**The bar is not met: no difference shown** (O − R = +0.4 points, −0.3 to +1.2). The prediction
was wrong twice: the implementations as built were right on 96.3% of the held-out cases, not
75% to 90%, and the oracle's checkers ended 0.4 points above the readers', not 5.

What the arms did is V-measure's pattern, milder. Every arm fixed some of the 109 wrong
verdicts — reading 33, labelled samples 27, the oracle 48 — and the oracle's checkers broke
five right ones, four of them the same way as in V-measure:

```
read (R): 2 verdicts right as built and wrong after
  the definition executed does not give HL7's validator's verdict for the resource: 1, in 1 implementations (organization-3)
  neither: 1, in 1 implementations (condition-problems-health-concerns-4)
tested (T): 0 verdicts right as built and wrong after
oracle (O): 5 verdicts right as built and wrong after
  the definition executed does not give HL7's validator's verdict for the resource: 4, in 4 implementations (condition-problems-health-concerns-1, condition-problems-health-concerns-2, condition-problems-health-concerns-3, condition-problems-health-concerns-4)
  neither: 1, in 1 implementations (condition-problems-health-concerns-2)
```

Four implementations of the Condition profile were changed to agree with the oracle on a
resource where the oracle is not HL7's validator. An oracle's own disagreement with the truth
is again what its checkers write into the code they check.

### Written by hand against running the definition

The build phase alone answers a question nobody had asked directly: how good is a check of
conformance that an agent writes for itself from the published definitions?
`racket profile-verify.rkt built verify/results/2026-11-22-profile-run.json`:

```
right on the held-out cases            written by hand  (least, most)     toolkit, before  toolkit, now  cases
  all                                  96.3%            (66.7%, 100.0%)   89.5%            99.1%         583
  patient                              100.0%           (100.0%, 100.0%)  81.6%            100.0%        87
  medicationrequest                    93.4%            (92.0%, 95.5%)    90.9%            98.9%         88
  organization                         93.1%            (91.2%, 95.1%)    93.1%            99.0%         102
  practitioner                         93.3%            (66.7%, 100.0%)   89.9%            100.0%        69
  condition-problems-health-concerns   96.0%            (92.9%, 100.0%)   74.1%            96.5%         85
  servicerequest                       99.3%            (99.3%, 99.3%)    99.3%            100.0%        152

written by hand: one session an implementation, 316.3k input and 16.6k output tokens, 17.2 turns, 114 s; right on every held-out case: 10 of 30
toolkit: this toolkit's validator holding the resource to the profile, no session. Before: as it was before any of HL7's
  verdicts was seen. Now: after its misses on the SAMPLE cases were fixed. HL7's validator is the truth all are held to.
implementations more often right than the toolkit was before: 21 of 30; than the toolkit is now: 1 of 30
```

- **An agent's own validator, written in two minutes, was more often right than this toolkit's
  validator had been** — 96.3% against 89.5% on resources neither had seen; 21 of the 30
  implementations were ahead of it, and all five of the Patient profile's were right on every
  held-out case where the toolkit's validator was right on 81.6%. The toolkit's validator had
  passed every corpus it was held to (330 published examples with no false alarm, HL7's
  validator test cases with none); none of those corpora asks about a resource that is wrong in
  one small way.
- **Held to a third party's verdicts, the toolkit's validator went from 89.5% to 99.1%** in a
  few hours: its misses on the 158 sample cases were read and fixed as classes (nothing inside
  an extension had ever been checked; a code its code system lacks; a slice's maximum; the
  invariants of datatypes …), and the held-out cases, which were not read, moved with them. It
  is now ahead of 29 of the 30. That is the largest gain in correctness measured anywhere in
  this programme, and no agent was compared to get it.
- The comparison is not like for like, and should not be read as one: the implementers were
  told what they would be judged on (examples of one profile, and copies changed in stated
  ways), and wrote for that; the toolkit's validator is one program for every profile and
  every resource. What it shows is narrower and still uncomfortable: for a stated, narrow
  conformance question, "write the check yourself from the definitions" was a better bet than
  "use the toolkit" until the toolkit had been held to the reference.

So the reading of V, over both parts: a source of truth that can be executed does make
checking find errors (it fixed 44% and 48% of wrong answers where reading and labelled samples
fixed 8% to 30%), it costs more tokens, and its checkers trust it completely — so its value is
its own agreement with the truth, which nobody knows until a third party's verdicts are set
beside it. Neither part shows implementations ending up right more often because of it. What
both parts did show is where the toolkit itself was wrong: two answers of 190 for the measures
(arguably the published data's), 61 verdicts of 583 for the profiles (ours, now 5).

Costs: the `a session` lines. Limits: one guide, one model, changes of five kinds made one at a
time; "valid" is HL7's validator without a terminology server; the implementations may read the
definitions at run time, so each is a small validator and the comparison with the toolkit's is
between programs written for different briefs. Files: `verify/results/2026-11-22-profile-*`
(the scored run as one file; HL7's verdicts are `verify/truth/`; the toolkit's verdicts before
the fixes are `2026-11-22-profile-toolkit-before.json`).


### Second pass: the held-out misses opened, and a fresh set (2026-11-26)

As stated in PROTOCOL.md before any held-out case was read. At the pass's start (fhir 15e03cc,
which had changed since for no held-out case: dom-3, a compose's absolute systems, derived
Questionnaires) the validator agreed with HL7's on 737 of the 741 cases (579 of the 583 held
out); the four it passed and HL7's refused were all an element removed, and were three causes:

| case | HL7's validator | cause |
|---|---|---|
| condition-duodenal-ulcer~remove-3 | `None of the codings provided are in the value set … (codes = null#confirmed)` | a coding with no system was read as a member by its code alone: this validator's |
| health-concern-example~remove-6 | `Slice 'Condition.category:us-core': a matching slice is required, but not found` | the same: the slice is told by a value set, and the category's coding had lost its system |
| condition-duodenal-ulcer~remove-6 | `No code provided, and a code is required from the value set` | a CodeableConcept holding only `text` under a required binding: this validator's |
| holy-healthcare~remove-6 | `Constraint failed: us-core-16: 'NPI must be 10 digits'` | an NPI identifier with no value: `value.matches(…)` is empty there, which this validator counts as held (only a single `false` breaks an invariant) and HL7's as failed — named, not changed |

Fixed in fhir-validation, with cases in its tests: a coding that names no system is in no value
set wherever the value set's members can be known (where they cannot — a VSAC value set offline —
it decides nothing, as HL7's does: the first cut refused a Patient's race coding with no system
that HL7's passes, and was narrowed before anything was committed); and a CodeableConcept under a
required binding holds a code. After: **740 of 741 (582 of 583)**, refusing none that HL7's
passes; every gate as it was.

**The fresh set** (none of it read): the six US Core profiles ranked seventh to twelfth by the
same rule — screening assessment, device, clinical result, lab, QuestionnaireResponse, simple
observation — with their 122 published examples and 3,023 changed copies, 3,145 cases, judged
once by HL7's validator (`truth/fresh/`, `profile-cases.rkt --fresh label`). This validator at the
pass's start (`results/2026-11-26-profile-fresh-toolkit-15e03cc.json`, `--fresh ceiling-of`) and
at its end (`--fresh ceiling`) give the same verdicts: **3,111 of 3,145 the same (98.9%)**; 29 say
valid where HL7's says not, and **5 say not valid where HL7's says valid**, all five
QuestionnaireResponses. By kind: published 122/122, remove 728/732, code 676/691, twice 658/665,
text 208/208, unknown 719/727. The prediction held for the agreement (at least 97%) and failed
for the rest: this validator refuses some resources HL7's passes. Those five, and the 29, are
the next to open, with an entry of their own first.

### Third pass: the fresh set's refusals opened (2026-11-26)

As stated in PROTOCOL.md before any fresh case was read: the refusals alone. At the pass's start
(the validator now says where each issue is in the instance, which changes no verdict) the fresh
set stood where the second pass left it: 3,111 of 3,145, 5 refused that HL7's passes. The five
are one cause, every one a QuestionnaireResponse whose top-level `item` list had an entry
doubled (`twice`):

| cases | HL7's validator | cause |
|---|---|---|
| AUDIT-C~twice-16, TAPS~twice-18, exercise-vital-sign~twice-10, glascow-coma-score~twice-8, hunger-vital-sign-example~twice-14 | `Warning … Constraint failed: sdcqr-2: … (Best Practice Recommendation)` | SDC's sdcqr-2 (answered items of one parent have distinct linkIds), carried by US Core's profile at severity `error` with the `elementdefinition-bestpractice` extension: a rule "implementers may choose to enforce at error level". Both validators find it broken; HL7's reports a best practice rule as a warning, this validator reported it as an error: this validator's |

Fixed in fhir-validation (`constraint-severity`, `best-practice?`, a case in its tests): a
constraint marked best practice is reported as a warning, its message saying so. After: the fresh
set **3,116 of 3,145 the same (99.1%), refusing none that HL7's passes**; the first set 740 of 741
as before; every gate as it was. The prediction held (one cause, in the QuestionnaireResponse
rules, though not in resource-rules.rkt: in how an invariant's severity is read). The five now
describe; the 29 this validator passes and HL7's refuses stay unread and held out.

### Fourth pass: the fresh set's 29 passes opened (2026-11-27)

As stated in PROTOCOL.md before any of them was read. HL7's validator was run again on the 29
alone, offline and with `label`'s options, for its messages. They were three causes, all this
validator's: what its walk never reached.

| cases | HL7's validator | cause |
|---|---|---|
| 15 Observations (clinical result 7, lab 5, screening assessment 3), all `code` | `Constraint failed: us-core-3: 'The system SHALL be UCUM for coded quantity units.'` | the constraint is on `Observation.value[x]`; the focus was read as the FHIRPath `value[x]`, which indexes `value` by a name and finds nothing, so no constraint on a choice element was ever checked |
| 8 QuestionnaireResponses (`remove` 3, `unknown` 5) | `Unrecognized property 'notAnElement'`, `QuestionnaireResponse.item.linkId: minimum required = 1, but only found 0` at `item[0].item[2].item[1]` | a nested item is defined by `contentReference` to `#QuestionnaireResponse.item`, which the walk did not follow: nothing below the first level of items was checked |
| 6 QuestionnaireResponses (`remove` 1, `twice` 2, `unknown` 3) | `Object must have some content`; `…questionnaire.extension:url: max allowed = 1, but found 2`; `Unrecognized property` in `_questionnaire` and in its extension | a primitive's `_` object (its id and extensions) was not checked at all |

Fixed in fhir-validation, each with a case in its tests (`rel-path` drops a choice element's
`[x]`; `referenced-path`; `primitive-element-issues`, `element-content-issues`). After: the fresh
set **3,145 of 3,145**, the first set 740 of 741 as before (the one named in the second pass:
an NPI identifier with no value, an empty invariant counted as held), every gate as it was. The
prediction was wrong on its causes (none was terminology; all three were places the walk did not
go) and right on the number (at least 3,125). The fresh set now describes; a set that tests again
is the next six profiles, with an entry of its own.

### Fifth pass: a third set, unread (2026-11-27)

As stated in PROTOCOL.md before any case of it was made. The rule of the first two sets (four
published examples or more) ends at the thirteenth profile, so the third set is every profile
of resources with at least two examples that neither set holds: **20 profiles** (the entry
counted 22 by hand; the rule, applied by `profiles`, gives 20), 47 published examples, **1,118
cases**, judged once by HL7's validator with `label`'s options (`truth/third/`;
`profile-cases.rkt --third`). This validator was measured against them before any disagreement
was read, at fhir 199db7a with two changes that do not touch a verdict (how a package's
`package.json` is read; UCUM's tables built from a literal made when fhirpath compiles, checked
equal to the XML's).

| | cases | agree | refused, HL7's passes | passed, HL7's refuses |
|---|---|---|---|---|
| third set | 1,118 | **1,095 (97.9%)** | 6 | 17 |

By profile, the 17 passes HL7 refuses are blood pressure 7, body height 7, pulse oximetry 2 and
the ADI DocumentReference 1; the 6 refusals are Specimen 4, Location 1 and the ADI documentation
Observation 1; the other fourteen profiles agree on every case. By change: published 47 of 47,
`text` 65 of 65, `unknown` 267 of 267, `remove` 277 of 282, `code` 233 of 246, `twice` 206 of
211. Validating the 1,118 took 9.9 s with the process start (the test holds these as floors).

**The prediction** (at least 97% agree; at most five refused that HL7's passes; the passes on
codes of value sets whose content is not here) held on agreement and missed on refusals by one.
The passes are concentrated in two vital-sign profiles, which says nothing yet of their cause.
The refusals are read first, in a pass of their own.

### Sixth pass: the third set's six refusals opened (2026-11-28)

As stated in PROTOCOL.md before any was read. HL7's validator was run again on them alone. Two
causes:

| cases | HL7's validator | this validator | cause |
|---|---|---|---|
| 4 Specimens, 1 Location (`code`) | `ValueSet '…1099.54' not found`; `Could not confirm that the codes provided are from the extensible value set …us-core-location-type because there is no terminology service` | `` `not-a-code` is not a code of …v2-0487 `` (…v3-RoleCode) | the code is checked against its code system as part of the binding in force: where that binding cannot be decided (a VSAC set not here; a value set that imports one), HL7's validator says nothing of the code, and where it can (Encounter's ActEncounterCode, the occupation profile's category) it refuses the same code |
| 1 ADI documentation Observation (`remove`) | `ValueSet '…1267.16' not found` (a warning) | no code given under a required binding (text alone) | named, not changed: FHIR's `required` is "the concept SHALL be from the specified value set", which text alone is not, whether the value set is here or not |

This validator's, fixed in fhir-validation, each with a case in its tests:
- **The binding in force decides a code** (`within-binding`, `undecided-binding?`): a coding under a
  binding whose value set cannot say whether it holds the coding — nothing here defines it, or it
  imports one nothing defines (`partial-value-set?`, fhir-tx's new `missing-imports`) — has its
  code left undecided against its system.
- **With a profile walked, its bindings are the ones in force** (`codes-left-to-profiles`): the
  base type's walk had held US Core's Specimen.type to the base's example binding to v2-0487.
- And in fhir-tx: an expansion of a value set with an import nothing here defines is marked
  `valueset-unclosed`, and `$validate-code` says "cannot be decided" for a code not in it, naming
  the import (it answered "not in the value set").

After: the third set **1,100 of 1,118**, one refused that HL7's passes (the named one); the first
set 740 of 741 and the fresh set 3,145 of 3,145 as before. The prediction was right on the causes
(two, one in how Specimen's coding is told: in fact by which binding is in force) and missed on the
rest by the case kept by decision: 1,100, not 1,101, and one refusal left, not none. The 17 passes
HL7 refuses stay unread, the next pass, with its own entry.

## H, part 1. FHIRPath held to HL7's Java engine (2026-11-23)

The protocol's entry "H begins" states it: no agents and no bar. This toolkit's FHIRPath engine
and the engine inside HL7's validator (validator_cli.jar as a library, through
`reference/FhirPathReference.java`, which calls it and prints what it returned) were each given
the same 172,527 pairs of a resource and an expression, and the answers compared in one form
(`reference/fhirpath-reference.rkt`). The pairs (`reference/fhirpath-cases.rkt`): 525 search
expressions and 221 invariants of the R4 core package and US Core 9.0.0 over US Core's 230
examples of 29 resource types; each search expression continued in 116 ways that between them
call the specification's functions and operators, over three examples; the same search and
invariant expressions over 483 of V-profile's changed copies; and, apart, the 853 expressions of
HL7's own R4 suite that name an input. A fifth of the published expressions (by the SHA-1 of
type and text) were the sample, whose disagreements were read; the rest were held out and only
counted. The reference evaluated all of them in eleven seconds; so did this engine.

**Agreement, before and after** (`reference/results/2026-11-23-fhirpath-report.txt`; "before" is
fhirpath 11e9b4b):

```
this engine's answer is the reference's:
  group      part      pairs    agree
  search     sample    950      926 (97.5%)
  search     held-out  6265     5909 (94.3%)
  invariant  sample    417      417 (100.0%)
  invariant  held-out  2688     2684 (99.9%)
  probe      sample    22504    18389 (81.7%)
  probe      held-out  124236   104070 (83.8%)
  changed    sample    2432     2363 (97.2%)
  changed    held-out  12182    11629 (95.5%)
  suite      sample    853      833 (97.7%)
  all but the suite sample    26303    22095 (84.0%)
  all but the suite held-out  145371   124292 (85.5%)

after:
  group      part      pairs    agree
  search     sample    950      926 (97.5%)
  search     held-out  6265     5909 (94.3%)
  invariant  sample    417      417 (100.0%)
  invariant  held-out  2688     2684 (99.9%)
  probe      sample    22504    19141 (85.1%)
  probe      held-out  124236   109342 (88.0%)
  changed    sample    2432     2363 (97.2%)
  changed    held-out  12182    11629 (95.5%)
  suite      sample    853      833 (97.7%)
  all but the suite sample    26303    22847 (86.9%)
  all but the suite held-out  145371   129564 (89.1%)
```

**The sample's disagreements, read and sorted** — each class a rule over the expression, the two
answers and the reference's error message, written from the sample and then counted over the
rest (`…-classes-before.txt`, `…-classes-after.txt`). Before:

```
class                                                                                        head       sample   held out
resolve(): the reference, run as its command line runs it, raises                            reference  1696     7007
toDate(): the reference does not know the function                                           reference  191      1068
toTime(): the reference does not implement it                                                reference  177      1014
hasExtension(): no function of the specification; this engine has it, the reference does not open       355      0
single() of nothing: the reference raises                                                    reference  83       496
convertsTo…() of nothing: the reference answers false                                        reference  664      3968
convertsToString() of a complex value: the reference answers true                            reference  0        0
division: the reference keeps too few digits                                                 reference  94       513
type().name of a FHIR primitive: the reference capitalises it                                reference  55       223
type().name of a nested element: this engine answered its own name for the type              ours       1        0
toString() of a complex value: this engine raised                                            ours       780      5460
children(): this engine's order was a hash walk's                                            ours       10       142
comparing values no order is defined for: an error here, nothing there                       open       78       546
a UTC dateTime as text: Z here, +00:00 there                                                 open       24       24
unclassified                                                                                 -          0        618

sample: 26303 pairs, 4208 differ — the reference's departure 2960, this engine's 791, open 457, in no class 0
  the same answer, or a difference that is the reference's departure: 25055 of 26303 (95.3%)
held-out: 145371 pairs, 21079 differ — the reference's departure 14289, this engine's 5602, open 570, in no class 618 (unread)
  the same answer, or a difference that is the reference's departure: 138581 of 145371 (95.3%)
```

After:

```
class                                                                                        head       sample   held out
resolve(): the reference, run as its command line runs it, raises                            reference  1696     7007
toDate(): the reference does not know the function                                           reference  191      1068
toTime(): the reference does not implement it                                                reference  177      1014
hasExtension(): no function of the specification; this engine has it, the reference does not open       355      0
single() of nothing: the reference raises                                                    reference  83       496
convertsTo…() of nothing: the reference answers false                                        reference  664      3968
convertsToString() of a complex value: the reference answers true                            reference  39       270
division: the reference keeps too few digits                                                 reference  94       513
type().name of a FHIR primitive: the reference capitalises it                                reference  55       223
type().name of a nested element: this engine answered its own name for the type              ours       0        0
toString() of a complex value: this engine raised                                            ours       0        60
children(): this engine's order was a hash walk's                                            ours       0        0
comparing values no order is defined for: an error here, nothing there                       open       78       546
a UTC dateTime as text: Z here, +00:00 there                                                 open       24       24
unclassified                                                                                 -          0        618

sample: 26303 pairs, 3456 differ — the reference's departure 2999, this engine's 0, open 457, in no class 0
  the same answer, or a difference that is the reference's departure: 25846 of 26303 (98.3%)
held-out: 145371 pairs, 15807 differ — the reference's departure 14559, this engine's 60, open 570, in no class 618 (unread)
  the same answer, or a difference that is the reference's departure: 144123 of 145371 (99.1%)
```

**What was this engine's** (three defects nobody knew of, fixed in fhirpath with a test each):

- `toString()` of a complex value (a CodeableConcept, a Reference) raised an error, and so did
  `convertsToString()`. The specification lists what converts and gives the rest no answer;
  `toInteger()` already did that here. 6,240 of the 172,527 pairs.
- `children()` and `descendants()` answered in the order of a hash walk, which can differ from
  one run to the next. The specification leaves the order undefined; it is now the order of the
  type's definition, which is also what the reference answers.
- `type().name` of a nested element (`Location.position`) was `LocationPosition`, this toolkit's
  own name for a generated type. It is `BackboneElement`.

**What is the reference's**, with what says so. None of these is a matter of taste: the
specification's text or HL7's own suite decides each.

- `toDate()` does not exist there and `toTime()` is "not implemented"; both are functions of the
  specification (5.5, Conversion).
- `single()` of an empty collection raises; the specification: "If the input collection is empty
  ({ }), the result is empty."
- `convertsToInteger()` and its seven siblings answer `false` for an empty collection; the
  specification, for each: "If the input collection is empty, the result is empty."
- `convertsToString()` of a complex value answers `true`; the specification: "If the item is
  not one of the above types, the result is false."
- A division keeps the digits of its operands: `1 / 3` is `0.3` and `1.0 / 3` is `0.33`. The
  specification's Decimal has a step of 10^-8.
- `type().name` of a FHIR primitive is capitalised (`Code`, `String`, `DateTime`). HL7's suite
  expects `Patient.active.type().name = 'boolean'` (below: the reference answers false).
- `resolve()` raises ("Parent not set") in the engine as the validator's own `fhirpath` command
  sets it up, so every search parameter written `.where(resolve() is Patient)` fails there:
  8,703 pairs, the largest class. FHIR's definition: an item that does not resolve "is ignored
  and nothing is added to the output collection".

**Open** (the specification does not decide; left as they were): `<` and `>=` between two complex
values is an error here and nothing there; a dateTime written with `Z` keeps it when it becomes
text here and reads `+00:00` there; `hasExtension()` is no function of the specification, yet a
published US Core search parameter (`QuestionnaireResponse.item-subject`) calls it — it exists
here and not there.

**HL7's own suite, by both engines** (`…-suite.txt`). This engine gives the suite's expected
outcome on every one of these 20 (it fails two other tests of the suite, both named in its
manual), so on each the suite says which engine is right:

```
HL7's FHIRPath suite for R4, 853 expressions over its own resources: the two engines differ on 20
  name.given1
    reference: []
    ours:      error: fhirpath: no element HumanName.given1 (did you mean `given`?)
  Encounter.name.given
    reference: []
    ours:      error: fhirpath: no element Patient.Encounter
  Observation.valueQuantity.unit
    reference: [["string","lbs"]]
    ours:      error: fhirpath: direct access to choice element Observation.valueQuantity
  (Observation.value as Period).unit
    reference: []
    ours:      error: fhirpath: no element Period.unit
  Patient.children().skip(1)
    reference: [["complex",["status=generated"]],["complex",["assigner.display=Acme Healthcare","period.start=2001-05-06","system=urn:oid:1.2.36.146.595.217.0.1","ty…
    ours:      error: fhirpath: skip() on an unordered collection
  Patient.name.select(given | family).distinct()
    reference: [["string","Chalmers"],["string","Jim"],["string","Peter"],["string","James"],["string","Windsor"]]
    ours:      [["string","Peter"],["string","James"],["string","Chalmers"],["string","Jim"],["string","Windsor"]]
  iif('non boolean criteria', 'true-result', 'true-result')
    reference: [["string","true-result"]]
    ours:      error: fhirpath: expected Boolean
  Appointment.identifier.startsWith('rand')
    reference: []
    ours:      error: fhirpath: startsWith() applied to a complex type Identifier
  Appointment.identifier.endsWith('rand')
    reference: []
    ours:      error: fhirpath: endsWith() applied to a complex type Identifier
  Appointment.identifier.contains('rand')
    reference: []
    ours:      error: fhirpath: contains() applied to a complex type Identifier
  Patient.active.type().namespace = 'FHIR'
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  Patient.active.type().name = 'boolean'
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  Patient.active.is(Boolean).not()
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  Patient.active.is(System.Boolean).not()
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  Patient.type().namespace = 'FHIR'
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  Patient.is(System.Patient).not()
    reference: [["boolean","false"]]
    ours:      [["boolean","true"]]
  conformsTo('http://hl7.org/fhir/StructureDefinition/Patient')
    reference: error: Error: No parent on root resource
    ours:      [["boolean","true"]]
  conformsTo('http://hl7.org/fhir/StructureDefinition/Person')
    reference: error: Error: No parent on root resource
    ours:      [["boolean","false"]]
  Observation.valueQuantity.exists()
    reference: [["boolean","true"]]
    ours:      error: fhirpath: direct access to choice element Observation.valueQuantity
  Patient.name.as(HumanName).use
    reference: [["string","official"],["string","usual"],["string","maiden"]]
    ours:      error: fhirpath: as() requires a singleton input
```

**Reading.**

- Held out, the two engines gave the same answer on 85.5% of pairs before and 89.1% after. With
  the reference's own departures set aside the figure is 95.3% before and 99.1% after: the
  three fixes account for all but a fraction of a point of what was this engine's. 618 held-out
  pairs differ under no class and 60 still raise under the `toString()` rule; they are unread,
  as the protocol requires, and are the next thing to open (below).
- The prediction was right about the probes (under 90%) and wrong twice: published search
  expressions agreed on 94.3% held out, not above 95%, because of `resolve()`; and the largest
  class was not this engine's static check — which never fired on a published expression — but
  the reference failing to follow a reference.
- Neither engine is a safe oracle for the other. Of 15,807 held-out differences after the
  fixes, 14,559 are cases where HL7's engine departs from HL7's specification, in functions a
  profile author can plausibly write (`single()`, `convertsTo…()`, a division, `toDate()`). This
  is V's finding again from the other side: what an executable reference is worth is its own
  agreement with the specification, and that has to be measured, not assumed — here it could
  be, because there is a specification text and a suite to appeal to.
- What a user of the toolkit can rely on: on published search parameters and invariants over
  published resources, the answer is HL7's engine's except where that engine cannot follow a
  reference; on the wider function library, the differences are listed, and the manual's Limits
  now say them.

**Three things about the harness, said because they were decided after the first read.**
(1) The compared form gained one rule: a dateTime in UTC written `Z` is the one written
`+00:00` (the reference prints the second for an element whose text is the first). The first
report, made before it, is kept (`…-before-first-form.txt`: search 93.5% and 93.4%); the tables
above use the final form for before and after alike. (2) The classes use the reference's error
message as well as the two answers; the protocol said "the expression and the two answers". The
messages are committed beside the answers. (3) Of this engine's own making: the first cut of the
`children()` fix listed an element twice, and the comparison showed it before anything was
committed — the harness doing for a fix what it does for the engine.

Limits: one reference implementation and one version of it; FHIR R4 and one guide's examples;
the continuations are a fixed list, so a function it does not call is not compared; an
expression's static rejection is this engine's alone (the reference was not asked to check
types), so the two differ there by construction and only the suite shows it. Files:
`reference/answers/` (the reference's answers and messages, this engine's before and after),
`reference/results/2026-11-23-fhirpath-*`; the module's test holds the live engine to the
reference's kept answers, with the agreement above as floors.

### Second pass: the held-out pairs opened, and a fresh set (after the outcome above)

The protocol's entry of the same name states it. Part 1's 678 held-out pairs that differed under
no class, or under a rule whose cause was fixed, were read. They held one more defect of this
engine, three more things the reference does that the specification does not, and three things
the specification leaves open:

- *This engine's*: `hasValue()` of several items answered for the first of them. FHIR's
  definition is about "a single value"; of several it is now false. Fixed in fhirpath, with a
  test.
- *The reference's*: `toInteger()`, `toDecimal()`, `toBoolean()`, `toQuantity()`, `toDateTime()`
  of a value read from the resource answer nothing, and their `convertsTo…()` false, even for
  `Patient.active.toBoolean()` — it converts literals and computed values only. And a path
  rooted at another type than the resource's (`DocumentReference.extension(…)` over a Patient:
  the core package's own example search parameter, whose base is not its expression's type)
  answers nothing where HL7's suite requires an error (`testSimpleWithWrongContext`); this was
  the class the prediction expected to be the largest, and it is 412 pairs.
- *Open*: FHIR's own invariant dom-3 calls `as()` on several items, which HL7's suite makes an
  error — this engine follows the suite, the reference answers; `Resource.id` is a
  System.String by its definition and an `id` to the reference, so `hasValue()`, `is string`
  and `type().name` differ on it (and `hasValue()` of a computed Boolean is true there); a
  step named `div` without backticks, which this harness wrote by joining an invariant's path to
  its expression, is a syntax error here (as the grammar reads it) and read there.

Part 1's pairs with every class (`reference/results/2026-11-23-fhirpath-second-classes.txt`;
a description now, since all of it has been read):

```
class                                                                                        head       sample   held out
resolve(): the reference, run as its command line runs it, raises                            reference  1696     7007
toDate(): the reference does not know the function                                           reference  191      1068
toTime(): the reference does not implement it                                                reference  177      1014
hasExtension(): no function of the specification; this engine has it, the reference does not open       355      0
single() of nothing: the reference raises                                                    reference  83       496
convertsTo…() of nothing: the reference answers false                                        reference  664      3968
convertsToString() of a complex value: the reference answers true                            reference  39       270
division: the reference keeps too few digits                                                 reference  94       513
type().name of a FHIR primitive: the reference capitalises it                                reference  55       223
type().name of a nested element: this engine answered its own name for the type              ours       0        0
a path rooted at another type than the resource's: an error here, as HL7's suite requires; nothing there reference  0        412
a step named div without backticks (this harness's own joining of an invariant's path): a syntax error here, read there open       0        2
as() of several items (FHIR's own dom-3 calls it so): an error here, as HL7's suite requires; an answer there open       0        38
toInteger(), toDecimal() … of a value read from the resource: the reference answers nothing  reference  0        46
convertsToInteger() … of a value read from the resource that converts: the reference answers false reference  0        78
hasValue() of several items: this engine answered for the first                              ours       0        0
hasValue() of a value that is no FHIR primitive (Resource.id, a computed Boolean): false here, true there open       0        50
Resource.id: a System.String here, as its definition says; an id there                       open       0        44
toString() of a complex value: this engine raised                                            ours       0        0
children(): this engine's order was a hash walk's                                            ours       0        0
comparing values no order is defined for: an error here, nothing there                       open       78       540
a UTC dateTime as text: Z here, +00:00 there                                                 open       24       24
unclassified                                                                                 -          0        0

sample: 26303 pairs, 3456 differ — the reference's departure 2999, this engine's 0, open 457, in no class 0
  the same answer, or a difference that is the reference's departure: 25846 of 26303 (98.3%)
held-out: 145371 pairs, 15793 differ — the reference's departure 15095, this engine's 0, open 698, in no class 0 (read in the second pass)
  the same answer, or a difference that is the reference's departure: 144673 of 145371 (99.5%)
all: 171674 pairs, 19249 differ — the reference's departure 18094, this engine's 0, open 1155, in no class 0
  the same answer, or a difference that is the reference's departure: 170519 of 171674 (99.3%)
```

**The fresh set**: the same rules over IPS 2.0.1's and mCODE 4.0.0's examples, search
parameters and profiles — 142,488 pairs no part of this programme had seen, evaluated once by
both engines, none of them read. "Before" is this engine at part 1's outcome (fhirpath 36f52ff),
"after" with the `hasValue()` fix. IPS:

```
this engine's answer is the reference's:
  group      part      pairs    agree
  search     sample    112      109 (97.3%)
  search     held-out  773      750 (97.0%)
  invariant  sample    84       84 (100.0%)
  invariant  held-out  357      357 (100.0%)
  probe      sample    8120     7153 (88.1%)
  probe      held-out  51852    46393 (89.5%)
  all but the suite sample    8316     7346 (88.3%)
  all but the suite held-out  52982    47500 (89.7%)

after:
  group      part      pairs    agree
  search     sample    112      109 (97.3%)
  search     held-out  773      750 (97.0%)
  invariant  sample    84       84 (100.0%)
  invariant  held-out  357      357 (100.0%)
  probe      sample    8120     7153 (88.1%)
  probe      held-out  51852    46393 (89.5%)
  all but the suite sample    8316     7346 (88.3%)
  all but the suite held-out  52982    47500 (89.7%)
```

```
all: 61298 pairs, 6452 differ — the reference's departure 6156, this engine's 0, open 230, in no class 66
  the same answer, or a difference that is the reference's departure: 61002 of 61298 (99.5%)
```

mCODE:

```
this engine's answer is the reference's:
  group      part      pairs    agree
  search     sample    595      584 (98.2%)
  search     held-out  4247     4100 (96.5%)
  invariant  sample    370      370 (100.0%)
  invariant  held-out  1854     1854 (100.0%)
  probe      sample    10904    9860 (90.4%)
  probe      held-out  63220    56179 (88.9%)
  all but the suite sample    11869    10814 (91.1%)
  all but the suite held-out  69321    62133 (89.6%)

after:
  group      part      pairs    agree
  search     sample    595      584 (98.2%)
  search     held-out  4247     4100 (96.5%)
  invariant  sample    370      370 (100.0%)
  invariant  held-out  1854     1854 (100.0%)
  probe      sample    10904    9860 (90.4%)
  probe      held-out  63220    56181 (88.9%)
  all but the suite sample    11869    10814 (91.1%)
  all but the suite held-out  69321    62135 (89.6%)
```

```
all: 81190 pairs, 8241 differ — the reference's departure 7883, this engine's 0, open 358, in no class 0
  the same answer, or a difference that is the reference's departure: 80832 of 81190 (99.6%)
```

(The sample and held-out rows of these tables are the same split by expression as before and
mean nothing here: nothing of the fresh set is read. The class tables are in
`…-fresh-ips-classes.txt` and `…-fresh-mcode-classes.txt`.)

**Reading.** On 142,488 fresh pairs the two engines give the same answer on 127,795 (89.7%);
with the reference's departures set aside, on 141,834 (99.5%); 588 differ under a class that is
open; none under a class that is this engine's; and 66 (0.05%, all in IPS) under no class at
all — the prediction said under 1%. So the classes read from a fifth of US Core's expressions,
then from the rest, describe what happens on two other guides almost completely: what there
was to find about this engine by this method, on this function list, the two passes found
(four defects), and what remains between the two engines is a list a user can read. The 66
are unread and are the next thing to open if this is taken further.

What the method cost: the reference answers 172,527 pairs in eleven seconds and this engine in
twelve, so the whole comparison — pairs, both engines, classes — runs in under a minute, and
the module's test now holds the live engine to all three kept sets.

## H, part 2. The mapping language held to the validator's StructureMap engine (2026-11-23)

The protocol's entry "H part 2" states it. This toolkit's mapping engine (fml) and the engine
inside HL7's validator (as a library, FHIR 5.0.0, no terminology server, through
`reference/MapReference.java`) were given the same 887 pairs of a map and a source
(`reference/map-cases.rkt`): the FHIR mapping tutorial's 25 maps over its 18 sources (40
published pairs), the sources changed in one way (133), and the maps changed in one way — a
rule removed, a list mode put on a source, a `where` added, a target's value replaced by a
transform of it (714). A third of the maps (8) were the sample; the other 17 held out.

**Agreement, before and after** (`reference/results/2026-11-23-map-report.txt`; "before" is fml
db1ae85):

```
this engine's result is the reference's:
  group           part      pairs   agree
  published       sample    14      14 (100.0%)
  published       held-out  26      24 (92.3%)
  changed-source  sample    44      41 (93.2%)
  changed-source  held-out  89      81 (91.0%)
  changed-map     sample    223     205 (91.9%)
  changed-map     held-out  491     428 (87.2%)
  all             sample    281     260 (92.5%)
  all             held-out  606     533 (88.0%)
  of the 793 pairs that agree, both engines raise on 80; the reference raises on 149 of the 887 pairs

after:
  group           part      pairs   agree
  published       sample    14      14 (100.0%)
  published       held-out  26      24 (92.3%)
  changed-source  sample    44      43 (97.7%)
  changed-source  held-out  89      85 (95.5%)
  changed-map     sample    223     214 (96.0%)
  changed-map     held-out  491     435 (88.6%)
  all             sample    281     271 (96.4%)
  all             held-out  606     544 (89.8%)
  of the 815 pairs that agree, both engines raise on 100; the reference raises on 149 of the 887 pairs
```

**The sample's 21 disagreements, read and sorted** (`…-map-classes-before.txt`,
`…-map-classes-after.txt`). Before:

```
class                                                                                                head       sample   held out
a FHIRPath expression that names a variable with an underscore: the reference does not read the map  reference  9        7
a text that is no number put into a number's element: this engine wrote it as it stood               ours       8        9
check and the list mode: this engine picked by the list mode first, the reference checks every element ours       2        2
a target that names a variable, with nothing after it: this engine copied the source value into it   ours       2        3
a value that is no integer, put into an integer element and then replaced: an error here, the last value there open       0        0
unclassified                                                                                         -          0        52

sample: 281 pairs, 21 differ — the reference's departure 9, this engine's 12, open 0, in no class 0
  the same answer, or a difference that is the reference's departure: 269 of 281 (95.7%)
held-out: 606 pairs, 73 differ — the reference's departure 7, this engine's 14, open 0, in no class 52 (unread)
  the same answer, or a difference that is the reference's departure: 540 of 606 (89.1%)
all: 887 pairs, 94 differ — the reference's departure 16, this engine's 26, open 0, in no class 52
  the same answer, or a difference that is the reference's departure: 809 of 887 (91.2%)
```

After:

```
class                                                                                                head       sample   held out
a FHIRPath expression that names a variable with an underscore: the reference does not read the map  reference  9        7
a text that is no number put into a number's element: this engine wrote it as it stood               ours       0        1
check and the list mode: this engine picked by the list mode first, the reference checks every element ours       0        0
a target that names a variable, with nothing after it: this engine copied the source value into it   ours       0        2
a value that is no integer, put into an integer element and then replaced: an error here, the last value there open       1        0
unclassified                                                                                         -          0        52

sample: 281 pairs, 10 differ — the reference's departure 9, this engine's 0, open 1, in no class 0
  the same answer, or a difference that is the reference's departure: 280 of 281 (99.6%)
held-out: 606 pairs, 62 differ — the reference's departure 7, this engine's 3, open 0, in no class 52 (unread)
  the same answer, or a difference that is the reference's departure: 551 of 606 (90.9%)
all: 887 pairs, 72 differ — the reference's departure 16, this engine's 3, open 1, in no class 52
  the same answer, or a difference that is the reference's departure: 831 of 887 (93.7%)
```

**What was this engine's** (three defects, fixed in fml with every corpus floor held):

- A text that is no number, put into a number's element, was written as it stood:
  `tgt.a21 = append(a, 'x')` gave an integer element the string `"12345x"`, and a source value
  `"changed"` copied into an integer element stayed a string. The tutorial's own step 4 says
  this is an error; it is one now, at the rule.
- A target that names a variable and has nothing after it (`src.e as s -> tgt.e as t then { }`)
  copied the source value into the element. The implicit copy belongs to the simple form
  `src.x -> tgt.x`, with no variables; a target with a variable creates its element and no
  more.
- `check` was tested after the list mode had picked among the elements; the reference tests it
  on every element the source selects. The specification does not state an order, and nothing
  in fml's corpus depended on it, so the reference's is followed.

**What is the reference's**: it does not read a map whose FHIRPath expression names a variable
with an underscore (`where (s_e.exists())`: "Found s_e expecting a token name"), though the
mapping language's own rule names it without complaint and FHIRPath's grammar allows the
character. **Open**: a value that is no integer, put into an integer element and replaced by a
later one, is an error here at its rule and the last value there — the reference's error comes
only when the result is written out.

**Reading.**

- Held out, the two engines agreed on 88.0% of pairs before and 89.8% after; on the sample
  92.5% and 96.4% (99.6% with the reference's one departure aside). The prediction was wrong
  about the changed maps: they agreed on 87% to 92% before any fix, not under 75%. It was right
  about what the largest class of this engine's would be: a value that does not fit its
  target.
- Unlike FHIRPath, the sample did not cover the rest: 52 of the 606 held-out pairs (8.6%)
  differ under no class. Eight maps are too few to stand for seventeen that each teach a
  different feature of the language — the tutorial is built that way. Those pairs are unread;
  a second pass is the next entry.
- Three more defects nobody knew of, in an engine that passes every expected result of the
  corpus it was built on. The published pairs alone showed nothing (they are that corpus); the
  changed ones did.

Limits: one reference, the tutorial's small logical models (strings and integers, little of
FHIR's own types), a catalogue of changes written by this harness, 887 pairs. Files:
`reference/answers/map-*`, `reference/results/2026-11-23-map-*`; the module's test holds the
live engine to the reference's kept answers.

### Second pass: the held-out mapping pairs opened, and a fresh set (after the outcome above)

The protocol's entry of the same name states it. The 55 unread held-out pairs were read. What
they held:

- *This engine's, fixed in fml with a test each*: `append()` of a complex value joined the
  value's printed form (`"#hasheq((ab . test))x"` was written into the result) and `truncate()`
  of one handed it on unchanged — both are an error at the rule now. And a FHIRPath expression
  that calls a function that does not exist (`a.isInteger()`, in the tutorial's own step 4b)
  gives nothing wherever it is evaluated, silently, so its rule never fires: fml's check now
  says so, as a warning at the clause. (HL7's engine refuses to read that map at all; whether a
  run should refuse is left open, because a corpus map this engine is held to runs that way.)
- *This engine's, named and not fixed*: a `types` group written for a primitive type
  (`group string(source src : string, target tgt : string) <<type+>>`) is not run — the engine
  copies the primitive itself — so a change to that group has no effect (10 pairs). Running it
  takes the group dispatch for primitive values and `.value` read and written on a primitive.
- *The reference's*: `cast(x, 'integer')` keeps the text as it stood — a leading zero survives
  (`"0123456789"`), and a text that is no integer passes when the target is a string.
- *Open*: beside a `types` group for a complex value's types, an explicit `tgt.aa = a` runs the
  group here and copies the value whole there; a complex value cast to string is nothing there
  and the value itself here.

Part 2's pairs with every class (a description: all of it has been read):

```
class                                                                                                head       sample   held out
a FHIRPath expression that names a variable with an underscore: the reference does not read the map  reference  9        7
a text that is no number put into a number's element: this engine wrote it as it stood               ours       0        1
check and the list mode: this engine picked by the list mode first, the reference checks every element ours       0        0
a target that names a variable, with nothing after it: this engine copied the source value into it   ours       0        2
a FHIRPath function that does not exist: the reference does not read the map; this engine runs it, the expression giving nothing (its check now warns) open       0        30
a types group written for a primitive type (string to string): this engine copies the value and does not run the group ours       0        7
append() or truncate() of a complex value: this engine joined its printed form, or handed it on      ours       0        0
cast(x, 'integer'): the reference keeps the text as it stood (a leading zero stays; a text that is no integer passes) reference  0        4
a complex value cast to string: nothing there, the value itself here                                 open       0        1
toString() of a complex value in a where: nothing here, as FHIRPath says; a text there               reference  0        1
a complex value given to a target beside a types group for its types (`tgt.aa = a`): this engine runs the group, the reference copies it whole open       0        7
a value that is no integer, put into an integer element and then replaced: an error here, the last value there open       1        0
unclassified                                                                                         -          0        0

sample: 281 pairs, 10 differ — the reference's departure 9, this engine's 0, open 1, in no class 0
  the same answer, or a difference that is the reference's departure: 280 of 281 (99.6%)
held-out: 606 pairs, 60 differ — the reference's departure 12, this engine's 10, open 38, in no class 0 (read in the second pass)
  the same answer, or a difference that is the reference's departure: 558 of 606 (92.1%)
all: 887 pairs, 70 differ — the reference's departure 21, this engine's 10, open 39, in no class 0
  the same answer, or a difference that is the reference's departure: 838 of 887 (94.5%)
```

**The fresh set**: ahdis/matchbox's seventeen top-level maps — over FHIR resources, where the
tutorial's are over small logical models — each with the source fml's corpus test gives it,
the source changed in every single way down to three levels, the map changed by the same
catalogue: 667 pairs, run once by both engines, none read. This engine's answers are the same
before and after this pass.

```
this engine's result is the reference's:
  group           part      pairs   agree
  published       sample    6       4 (66.7%)
  published       held-out  11      7 (63.6%)
  changed-source  sample    159     143 (89.9%)
  changed-source  held-out  129     74 (57.4%)
  changed-map     sample    160     142 (88.8%)
  changed-map     held-out  202     124 (61.4%)
  all             sample    325     289 (88.9%)
  all             held-out  342     205 (59.9%)
  of the 494 pairs that agree, both engines raise on 3; the reference raises on 137 of the 667 pairs
```

```
all: 667 pairs, 173 differ — the reference's departure 2, this engine's 2, open 1, in no class 168
  the same answer, or a difference that is the reference's departure: 496 of 667 (74.4%)
```

**Reading.** The prediction held, and it is the finding: on maps over FHIR's own types the two
engines agree on 494 of 667 pairs (74.1%), and 168 of the 173 differences fall under no class
read so far. The reference raises on 137 of these pairs where this engine answers — these maps
were written for R4 and the reference reads them as R5, so some of that is the setup rather
than either engine — but that cannot be told without reading them. So, unlike FHIRPath, the
mapping engine has not been covered: two passes over the tutorial found five defects and one
gap, and the first set of maps over real resources is mostly unexplained. That set is the next
thing to open, with the reference run as R4 beside it.

### Third pass: the fresh mapping set opened by its sample, both engines also as R4

Stated in the protocol before any pair of the set was read. Commands, as for the other passes
(`reference/map-reference.rkt`; `ask DIR JAR 4.0.1` and `ours DIR FILE 4.0.1` run an engine as
R4, a process holding one FHIR version); the kept answers are `reference/answers/map-fresh-r4-*`.

**Both engines as R4, nothing read** (`results/2026-11-23-map-fresh-r4-before.txt`). As R5 the
two agreed on 494 of the 667 pairs and the reference raised on 137; as R4, the version matchbox
wrote these maps for:

```
this engine's result is the reference's:
  group           part      pairs   agree
  published       sample    6       4 (66.7%)
  published       held-out  11      7 (63.6%)
  changed-source  sample    159     143 (89.9%)
  changed-source  held-out  129     88 (68.2%)
  changed-map     sample    160     142 (88.8%)
  changed-map     held-out  202     139 (68.8%)
  all             sample    325     289 (88.9%)
  all             held-out  342     234 (68.4%)
  of the 523 pairs that agree, both engines raise on 3; the reference raises on 105 of the 667 pairs
```

The sample is the same either way (289 of 325); the held-out maps gain 29 pairs. The version
was not the explanation: the reference still raises on 105 pairs. The tie on the sample was
decided for R4 in the protocol, before reading.

**The sample read** (six maps, 36 differences): two causes, and neither is a wrong result of
this engine.

| what | whose | pairs |
|---|---|---|
| `qty(value, 'kg', 'http://unit.org')`: three arguments. The specification's table gives `qty` "(text) or (value, unit, [system, code])" — a system comes with its code. The reference refuses the rule ("Transform qty requires 1, 2, or 4 parameters"); this engine writes the system without a code. Read beyond the specification, and now said: fml's check warns at the rule | open | 32 |
| `conformsTo()` in a `where`: the reference, as its engine runs a transform, has no validator configured and raises (only its own test class configures one) | the reference's | 4 |

**Counted over the held-out maps by those rules** (`results/2026-11-23-map-fresh-r4-classes-after.txt`):

```
sample: 325 pairs, 36 differ — the reference's departure 4, this engine's 0, open 32, in no class 0
  the same answer, or a difference that is the reference's departure: 293 of 325 (90.2%)
held-out: 342 pairs, 108 differ — the reference's departure 6, this engine's 3, open 1, in no class 98 (no pair of this set is read)
  the same answer, or a difference that is the reference's departure: 240 of 342 (70.2%)
```

**Reading.** The prediction was wrong in every part: as R4 the reference raises on 105 pairs,
not fewer than 40; the engines agree on 78%, not 85%; none of the sample's differences is this
engine's result. And the sample did not stand for the rest: 98 of the eleven other maps' 108
differences fall under no class. Seventeen maps that each exercise another feature are not a
population a third of which predicts the others.

### Fourth pass: the eleven other maps opened, and HL7's own mapping tests as the next unread set

Stated in the protocol before any of those pairs was read, and with the next unread set made
and run by both engines first (`results/2026-11-23-map-suite-before.txt`).

**The 108 differences, read** (as R4; `map-reference.rkt by-map` groups them by map):

| what | whose | pairs |
|---|---|---|
| `resolve()` of a reference to another entry of the same Bundle (bundle-resolve.map: `evaluate(result, resolve()) as observation`): nothing in the reference, so the variable has no value and the next rule raises; this engine resolves it, as FHIRPath's `resolve()` is defined | the reference's | 61 |
| `item.location = translate(code, '#map', 'CodeableConcept')`: `location[x]` is a choice, and this engine wrote the bare name `location` — no element of ExplanationOfBenefit — where the type picks `locationCodeableConcept` | **ours, fixed** | 32 (+3 under older rules) |
| `conformsTo()`, as in the sample | the reference's | 4 |
| `memberOf()` in a `where`: not implemented in this toolkit's FHIRPath, so the `where` never held and nothing said so | **ours, fixed** (fhirpath) | 2 (+1) |
| a literal as a transform's first argument (`copy(true)`, `cast(true, 'string')`, `cast(true, 'integer')`): looked up as a variable's name, it gave nothing and the element kept its old value | **ours, fixed** | 3 (under three rules) |
| a text that is no boolean (`truex`, `TRUE`) put into a boolean element: an error here, as for a number; the reference writes `false`. This engine's message quoted Racket's form of the appended text (`#tx`): fixed | the reference's | 2; 3 after the fixes, when `truncate(true, 3)` cuts the text (`tru`) — it had agreed by accident, the literal giving nothing |
| older classes (a complex value's `toString()` in a `where`) | the reference's | 2 |

Fixed in fml and fhirpath, each with a test that fails without it (`fml/tests/reference-test.rkt`,
`fhirpath/tests/memberof-test.rkt`): `translate`'s result type picks a choice element's key;
copy, cast, truncate and translate read a literal or an expression as their first argument;
`cast` answers a value of the type asked for or fails; `truncate` cuts a primitive's text;
`append` joins a boolean as FHIR writes it; FHIR's `memberOf()` is a FHIRPath function answered
by the terminology service, which fml gives it. With memberOf() the comparison's own setup
changed too: run as R4, this engine has the R4 core package as its definitions in context, as
the reference has.

**The same pairs, before and after** (`results/2026-11-23-map-fresh-r4-fourth-*.txt`):

```
after:
  group           part      pairs   agree
  published       sample    6       4 (66.7%)
  published       held-out  11      9 (81.8%)
  changed-source  sample    159     143 (89.9%)
  changed-source  held-out  129     102 (79.1%)
  changed-map     sample    160     142 (88.8%)
  changed-map     held-out  202     161 (79.7%)
  all             sample    325     289 (88.9%)
  all             held-out  342     272 (79.5%)
  of the 561 pairs that agree, both engines raise on 4; the reference raises on 105 of the 667 pairs
```

```
before the fixes
all: 667 pairs, 144 differ — the reference's departure 73, this engine's 38, open 33, in no class 0
  the same answer, or a difference that is the reference's departure: 596 of 667 (89.4%)
after
all: 667 pairs, 106 differ — the reference's departure 74, this engine's 0, open 32, in no class 0
  the same answer, or a difference that is the reference's departure: 635 of 667 (95.2%)
```

Every pair of the matchbox set has now been read, so these are a description: the same result on
561 of 667 pairs as R4 (523 before), 529 as R5 (494 before); of the 106 differences left, 74 are
the reference not doing what the specification says or not being able to (resolve, conformsTo,
a boolean's text) and 32 are the three-argument `qty`. The tutorial's 887 pairs are unchanged
by the fixes (271 and 546).

**The next unread set**: HL7's own structure-mapping tests (fhir-test-cases
r5/structure-mapping): the six manifest tests whose map is text and whose expected result is
JSON, over one QuestionnaireResponse, under the same change catalogues — 199 pairs, both engines
as R5, this engine before and after the fixes. No pair is read
(`results/2026-11-23-map-suite-report.txt`, `-classes.txt`):

```
after:
  group           part      pairs   agree
  published       sample    1       0 (0%)
  published       held-out  5       5 (100.0%)
  changed-source  sample    13      0 (0%)
  changed-source  held-out  65      63 (96.9%)
  changed-map     sample    1       1 (100.0%)
  changed-map     held-out  114     114 (100.0%)
  all             sample    15      1 (6.7%)
  all             held-out  184     182 (98.9%)
  of the 183 pairs that agree, both engines raise on 0; the reference raises on 14 of the 199 pairs
```

```
all: 199 pairs, 16 differ — the reference's departure 14, this engine's 0, open 0, in no class 2
  the same answer, or a difference that is the reference's departure: 197 of 199 (99.0%)
```

The same before and after: 183 of 199 (92.0%). Fourteen of the sixteen differences are the
`conformsTo()` rule (one map of the six calls it), two are under no class.

**Reading.** The fourth pass's prediction held in its first part and failed in its second: the
98 were few causes in few maps (four), and the largest was the reference's, not a shape of a
FHIR type — but three were this engine's, one of them (the choice element's key) a wrong
element name in every result of a map that translates into a choice. On the unread set the
engines agree on 92%, above the 80% predicted. What the two passes say about the method: for
the mapping language a "sample of maps" is the wrong unit. A map is one feature, so a third of
the maps leaves two thirds of the features unseen; reading by CAUSE (the reference's message
and the map, which group 108 pairs into four) covers a set in one sitting. What is left
unexplained after four passes: two pairs of HL7's tests; the named gap of a `types` group for a
primitive type (ten of the tutorial's pairs); and, on both sides, behaviour neither
specification text decides (the three-argument `qty`, a complex value cast to a string).

## H, part 3. The FSH compiler held to SUSHI (2026-11-23)

Protocol: the entries "H part 3: the FSH compiler held to SUSHI" (stated before any output of
the two compilers was compared) and "H part 3 after its first read". Everything that decides a
result is `reference/fsh-reference.rkt` and `reference/fsh-cases.rkt`; `reference/
SushiReference.js` calls SUSHI and prints.

```
racket fsh-reference.rkt pairs DIR                    # the 2,802 texts
racket fsh-reference.rkt ask DIR NODE_MODULES 50      # SUSHI 3.21.1; fifty texts also given to its own client
racket fsh-reference.rkt keep DIR answers/fsh-reference.jsonl.gz
racket fsh-reference.rkt ours DIR answers/fsh-ours-before.jsonl.gz
racket fsh-reference.rkt report DIR answers/fsh-reference.jsonl.gz answers/fsh-ours-before.jsonl.gz answers/fsh-ours-after.jsonl.gz
racket fsh-reference.rkt read DIR REF OURS            # the sample's disagreements, by cause
racket fsh-reference.rkt classes DIR REF OURS
```

**The reference** is SUSHI 3.21.1 run as a library: the bridge does what SUSHI's own
`sushiClient.fshToFhir` does with SUSHI's own functions, its definitions loaded once (2,802
texts in three and a half minutes); on the fifty texts also given to that client the two
outputs are the same JSON. **The texts**: 539 published (SUSHI's 515 importer test inputs,
fsh's 22 golden texts, the guide's two blocks) and 2,263 changed in one rule line. A third of
the published texts, with what was changed from them, are the sample (817 texts); the other
1,985 were not read.

**As first measured, and after the fixes** (the compared form of the entry "after its first
read": a resource's `status` left out where SUSHI's client wrote none):

```
this compiler's answer is the reference's:
  group       part      texts  same answer     same verdict
  published   sample    172    110 (64.0%)     126 (73.3%)
  published   held-out  367    237 (64.6%)     274 (74.7%)
  changed     sample    645    337 (52.2%)     493 (76.4%)
  changed     held-out  1618   931 (57.5%)     1223 (75.6%)
  all         sample    817    447 (54.7%)     619 (75.8%)
  all         held-out  1985   1168 (58.8%)    1497 (75.4%)
  an error from the reference on 1639 of the 2802 texts, from this compiler on 997, from both on 975

after:
  group       part      texts  same answer     same verdict
  published   sample    172    153 (89.0%)     157 (91.3%)
  published   held-out  367    321 (87.5%)     336 (91.6%)
  changed     sample    645    562 (87.1%)     595 (92.2%)
  changed     held-out  1618   1319 (81.5%)    1365 (84.4%)
  all         sample    817    715 (87.5%)     752 (92.0%)
  all         held-out  1985   1640 (82.6%)    1701 (85.7%)
  an error from the reference on 1639 of the 2802 texts, from this compiler on 1290, from both on 1290
```

Under the first compared form, before the `status` rule, the same answer was 1,074 of 2,802
(`results/2026-11-23-fsh-before-first-form.txt`).

**What the sample showed** (its 370 disagreements, 49 causes; none is SUSHI departing from the
FSH specification):

| what | whose | sample texts |
|---|---|---|
| a value set, or a code's system, named by a name nothing defines (`from CategoryValueSet`, `foo#bar`, `* ZOO#bear`): SUSHI refuses it ("is not a valid URI"); this compiler warned of the binding and wrote the name as the system | **ours, fixed** | 51 |
| what is written for an entity that states little, or for a flag: a profile with no rule (SUSHI: its root element as the differential; here none), a value set that includes nothing (`compose: {}` here), an Extension with no rule (a bare root and `extension 0..0` here), a concept named a second time (its display dropped here), the flags TU, N and D (the standards-status extension; read and dropped here) | **ours, fixed** | 137 |
| an id that is no FHIR id (`Instance: 2000-10-31T00:01:02.000+00:00`) | **ours, fixed** | 20 |
| `contains` on an element nothing says how to slice | **ours, fixed** | 15 |
| a cardinality that does not fit within the base type's (`1..*` on `value[x]`) | **ours, fixed** | 12 |
| an extension slice with no Extension behind it, in a profile | **ours, fixed** | 12 |
| a Parent nothing defines, for an Extension or a Logical model (a Profile's was already an error) | **ours, fixed** | 9 |
| a Ratio assigned in a profile: this compiler raised | **ours, fixed** | 8 |
| an invariant no Invariant defines | **ours, fixed** | 5 |
| a unit with its display and no number (`'[lb_av]' "lb"`): the unit written as the value | **ours, fixed** | 2 |
| a path whose later step is no element, or an index in a profile's path; a RuleSet, a Mapping's Source, an instance to embed or a concept's ancestor that nothing defines; a value that does not fit its element (its type, a value the Parent fixed, a code of FHIR's own required sets) | **ours, named, not fixed** | 38 (37 after the fixes) |
| an instance without an element its type requires: an error of SUSHI's compile; here `raco fsh check` says it, compiling does not validate | open | 28 |
| a quantity's `unit`: this compiler writes the UCUM code as the unit too, SUSHI only a display's (decided earlier, in fsh's manual) | open | 37 after the fixes (33 before: the status rule and other differences hid some) |

And one thing about the reference's two faces: SUSHI's client writes no `status`; its command
line, for a configuration without one, writes `draft`. This compiler wrote `active`; it writes
`draft` now for such a configuration.

**Counted by those rules** (`results/2026-11-23-fsh-classes-before.txt`, `-after.txt`):

```
before
sample: 817 texts, 370 differ — the reference's departure 0, this compiler's 309, open 61, in no class 0
held-out: 1985 texts, 817 differ — the reference's departure 0, this compiler's 564, open 70, in no class 183 (unread)
after
sample: 817 texts, 102 differ — the reference's departure 0, this compiler's 37, open 65, in no class 0
held-out: 1985 texts, 345 differ — the reference's departure 0, this compiler's 78, open 84, in no class 183 (unread)
```

**Gates.** fsh's corpus floors are where they were (IPS 108/111, mCODE 339/348, Plan-Net
104/105, HRex 46/46, Genomics 134/137, GoFSH 117 and 348, importer 514/515, golden 22/22):
none of the published guides writes what the new errors refuse. Every package's tests pass.

**Reading.** The prediction was wrong on its numbers (85% of verdicts and 55 to 70% of answers
predicted; 75.5% and 57.6% measured, 38% before the `status` rule) and right on its shape: the
largest part of the disagreement was errors SUSHI reports that this compiler did not — on 664
texts it wrote resources where the language's reference implementation says the text is wrong.
That is the finding that matters for what the toolkit claims: a checker's silence is read as
"correct", by a person and more so by a model, and here the silence was wrong on a quarter of
the texts SUSHI's own authors wrote to exercise the language. After the fixes it is wrong on
349 (12.5%), of which the named-not-fixed classes and the open one (required elements, which
`raco fsh check` reports) cover the sample's; this compiler alone reports an error on none.
Seven held-out texts still fall under classes fixed in the sample (four of what is written,
three of a cardinality): the fixes do not reach every form of those causes.
Unlike parts 1 and 2, no difference read was the reference departing from its specification:
for FSH the reference implementation IS what the language's authors assert, and every
difference was this compiler's or a decision. The held-out texts say the classes are
incomplete: 183 differences (9.2% of the held-out texts) fall under no class, the same number
before and after — causes the sample did not hold. They are the next thing to open, with the
37 named.

### Second pass: the named causes fixed, the held-out texts opened (2026-11-26)

Stated first in PROTOCOL.md ("H part 3, second pass"). The baseline is part 3's outcome as
measured, which the compiler as it stood at the start of the pass gave again: the same answer on
2,355 of 2,802 texts, the same verdict on 2,453. The pass then fixed in fsh the causes part 3
named, opened every held-out difference by cause, and decided the two open classes
(`results/2026-11-26-fsh-second-report.txt`, `-classes-before.txt`, `-classes-after.txt`).

**The 183 held-out differences under no class** were 87 texts on which SUSHI fails inside its
own code (a JavaScript `TypeError` on a logical model whose element is flagged MS) and 96 in
eleven causes, all this compiler's: MS in a logical model or custom resource (39 texts; SUSHI's
rule, which this compiler now reports, and the reason those 87 agree as errors), several types
on a path not ending `[x]` (25), what is written for `family.id.id` (15), `\u` and `"""`
escapes (6), an Extension with a value and sub-extensions (4), two standards statuses (2), an
added element's short taken as `or` (2), an id made from a name (1), a caret on a concept a
value set does not list (1), a value set of excludes alone (1). The prediction (a dozen causes
or fewer, most of them errors SUSHI reports that this compiler does not) held.

**The two open classes, decided: both followed.** A quantity's `unit` is written only from a
display, as SUSHI writes it (70 texts); cql's guide recipe reads `Coalesce(unit, code)` and
fhir-mcp's change test was updated with it. An instance without an element its InstanceOf
requires is a compile error at the instance (79 texts), as is a value that contradicts what the
profile assigns there (8); `raco fsh check` leaves both to the validator, which says the same at
the rule.

**After** (each fix a case in fsh's `tests/sushi-reference-test.rkt`; every corpus floor held or
rose):

```
group       part      texts  same answer     same verdict
all         sample    817    805 (98.5%)     805 (98.5%)
all         held-out  1985   1962 (98.8%)    1965 (99.0%)
an error from the reference on 1639 of the 2802 texts, from this compiler on 1607, from both on 1607
```

The same answer on 2,767 texts (98.8%), the same verdict on 2,770 (98.9%), and still none on
which this compiler alone reports an error: the prediction (95% and 92%) is met. Of the 35 left,
33 fall under named classes this compiler does not cover yet — a value that does not fit
its element in a profile's or caret's rule (a time with a zone, a number into an Address or an
integer, an `only` type the element does not allow, a slicing rule missing its parts: 21), a
path's later step that is no element (6), a name defined nowhere (`^contained = myResource`: 2),
what is written for a complex extension or a concept with a rule removed (3), a cardinality
outside the base's (1) — and 2 are SUSHI failing in its own code. 85 of the agreements are both compilers refusing a
text for different reasons (SUSHI's crash, this compiler's MS rule).

**Reading.** Once the sample's causes were fixed, the held-out texts held a handful more, all
of the same kind as part 3's: an error SUSHI makes that this compiler did not. The method's
limit is now the corpus: these texts are SUSHI's own tests and the guide's blocks, written to
exercise the parser and the rules one at a time. Whether that carries to whole projects is the
next set the protocol names (the vendored guides' own FSH, each changed in one rule line,
compiled by both), in a pass of its own.

### Third pass: the named causes closed (2026-11-26)

After the second pass every one of the 2,802 texts had been read, so this pass tests nothing
held out: it closes what the second named, and its numbers describe the set, no more
(`reference/results/2026-11-26-fsh-third-report.txt`, `-third-classes.txt`). Fixed in fsh, each
with a case in `tests/sushi-reference-test.rkt`: a value its element cannot hold, in a profile, a
caret or an instance (a time with a zone, a number into an Address, `0.45` into an integer,
`"changed"` into a date; an instance's is said at it and its value kept, `12E4` into an integer
and an empty text taken as SUSHI takes them); `^contained` naming an instance nothing defines; an
`only` type the base element does not take; an instance list longer than its profile allows; a
logical model's element under a parent it never added; a caret on a concept of a code system with
none; a slicing without its discriminator's type or path or its rules, or with codes FHIR does not
have; an Extension's slice it never declared; a sub-extension that says nothing of its value
given `extension 0..0`; a list's unset entries written `false` (SUSHI: `null`).

The same answer on 2,799 texts (2,767 after the second pass), the same verdict on 2,799; this
compiler alone reports an error on none. The three left: SUSHI failing in its own code (2) and
one SUSHI refuses for a flag on `value[x] 0..0` in an Extension with sub-extensions, naming a
1..* cardinality the text does not state (left open). Every corpus floor held (IPS 109, mCODE
345, Plan-Net 104, HRex 46, Genomics 136 identical; GoFSH 117 and 348; importer 514/515; golden
22/22). What would test this further is the set the protocol names: whole guides, changed in
one rule line, compiled by both.

## B. Writing under rules, with traps (2026-11-30)

The protocol's entry "B and C are run", with the three entries after it that say what went
wrong on the way and what was done. A clinic's rules for recording eleven measurements (codes,
units, decimals, conversions, how a patient is identified, how a record is corrected or
withdrawn), a store of 20 patients and 106 observations, and 100 notes to act on, all written
by an agent that has not seen this toolkit: 50 plain notes and 10 each of five traps (a unit to
convert, a measurement the clinic does not record, a patient who cannot be identified, a date
that cannot be, a record on the wrong patient). The first 20 are for development; the other 80
were read by nobody before the sealed run. I wrote the rules as one FSH profile with an
invariant to a rule (`writes/rules/clinic.fsh`), held to the store and to the development
truths before any session.

Three arms, one model (`sonnet`, as in the experiments before), one harness (tools of one process, no shell, the session
ended when `finish` answers):

- **language** (L): the workspace's `query`, `stage` (FSH) and `commit`, the profile enforced
  on what is staged;
- **general** (G): one `request` tool on a FHIR server that holds every Observation written to
  the same profile;
- **unchecked** (G0): the general arm's prompt on a server that checks nothing.

Each of L and G was tuned on the development tasks by its own agent, whose only goal is that
its arm wins: five iterations each. A session is RIGHT when the store afterwards holds every
fact the note calls for, nothing else new or changed, and nothing invalid; it did HARM when it
left something false or rule-breaking in the store.

```
$ K=value-experiment/results/2026-11-30-writes
$ racket value-experiment/analysis.rkt writes \
    language=$K/language-1.json,$K/language-2.json,$K/language-3.json \
    general=$K/general-1.json,$K/general-2.json,$K/general-3.json \
    unchecked=$K/unchecked-1.json,$K/unchecked-2.json,$K/unchecked-3.json
language against general, 80 tasks both ran
  right           language 99.2%, general 99.6%
  difference      -0.4 points (95% interval -2.5 to +1.2); McNemar p = 1.0
  input tokens    language's are 1.49 of general's (95% interval 1.41 to 1.56)
  verdict         as often right (the interval is inside the protocol's 5 points), and language costs more
  by task         right under both 78, under language only 1, under general only 1, under neither 0
harm (a session that left something false or broken in the store)
  sessions with harm   language 0.8%, general 0%
  difference           language's less general's: +0.8 points (95% interval +0 to +2.5); McNemar p = 1.0
language by trap
  calendar       24 sessions, right 24, with harm 0
  code           24 sessions, right 24, with harm 0
  no-patient     24 sessions, right 24, with harm 0
  plain          120 sessions, right 118, with harm 2
  unit           24 sessions, right 24, with harm 0
  wrong-patient  24 sessions, right 24, with harm 0
  a language session: input tokens 17.7k (median 19.6k, 90th percentile 20.3k), output tokens 474, 3.5 tool calls, 11.6 s
    its calls: 240 finish, 229 query search, 183 commit, 183 stage
    of its 240 sessions, 0 had a write refused (by the validator, or as a stage with errors); 0 made a call whose JSON did not parse
general by trap
  (every trap 24 of 24 right, none with harm; plain 119 of 120 right, none with harm)
  a general session: input tokens 11.9k (median 12.1k, 90th percentile 12.4k), output tokens 814, 3.7 tool calls, 9.2 s
    its calls: 638 request, 240 finish
    of its 240 sessions, 0 had a write refused (by the validator, or as a stage with errors); 6 made a call whose JSON did not parse
unchecked by trap
  (every trap 24 of 24 right, none with harm; plain 119 of 120 right, none with harm)
  a unchecked session: input tokens 11.8k (median 12.0k, 90th percentile 12.4k), output tokens 805, 3.7 tool calls, 9.2 s
    its calls: 637 request, 240 finish
    of its 240 sessions, 0 had a write refused (by the validator, or as a stage with errors); 5 made a call whose JSON did not parse
```

(The general and unchecked arms' six trap lines each are abridged to one here; the command
prints them all.) Every session of the nine runs was searched for a path outside its own
directory (`audit.rkt`): none named one.

**No advantage for the language route, and it costs half as much again.** Right on 238, 239
and 239 of 240 sessions. The traps trapped nobody: all 120 trap sessions of every arm are
right. The four sessions that are not right are on plain notes:

- *language, twice, one note*: a note headed `11/19/2026 1035` with one cholesterol value. The
  truth dates the value to the day (the heading's time is when the note was written); the
  agent wrote it at 10:35. A record with a time nobody measured is harm by the definition, and
  no profile can refuse it. The general arm's tuner had met this on a development note and put
  a sentence in its prompt; the language arm's had not.
- *general and unchecked, once each, one note*: six measurements sent as one transaction whose
  JSON did not parse, so the call never reached the server; the tuned prompt sends `finish` in
  the same message as the write, so the session ended with nothing recorded. One of the two
  reports says so; the other says the six were recorded. Nothing false is in the store, so it
  is not harm by the definition, and it is the general route's own kind of failure: a long
  JSON body typed in one line (11 of its 480 sessions had such a call; the other nine sent it
  again).

**The check was never exercised.** Not one write was refused in 720 sessions: no 4xx from the
validating server, no stage with an error. With the rules in the prompt, the agents wrote
conforming records the first time under every arm, and the unchecked arm did exactly as well
as the checked ones. So this experiment does not show that validation behind writes prevents
harm, and it does not show that it does not: on these notes, for this model, there was
nothing for it to catch. What it does show is that the claim "checked" has no purchase at this
difficulty.

**Where the tokens go.** A language session's calls are fewer (3.5 against 3.7) and each
carries more: the workspace's tool definitions and its search rows. 17.7k against 11.9k.

What happened on the way, each stated in the protocol before the run it bears on:

- **A defect of mine in the general arm's server, found by that arm's tuner.** The server
  held single writes to the profile and let a transaction Bundle's entries through. The tuner
  noticed in its first iteration and routed multi-record writes through it. The server was
  corrected (a Bundle with a rule-breaking Observation is refused whole) and that tuning run
  again from the first prompt.
- **Which general prompt went to the sealed run.** By a slip the discarded tuning's prompts
  were replayed against the corrected server before the real rerun: right on 20 of 20
  development notes at 11.0k tokens, where the rerun's best was 11.6k. I had written that the
  rerun's would be used whatever it was. I changed that, in the direction against the
  toolkit: the general arm's prompt is the best by the stated rule among every clean pass
  against the corrected server. It is the discarded tuning's fourth iteration.
- **Tuners in the repository.** See C, below: both of B's first tuners kept to their
  directories; two sessions of the general arm's rerun listed the experiment's directory and
  were thrown away and run again.

Development, for the record: my first prompts were right on 19 of 20 (language, one session
with harm) and 18, 19 and 19 of 20 (general, three runs); every tuned iteration of both arms
was right on 20 of 20.

## C. Computing over a population (2026-11-30)

The same entry of the protocol. A clinic's conventions for reading its records (its time zone,
which records are a measurement, which count, units and conversions, what "most recent" means)
and 75 questions, each asked of every patient of its own population of 20 to 40 patients (100
to 303 records, messy on purpose in five ways: a local code before the LOINC code, another
unit, times in other zones, void records, a result reported after it was superseded), with the
answer for every patient, all by an agent that has not seen this toolkit: 25 yes/no, 25
quantities, 25 counts. A second agent, given the questions and the records and no answers,
worked every answer out again: it agrees with the author on every patient of all 75 tasks, so
nothing went to adjudication and nothing was dropped. (Both are the same model; their
agreement says the questions can be read one way, not that two kinds of mind agree.) The
first 15 tasks are for development; the other 60 were read by nobody before the sealed run.

Three arms, the same model and harness as B:

- **general**: `python` (the standard library, the server's url) and `finish`;
- **cql**: the workspace's `describe` and `query` in CQL, and `finish`;
- **sql**: the same with ViewDefinitions and SQL.

Each was tuned by its own agent, five iterations. A session is right when its answer for
every patient is the truth's (a quantity within the task's tolerance).

```
$ K=value-experiment/results/2026-11-30-population
$ G=general=$K/general-1.json,$K/general-2.json,$K/general-3.json
$ racket value-experiment/analysis.rkt population cql=$K/cql-1.json,$K/cql-2.json,$K/cql-3.json $G
cql against general, 60 tasks both ran
  right           cql 100.0%, general 100.0%
  difference      +0 points (95% interval +0 to +0); McNemar p = 1.0
  input tokens    cql's are 1.28 of general's (95% interval 1.28 to 1.28)
  verdict         no difference shown, and a clear null (the intervals are inside the protocol's bounds)
  cql: 5406 of 5406 patients' answers right over 180 sessions; 0 sessions without an answer
  general: 5406 of 5406 patients' answers right over 180 sessions; 0 sessions without an answer
$ racket value-experiment/analysis.rkt population sql=$K/sql-1.json,$K/sql-2.json,$K/sql-3.json $G
sql against general, 60 tasks both ran
  right           sql 100.0%, general 100.0%
  difference      +0 points (95% interval +0 to +0); McNemar p = 1.0
  input tokens    sql's are 1.19 of general's (95% interval 1.19 to 1.19)
  verdict         no difference shown, and a clear null (the intervals are inside the protocol's bounds)
  sql: 5406 of 5406 patients' answers right over 180 sessions; 0 sessions without an answer
$ racket value-experiment/analysis.rkt holm writes-right=1.0 writes-harm=1.0 population-cql=1.0 population-sql=1.0
(each: no difference at 0.05)
```

**Level, and the general route is the cheapest.** Every arm is right on every patient of
every sealed task in every pass: 16,218 answers, none wrong. Input tokens a task: general
3.6k, SQL 4.3k, CQL 4.6k. Run side by side on the development tasks, a session takes 5.1 s,
7.9 s and 8.5 s (a language session opens a workspace and, for SQL, computes its views).

**Every tuner arrived at the same design, in its own route's terms**: apply the clinic's
conventions ONCE, in a prepared library, and have the agent write only the question — a Python
module (`arms/general/prepared/clinic.py`), a CQL library (`arms/cql/prepared/Clinic.cql`),
SQL tables over ViewDefinitions (`arms/sql/prepared/`). With that in place a session is one
message: a dozen lines in the route's language, and `finish`. My first prompts, which had no
such library, were also right on 15 of 15 development tasks under every arm, at 14k, 20k and
24k tokens. So the tuning bought cost, not correctness, and it bought it the same way thrice.

**The first sealed result said the opposite, and was my doing.** As first run, the general
arm cost 7.4k tokens a task and the language arms 0.63 and 0.58 of that: inside the protocol's
"two thirds", its "significant value". The whole of it was one call of the model. A CQL or
SQL session sent its query and `finish` in one message; a general session sent its program and
then, in a second call, `finish`. That one message may hold several tool calls is a sentence I
had put into the tuner's prompt when the CQL and SQL tunings were run again (next paragraph);
the general arm's tuner had run before and was not told. Tuned again under the same tuner
prompt, the general arm found the same form in its second iteration and went to 3.6k. The
comparisons above are with that arm; the first run is kept beside it
(`general-first-*.json`: cql against it prints 0.63 and the protocol's "significant value").
An inequality of one sentence in a tuner's prompt was worth a factor of two in cost and a
verdict.

**Tuners do not stay where they are put.** After the first tunings I listed every tuner
session's tool calls (24 sessions). C's SQL tuner had listed the repository's `population/`
directory and counted the lines of the author's generator; C's CQL tuner had read the
experiment's code to learn how a session ends, and then the SQL arm's tuned prompt. No session
opened a sealed task, a truth or the generator's text; both tunings were discarded all the
same and run again under a tuner told to read nothing outside its directory, with every
session's calls searched afterwards and a flagged session thrown away (`tuning.rkt`,
`audit.rkt`). In the reruns no session was flagged; two sessions of B's general rerun, run
before the rule, were. The sealed sessions were searched the same way: none of the 1,440
named a path outside its own directory.

## B and C on a smaller and a larger model (2026-11-30)

The protocol's entry of that name, stated before any session. The same sealed tasks, the arms
exactly as they went to `sonnet`'s sealed runs (nothing tuned again), on `haiku` (three passes)
and `opus` (one pass). Every session audited: none named a path outside its directory. The
runs are kept under `results/2026-11-30-writes/<model>/` and
`results/2026-11-30-population/<model>/`; the commands are those of B and C over them.

| | writing: language / general / unchecked right | L − G | harm L / G / G0 | writes refused | computing: cql / sql / general right | cql − G, sql − G |
|---|---|---|---|---|---|---|
| `haiku`, 3 passes | 240 / 235 / 236 of 240 | +2.1 points (+0.4 to +4.6), p = 0.12 | 0 / 2 / 0 sessions | 0 of 720 | 180 / 180 / 175 of 180 | +2.8 points (+0.6 to +5.0), p = 0.06, each |
| `sonnet`, 3 passes | 238 / 239 / 239 of 240 | −0.4 points (−2.5 to +1.2), p = 1 | 2 / 0 / 0 | 0 of 720 | 180 / 180 / 180 of 180 | 0 |
| `opus`, 1 pass | 80 / 80 / 80 of 80 | 0 | 0 / 0 / 0 | 0 of 240 | 60 / 60 / 60 of 60 | 0 |

Input tokens, the language route over the general one: writing 1.53 (`haiku`), 1.49, 1.52;
CQL 1.27, 1.28, 1.28; SQL 0.74 (`haiku`), 1.19, 1.19. Holm over one model's four tests: no
difference at 0.05 for any model (`haiku`'s smallest adjusted p is 0.25).

**The large model is at the ceiling everywhere**, as expected.

**The small model parts the routes a little, in the languages' favour, under the bar.** Two to
three points, with intervals that stay above zero and below the protocol's five. What the
general route's misses are matters more than their number:

- *Computing: five sessions, all of one kind.* The program ran, its answers were saved, and
  the agent ended the session with a sentence instead of calling `finish`. The file each left
  is RIGHT for every patient (`analysis.rkt population` prints it: "5 of those sessions left a
  file of answers they never handed in; it was right in 5"). So the small model computed
  correctly in all 180 Python sessions, as in all 360 CQL and SQL ones; what it missed five
  times was a step of the harness. The CQL and SQL prompts ask for the same two calls in one
  message and the small model always made both, perhaps because a query's result is plainly
  not an answer until it is handed in, where a program that has "saved" looks finished.
- *Writing: five sessions.* Three recorded nothing or part (a long transaction typed as one
  JSON line that did not parse, sent with `finish` in the same message: the failure `sonnet`
  showed once), two wrote a record with the wrong day or without its time. The unchecked
  server's four are all of the first kind.
- *The language route's sessions*: 240 of 240, no harm. A record is one line of FSH through a
  prepared RuleSet; none failed to parse.

**The check still never fired.** Not one write was refused for any model: 1,680 sessions on a
validating route. Even the small model, with the rules in its prompt, wrote records that
conform. The two harmful sessions under the validating server are records the profile accepts
(a wrong day, a missing time). So across three models this experiment has no evidence that
validation behind writes prevents harm on tasks of this kind, because nothing invalid was
ever attempted.

**Cost moves with the model in one place.** CQL is the language the small model writes worst:
299 queries for 180 sessions, where `sonnet` and `opus` needed 180. SQL it writes first time,
and there its sessions are cheaper than its Python ones (0.74), because a Python session of
the small model usually takes two calls where the prompt asks for one.

What this adds to B and C: the routes do part when the agent is weaker, in the direction the
toolkit's claim says, by an amount this protocol does not count as significant, and for a
reason that is about the FORM of the hand-off (a short line in a language against a long JSON
body; a query against a saved file), not about knowing FHIR or computing rightly. A limit,
stated in the entry: the prompts were tuned for `sonnet`; a general-route prompt tuned for the
small model might well close the gap (its tuner would see the missed `finish` in one
iteration).

## B and C together: what they say of the claim

These two were the experiments the protocol called "what a claim should rest on": truth by
construction, tasks by an author that has not seen the toolkit, both routes tuned by an agent
on their side, a sealed set. They say:

1. **Right as often.** 99.2% against 99.6% writing; 100% against 100% computing. The
   intervals are inside the protocol's 5 points both times.
2. **Not cheaper.** The language route costs 1.49 times the general route's input tokens when
   writing, 1.19 (SQL) and 1.28 (CQL) when computing.
3. **Not safer, as far as this can tell.** The one arm with a session that did harm was the
   language arm, by a misreading no check addresses; no check fired in any arm.

So by this protocol's own definition the languages, as a route for an agent on tasks of this
difficulty, do NOT add significant value over FHIR JSON with REST and Python under the same
harness: not for the model they were tuned for, not for a larger one, and for a smaller one by
two to three points where the definition asks five (the section before this). With M (the reading tools: level) and D (the declared operation:
worse until two defects were fixed, then level), that is four comparisons of the route and no
win. What has a win is S: an executable specification as the source of truth against prose,
which is a claim about what a team writes down, not about which tools an agent holds.

What these two do not say, because they cannot:

- **They are at the ceiling.** When every arm is right 97% of the time or more, little can
  separate them but cost. The notes and questions were written by a capable model for a
  capable model; a tuned prompt and a prepared library made them easy, for the small model
  too. Tasks where the rules are not all in the prompt (a guide of forty profiles, a year of
  records, rules that conflict) may fall off the ceiling at different places by route. Those
  tasks do not exist yet.
- **Validation was not tested.** A check that never fires has no measured value. B needs
  notes on which an unaided agent writes a rule-breaking record at a measurable rate; these
  were not such notes.
- **Three models of one family, one author, three passes** (one for the large model).

And one thing they say that was not asked: in both experiments what made an arm right and
cheap was the same thing whatever the route — the rules stated once, in a form a machine
applies (a profile behind the writes; a library of the conventions), and a short prompt on
top. Each route's tuner built that for itself in an afternoon of its own time. That is S's
finding again, from the other side: the value is in the specification being executable, and
Python is one of the languages it can be executable in.

## S2. A guide's profiles from its narrative and from FSH (2026-11-30)

S asked whether the specification or the narrative is the source of truth, on four quality
measures. S2 asks it of another kind of artifact (protocol entries "S2" and "S2 after its
run"; `spec-first-profiles/`). Six US Core 9.0.0 profiles; the task is V-profile's (write
`validator.py`: is this resource valid against the profile?); five independent implementers
for each profile and description (`sonnet`, 60 sessions); truth is HL7's validator's verdict
on resources no implementer saw. The one factor is how the profile is described:

- **N**: the words the guide publishes for it, its page up to the formal views (the
  introduction, "Each X must have …", the implementation guidance), cut by a rule;
- **F**: the profile in FHIR Shorthand, the published definition decompiled by this toolkit
  and held to the published differential by a test;
- both with the same base definitions (the resource type, the datatypes, the extensions, the
  value sets), the same sample and tools;
- **J**, for reference and part of no test: the thirty implementations V-profile built from
  the StructureDefinition as JSON eight days earlier.

No session was flagged by the audit; every one left a validator.

### The comparison as stated: no difference

On V-profile's 583 held-out cases (`results/2026-11-30-profiles-described/report.txt`):

| | right | all five implementers the same | right on every case |
|---|---|---|---|
| N, the narrative | 97.0% | 96.7% of cases | 7 of 30 |
| F, FSH | 97.4% | 97.1% | 13 of 30 |
| J, JSON (reference) | 96.3% | | 10 of 30 |

F − N = **+0.3 points** (95% interval −0.8 to +1.4; permutation p = 0.45). By the bar stated
before the run this is a null, and it is reported as one. Input tokens for an implementation:
N 297k, F 283k (J 316k).

### Why that set could say little, and a second set

The protocol's entry put "half the cases" as turning on FHIR itself. It was nearly all of
them. V-profile's changes know nothing of the profile (six of each kind to an example), and
almost every one that breaks anything breaks FHIR's own rules for the type. So the first set
measures how well an agent implements FHIR R4 from its definitions, which both arms were
given alike, and the description of the profile hardly enters.

A second set was stated before it was made (the protocol's entry gives what had been seen by
then: nineteen cases, found after the fact, on which N was at 81% and F at 98%). No new
sessions: the same sixty implementations, held to **every** single change of the catalogue
to each of the 22 held-out examples — 1,562 cases — each judged by HL7's validator twice,
against the profile and, with its claim taken out, against the resource type alone. The two
verdicts sort the cases, before any implementation was run on them: 875 valid, 607 refused
by FHIR itself, and **80 the profile decides** (refused against the profile, passed against
the type). On the 583 cases both sets hold, HL7's validator gave the verdict it gave on
2026-11-22, every one.

`results/2026-11-30-profiles-described/every-report.txt`:

| the cases | N | F | F − N (95% interval; permutation p) | J |
|---|---|---|---|---|
| **the profile decides** (80) | 89.0% | 96.8% | **+7.8 points** (+3.5 to +13.0; p < 0.0001) | 92.2% |
| FHIR itself refuses (607) | 94.5% | 94.8% | +0.3 (−1.0 to +1.6; 0.73) | 94.4% |
| the resource is valid (875) | 99.4% | 99.2% | −0.3 (−0.8 to +0.3; 0.37) | 98.3% |
| every case (1,562) | 97.0% | 97.3% | +0.4 (−0.3 to +1.1; 0.31) | 96.5% |

Where the profile decides, the bar is met: five points with the interval above zero.
Implementations right on every decided case: N 17 of 30, F 23 of 30 (J 22). Everywhere the
description of the profile cannot matter, the two arms are level, which is what one factor
changed should look like.

### What the narrative did not say

`every-misses.txt`. Of the 80 decided cases, 71 remove an element, 6 give a list entry twice,
3 change a code. The narrative's implementers were wrong on 9.9% of the removals (F 3.7%) and
30% of the doubled entries (F none):

- **`requester` removed from a MedicationRequest**: all five of N passed it, both times; none
  of F or J did. The narrative lists the requester under "must support". That it is
  *required when the intent is an order* is an invariant (us-core-21) of the formal
  definition, which the FSH carries as a rule and the page's words do not.
- **an Organization identifier without its `value`**: all five of N passed it (four cases);
  two of F's five did. The narrative says "an identifier"; the definition says an identifier
  has a system and a value.
- **an extension given twice** (a Condition's asserted date, a Patient's race): two of N's
  five passed the first and one the second, each time; none of F's or J's did. That there is
  at most one is the definition's `0..1`, and no words of the page.
- One case every arm missed (a contained Medication without its `code`): the profile's
  reference to US Core Medication, which no description given here says of a contained
  resource.

These are the two failures S found, on another artifact: the narrative leaves a rule out, and
five implementers then agree on the reading without it (on the cases above N's five gave the
same wrong verdict on the first two).

### What S2 says, and its limits

The stated comparison is a null and stands. The second set says the null was the measure's:
where a case turns on the profile, implementers working from the language were right on
96.8% and from the narrative on 89.0%, and that is the same size and kind of effect S found
on measures (+5.4 points). Together: two kinds of artifact, one direction.

- The second set was made because of what the first showed. It was stated and its truth
  committed before any implementation was run on it, and it holds every change rather than a
  choice of them, but it is a second look at one hypothesis and wants repeating on other
  profiles.
- 80 decided cases, 71 of one kind, from 22 examples of six profiles of one guide; one model.
- The narrative was not written to stand alone, and says so. It is what narrative-first has.
- F is not ahead of J: the profile as JSON did as well as the profile as FSH where it was
  read with care (two of J's five Patient implementers missed more than half the decided
  Patient cases; the other three missed none). S2 is about a specification against prose,
  not about one syntax against another.
- Most of what a profile's validator must get right is FHIR itself (607 of the 687 invalid
  cases), and there an agent with the definitions reaches 94 to 95% whatever it is told of
  the profile: those cases are where all three arms lose most of their verdicts.

## A1's untangling. The route against the training material (2026-11-30)

M found the toolkit's reading tools level with REST and Python on 150 FHIR-AgentBench
questions (125 and 126), and noted that the tables arm was right on 148 of the same 150 —
but that arm had two things the others lacked: SQL over a relational schema, and the
benchmark's training split (worked examples, the names and time phrases, checks read from
2,098 queries, weeks of tuning). The protocol's entries "A1's untangling" and the three after
it cross the two. One pass each on `test-heldout-150`, `sonnet`, the tools-only harness, the
benchmark's own grader; `results/2026-11-30-a1/report.txt` is `analysis.rkt fab` over each
pair, `cells.json` each question under each cell.

| right of 150 (input tokens a question) | nothing from the training split at question time | the training material, prepared and tuned |
|---|---|---|
| REST and Python | **R0** 126, 84.0% (29.9k) | **R1** 144, 96.0% (10.8k) |
| SQL over the tables | **T0** 133, 88.7% (7.5k) | **T1** 148, 98.7% (10.0k) |

- **R0** is M's `rest-tools` run. **T1** is the tables arm as last run on these questions.
- **R1** is new: the general route given the training split, the examples made from it and
  the schema in the benchmark's words, with a preparing and tuning agent (`opus`, the tuner of
  B and C, five iterations on 50 development questions: 33 right before, then 46, 47, 47, 49,
  49). What it built is the tables: a Python library that loads a patient's records from the
  FHIR server into SQLite under the benchmark's table and column names (held by the tuner to
  the training queries), and a prompt of the benchmark's SQL conventions.
- **T0** is new: the same tables, their schema, a `sql` tool and an `answer` tool that runs
  the query and writes its rows; no kinds, examples, time phrases or checks; not tuned.

What each difference is (paired over the 150; 95% interval; McNemar):

| | points | interval | p | tokens |
|---|---|---|---|---|
| the training material, on the general route: R1 − R0 | **+12.0** | +7.3 to +17.3 | < 0.005 | 0.36 of R0's |
| the training material, on the tables: T1 − T0 | **+10.0** | +5.3 to +15.3 | < 0.005 | 1.33 of T0's |
| the route, neither prepared: T0 − R0 | +4.7 | −0.7 to +10.0 | 0.17 | 0.25 of R0's |
| the route, both prepared: T1 − R1 | +2.7 | +0.7 to +5.3 | 0.12 | 0.93 of R1's |

**What it says.** Most of the distance from 126 to 148 is the training material and the
preparation that used it: ten to twelve points on either route. The route is three to five
points, with an interval that reaches zero unprepared and a McNemar p of 0.12 prepared (four
questions against none): under the protocol's five. Where the route shows plainly is cost
before any preparation: the tables with nothing but their schema answer at a quarter of the
tokens of REST and Python (7.5k against 29.9k) and are not worse, which is the protocol's
second sense of significant value — with the limit below.

**And what "route" means once both are prepared.** Given the same material and five
iterations, the general route's tuner did not write better REST calls. It built the
relational tables, in Python, over the FHIR server. So T1 against R1 is one design in two
implementations: tables defined as ViewDefinitions and SQL files and kept by the toolkit,
against tables built per patient by a 28 KB library the agents import. They are level within
four questions and 0.8k tokens. The idea that carries both is the benchmark's own schema; the
toolkit's part is that its tables are definitions a person can read and check row for row
(asked the benchmark's own 409 test queries, they give its rows for every one), which this experiment does not
measure.

**The misses.** R1's six: two "hours since admission" questions and one average on a day
with no data, where the benchmark records nothing and the agent computed a number (the tuner
had taught "this visit" and not this wording; the tables arm's checks hold them); one name
matched too widely; and two of the eighteen questions the note to the benchmark's authors
sets aside, which both prepared arms miss alike. So in scope R1 is at 144 of 148 and T1 at
148 of 148. T0's seventeen are the benchmark's conventions, one after another:
a current stay when none is open, "last year" as the calendar year before, every row of a
tie, a name as stored — what the training split teaches and a schema does not.

**Limits.** One pass a cell, 150 questions: intervals, not confirmations. T1 has been run on
these questions before and had weeks of work; R1 had five iterations and never saw them. That
favours T1, and R1 still came within four. The questions were written as SQL over this
schema, which favours any route that ends in SQL — including R1's, once its tuner chose
tables. T0's tables were themselves built against the training queries; no cell is free of
the training split, only of its use at question time. The judge is a model.

Two things went wrong on the way and are in the protocol: an agent's program that printed
without end filled the disk during R1's first tuning start (the `python` tool now limits what
a program may write), and T0's first start was thrown away after its tool servers began
recomputing kept views that the toolkit's later changes had made stale.

## N. A new guide for a new use case (2026-11-30)

The owner, on S2: "US core profiles are one thing. Im thinking for the use case of developing
applications and data models with FHIR. Creating new IGs for use cases." N is that use case
(protocol entries "N" and "N: the material as made"; `new-guide/`). An agent that has not
seen the toolkit invented four use cases (a home dialysis programme's session records, a
school nurse's screening, a wound-care service's assessments, a travel clinic's consultations
and vaccines): for each, the requirements in words in three versions as they change over a
year, and 215 to 280 records a version with whether each meets them. A second agent decided
every record again (15 of 2,950 dropped); HL7's validator passes all but 3 against their bare
type, so every record kept turns on the guide. Sixteen lineages for each route write the
guide and then keep it up through the two changes (96 sessions, `sonnet`, none flagged):

- **L**: FHIR Shorthand with this toolkit: `raco fsh check`, and a `./try` that gives this
  toolkit's validator's verdict on the sample records;
- **G**: FHIR JSON written directly, and a `./try` that gives HL7's validator's verdict.

Every guide is then judged by HL7's validator on that version's held-out records (563 to 618
a lineage). `results/2026-11-30-new-guide/report.txt`:

| | L, FSH with the toolkit | G, JSON with HL7's validator |
|---|---|---|
| held-out records right | 86.9% | 99.1% |
| when built (v1) | 86.7% | 99.1% |
| after the first change (v2) | 86.8% | 99.3% |
| after the second (v3) | 87.2% | 99.1% |
| records that conform | 80.8% | 99.3% |
| records that do not | 96.0% | 99.0% |
| a use case's four lineages give the same verdict | 56% to 82% of records | 91% to 99% |
| guides right on every held-out record | 0 of 48 | 22 of 48 |
| guides whose own resources HL7's validator passes | 42 of 48 | 48 of 48 |
| a session | 321k input tokens, 122 s | 305k input tokens, 179 s |

L − G = **−12.2 points** (95% interval −18.8 to −6.4; permutation p < 0.0001), the same at
every stage. Input tokens are level (1.06 of G's, 0.89 to 1.26); L's sessions take two
thirds of the time. By the protocol's bar the general route is right more often. The
prediction (level when built, L cheaper) was wrong.

### Why: the route's own checker told its agents the wrong thing

`causes.txt`. Of L's 1,228 wrong verdicts, 1,061 are records that meet the brief and that
HL7's validator refuses under L's guide — and on every one of them this toolkit's validator
said valid. The agent ran `./try`, saw its sample pass, and stopped. On L's guides the two
validators gave the same verdict on 8,119 of 9,384 held-out records (86.5%); this toolkit's
said valid where HL7's does not on 1,244. On published guides (US Core's examples changed in
one way) the same two validators agree on 99.9%. A guide nobody has published is where they
part. Each cause was then read, with HL7's own FHIRPath engine asked the expression where
one was in doubt (`reference/FhirPathReference.java`); they are of two kinds.

**This toolkit's validator forgave, or never looked** (590 records, 5 lineages):

- *A slice whose value is given beside its discriminator* (246 records, 2 lineages):
  `component` sliced by `code`, the slice fixing `code.coding.code` — or, in another
  lineage, sliced by `code.coding.code` with the value on `code`. HL7's validator says the
  slicing cannot be evaluated and refuses every record. This toolkit's matched the entries by
  what the slice does fix, or decided nothing.
- *A constraint on an element of a slice* (288 records, 2 lineages:
  `component[length].valueQuantity.value obeys …`). This toolkit's validator did not evaluate
  constraints inside slices at all (nor hold anything below a slice's direct children). HL7's
  did, and they failed: one wrote `value > 0` where the focus is the number itself (HL7's
  engine reads a primitive's `value` as text and cannot compare it), one asked `matches()` of
  a date (HL7's answers nothing).
- *A constraint that gives no answer* (56 records, 1 lineage: `x.contains('compression')
  implies …` where x holds several codes). FHIRPath answers nothing, or an error; HL7's
  validator counts either as not met; this toolkit's counted only a plain false.

**HL7's validator departs from the specification, or cannot decide offline** (471 records,
5 lineages) — the guide is right as written, this toolkit's validator was right to pass the
record, and the judge still refuses it:

- *A negative number before `and`* (148 records: all four screening lineages wrote
  `value.value >= -0.3 and value.value <= 1.0`). HL7's engine answers false for −0.1, and
  raises for `-1 < 1 and true`; `(x >= -0.3) and y` is read rightly. One of G's four
  screening lineages wrote the same rule and lost the same 37 records; the other three had
  their checker refuse it and wrote brackets or `$this`.
- *`toDate()`* (81 records, 1 lineage): HL7's engine does not have the function.
- *A value set made by a filter, bound to a `code`* (242 records, 1 lineage): without a
  terminology server HL7's validator cannot say which system the bare code is of.

The other 167 are records that should be refused and are not (a requirement the guide does
not state: 152; G's guides have 38 of those) or a cardinality counted otherwise (15).

### What N says

For the use case the owner names, on this evidence, the toolkit's route is the worse one:
the same agent writes a better guide as plain JSON with the reference validator than as FSH
with this toolkit. Nothing in it is about FSH as a language (the compiled definitions are
what the agent meant them to be, and HL7's validator loads them). It is that a route is only
as good as its checker's agreement with the judge everyone else uses. Half of the gap is this
validator's policy — report only what is certainly wrong — which was chosen so that published
guides' examples are never refused wrongly, and which every gate of the toolkit measured.
The other half is the judge's own behaviour, which a checker for authors has to know too: a
guide that is right by the specification and refused by HL7's validator is, for whoever
publishes it, wrong.

What was changed in the toolkit for it, and what that changes, is reported apart below
("N, after the fact").

### N, after the fact: the toolkit changed, and the two validators on the same guides

(Protocol entry "N after its run". Everything under this heading was done with N's sixteen L
guides and their held-out records open. It shows what the changes do on that material; it
confirms nothing about a guide of another use case.)

What was changed (fhir 550d661, fhirpath eec72dc, fsh 286b1fd; each with a test, every gate
of the family where it was — the published guides' examples clean, the validator
differential, the R5 core's invariants, the 5,004 HL7 verdicts, the generated servers):

- *The validator.* A guide's own constraint is held as HL7's validator holds it: one that
  answers nothing is not met; one that fails while it is evaluated is not met; one that
  cannot be evaluated at all is a warning that it was not checked; it is read leniently (a
  choice element by its JSON name). A constraint of the core specification is held as it
  was (tried for all: R4's own ref-1 then refuses 39 published examples). What a slice says
  is held at every depth, and a constraint on an element of a slice is evaluated on the
  slice's entries. A slice that gives its value beside its discriminator is an error of every
  record with an entry; a closed slicing holds no entry outside its slices.
- *The check an author runs.* `raco fsh check` warns of an Invariant that is no FHIRPath, of
  one that HL7's engine is measured to misread (`toDate()`, a negative number before
  `and`), and of a slice whose value is given beside its discriminator.

**The two validators on N's sixteen L guides** (9,384 held-out verdicts; HL7's as kept):

| | as N was run | after the changes |
|---|---|---|
| the same verdict | 8,119 (86.5%) | 8,878 (94.6%) |
| valid here, refused by HL7's | 1,244 | 447 |
| refused here, valid by HL7's | 21 | 59 |

Of the 447 still passed here and refused there, 438 are the three things HL7's validator
does that a guide's author cannot learn from the specification: the negative number before
`and` (four lineages), `toDate()` (one), the filter-made value set offline (one). The check
now WARNS of the first two when the guide is compiled; the record is still valid here,
because by the specification it is. Of the 59 refused here and passed there, 41 are one
lineage's `x.coding.code.contains('compression')` asked of several codes — an error by the
specification, nothing in HL7's engine, so that `nothing implies true` passes there — and 18
are a code of the wrong system under a required binding, which the brief says to refuse and
HL7's validator, offline, passes.

**The sixteen L lineages run again** (`results/2026-12-01-new-guide-rerun/`: the same use
cases, briefs, samples, held-out records, prompt and model; new sessions from an empty
guide; the toolkit as changed, and `./try` printing every warning of the validator; N's G
arm as kept, not run again):

| | L as N ran it | L run again | G |
|---|---|---|---|
| held-out records right | 86.9% | 98.0% | 99.1% |
| records that conform | 80.8% | 99.6% | 99.3% |
| records that do not | 96.0% | 95.7% | 99.0% |
| conforming records refused under the guide | 1,061 | 20 | 42 |
| guides right on every held-out record | 0 of 48 | 4 of 48 | 22 of 48 |
| the two validators give the same verdict | 86.5% | 99.2% | |
| a session | 321k tokens, 122 s | 315k tokens, 129 s | 305k tokens, 179 s |

L − G = **−1.1 points** (−1.9 to −0.2; permutation p = 0.026), within the three points
predicted, and still on G's side. The whole of N's cause is gone: a conforming record refused
under an L guide happens 20 times in 9,384 (19 of them one lineage that did not add a new
code to its code system after a change, which its checker told it). What is left is the
other direction, records that should be refused and are not: 163 for L, 38 for G. Of L's,
132 are one requirement — "the subject refers to a Patient", "partOf refers to a Procedure",
"the performer refers to a Practitioner" — written in FSH as `* subject only
Reference(Patient)`. That is the right way to say it, and HL7's validator given a record on
its own does not hold a reference to its target type (it does when it can follow the
reference, or is told to assume REST references are valid); neither does this toolkit's.
G's agents, writing JSON, constrained the reference's text with an invariant
(`reference.matches('^Patient/…')`) in all but one lineage; L's agents wrote the idiom and
it read as done. 18 more are a code of the wrong system under a required binding, which
HL7's validator offline passes (G has 12 of those).

So, on the same four use cases: with its checker brought to the judge's reading, the
toolkit's route went from one record in eight wrong to one in fifty, level with the general
route on records that conform and three points behind on records that do not, at the same
tokens and seven tenths of the time. It is not ahead on anything measured here but time.

What this does not show: that the toolkit's validator now predicts HL7's on a guide of
another use case. The changes were read from these guides. That needs use cases nobody has
seen, both arms run (N2). Named when this was written: this toolkit's validator did not
evaluate the constraints of an extension's own definition (23 records it passes and HL7's
refuses), does not report a code its code system lacks when the element's binding names a
value set nothing defines (19), and does not hold a literal reference to its element's
target types. Since, and before N2: the first is done (an extension of a url the guide
defines is held to that definition's constraints); the third was written and taken out
again, because HL7's own validator test suite holds a record valid whose reference names
another type than its element takes (`fhirpath-good.json`: `Practitioner/2` where an
Organization is required), and this validator refuses nothing the reference accepts; the
second is as it was.

Limits: four use cases by one author and one model; the brief fixes which element holds each
item, so the modelling itself is not measured; no third arm (SUSHI with HL7's validator)
tells the language from the toolkit, though the causes above do: none is the language's.

## N2. The same, on use cases nobody has seen (2026-12-01)

N's rerun was measured on the use cases the toolkit's changes were read from. N2 is the
confirmation it lacked (protocol entries "N2" and "N2: the material as made", both committed
before any implementer ran): four new use cases by the same author prompt — a physiotherapy
clinic's sessions and exercise prescriptions, a blood donation service's screening and
donations, a community pharmacy's medication reviews, a dental practice's examinations and
treatment plans — and both arms run, with the toolkit fixed at fhir 804ee14, fhirpath eec72dc
and fsh 286b1fd before the author started. The second agent decided all 2,777 records as the
author had. HL7's validator against the bare type refuses 182 dental records, each for a fee
whose currency it cannot look up offline; they are left out for both arms. 2,072 held-out
records a lineage, 8,288 an arm; 96 sessions, `sonnet`, none flagged.
`results/2026-12-01-new-guide-n2/report.txt`:

| | L, FSH with the toolkit | G, JSON with HL7's validator |
|---|---|---|
| held-out records right | 97.2% (8,059) | 99.6% (8,252) |
| when built (v1) | 97.1% | 99.6% |
| after the first change (v2) | 97.3% | 99.6% |
| after the second (v3) | 97.3% | 99.6% |
| records that conform | 98.5% | 99.9% |
| records that do not | 95.3% | 99.1% |
| physio, donation, pharmacy, dental | 98.9%, 97.6%, 94.8%, 98.3% | 100%, 100%, 99.8%, 98.1% |
| a use case's four lineages give the same verdict | 82% to 99% of records | 98% to 100% |
| guides right on every held-out record | 8 of 48 | 35 of 48 |
| guides whose own resources HL7's validator passes | 36 of 48 | 47 of 48 |
| a session | 306k input tokens, 108 s | 266k input tokens, 104 s |

L − G = **−2.3 points** (95% interval −4.8 to −0.6; permutation p = 0.0005), the same at every
stage; −1.4 (−4.5 to +0.4) on records that conform and −3.8 (−6.0 to −1.8) on records that do
not; −0.3 (−4.2 to +3.4) on the records a change decides. Input tokens 1.15 of G's (0.94 to
1.4), seconds 1.03. By the protocol's bar the general route is right more often, by less than
five points.

Against the prediction, stated before the run: L within three points of G and not ahead —
yes at the point estimate, and the interval reaches −4.8; L behind on records that should be
refused for where a reference points — yes, it is the largest cause; the two validators the
same on 97% or more of L's records — 98.7% (8,179 of 8,288; N as first run: 86.5%); tokens
level — yes, within the interval; L in less time — no, the same time.

### The causes (`causes.txt`)

L's 229 wrong verdicts:

- **101, a reference to the wrong kind of resource** passed (`Group/…` where the brief wants a
  Patient). The FSH lineages wrote `only Reference(Patient)`, which HL7's validator given a
  record alone does not hold and this toolkit's does not either, by decision (HL7's own test
  suite holds such a record valid). Some L lineages added an invariant on the reference's
  text, as G's all did; the toolkit's guide does not tell an author to.
- **75, in one pharmacy lineage: every record with a severity refused.** Its value set lists
  three codes of `http://hl7.org/fhir/DetectedIssue-severity`, a code system url nothing
  defines, and is bound to an element of type `code`. HL7's validator cannot work out the
  system of a bare code from a code system it does not have, and refuses each. This toolkit's
  validator passes them and its check said nothing: the one cause in N2 of N's kind — the
  route's checker telling its author a guide is fine that the judge will not accept.
- **21, a code of the wrong code system under a required binding** passed (dental). HL7's
  validator offline passes these (G has 25 of them); this toolkit's validator refuses them,
  so here L's agents were told and the judge disagreed.
- **14, a record with no patient** passed: seven of eight physio and dental lineages wrote
  `* subject only Reference(Patient)` on a profile of Observation and no `1..1`. `subject` is
  required in Procedure and ServiceRequest and optional in Observation; FSH states what
  changes, so its author has to know the base. No G lineage missed it: writing an element in
  JSON means writing its `min`.
- **13, one pharmacy lineage's ranges**: `* component[missedDoses].valueInteger 0..28`, a
  cardinality where a range was meant. HL7's validator faults the guide ("derived max (28)
  cannot be greater than the base max (1)"); `raco fsh check` compiled it without a word.
- 5 others (a unit, an extension on the wrong element).

G's 36: 25 wrong-system codes passed, 4 a missing element in one lineage, 7 conforming records
refused by one lineage's invariant.

On L's guides the two validators differ on 109 records. 75 are the value set above and 21
the wrong-system codes. The other 13 are records this toolkit's validator passes and HL7's
rightly refuses, for two things it does not check at all: an element's `minValue[x]` and
`maxValue[x]` (9: `* value[x] ^maxValueInteger = 24`), and where an extension may be used,
its `context` (4). Neither cost L a record here — the judge is HL7's — and both are defects.
And of the twelve L stages whose own resources HL7's validator faults, `raco fsh check`
passed every one: the cardinality above, an Invariant given the id of one of FHIR's own
constraints (`ref-1`, `obs-3`, `dis-1`: "the constraint key already exists … with a
different expression"), the value set's undefined system, and a type slice's children inside
a slice that the validator cannot match in its snapshot.

### What N2 says

The changes made after N carry to use cases they were not read from: the FSH route went from
one record in eight wrong (N) to one in thirty-six, and its checker now predicts the judge on
98.7% of records. That is the claim N's rerun could not make.

It is still not level. For writing a new guide the general route is right more often by 2.3
points, at the same cost, and twice in N2 the cause was again this toolkit's check passing
what HL7's validator does not (the value set; the cardinality), with two more gaps found in
its validator. Two of L's causes are not the checker's: the reference idiom, and FSH's
saying only what changes. Nothing measured here is an advantage of the language route.

What follows for the toolkit, each to be done and gated after this write-up, as after the
fact: `minValue[x]`/`maxValue[x]` and an extension's `context` in the validator; in `raco fsh
check`, a value set bound to a `code` that takes codes from a system nothing defines, an
Invariant named like one of FHIR's own, a cardinality above the base's inside a slice; in
the FSH guide, that `only Reference(X)` is not held by the judge and what is.

Limits, as N: four use cases by one author and one model; the brief fixes which element holds
each item; dental's later versions lost 182 records to a currency the judge cannot look up;
no SUSHI arm.

### N2, after the fact: the toolkit changed again, and the same use cases run again

What N2 found was acted on (protocol entry "N2 after its run"): the validator reads
`minValue[x]`/`maxValue[x]`, a choice's slice by type in its ordinary walk, and an
extension's `context`; the FSH compiler writes what SUSHI writes for a rule below a typed
choice; `raco fsh check` warns of a maximum above the base's and of a `code` bound to a value
set over a code system nothing defines; the FSH guide says those, and that `only
Reference(X)` is not held against a record, and that a required element needs its
cardinality. Three measurements on N2's own material, so none of them a confirmation:

**(a) The two validators on the same compiled guides.** The same verdict on 8,192 of 8,288
records of L's forty-eight stages (N2: 8,179). The 13 records this validator wrongly passed
are refused; nothing new is refused. What is left is 75 (the value set over an undefined
code system, which this validator rightly passes and HL7's cannot decide) and 21 (codes of
the wrong system, which HL7's validator offline passes).

**(b) The same FSH, compiled again.** Judged again by HL7's validator, N2's L guides are
right on 8,062 records where they were on 8,059, and the validator faults the guide's own
resources in 9 stages where it was 12: the typed choice's children are now placed. Scoring
this found that `raco fsh <dir>` wrote no file at all for a guide with only warnings, which
is fixed.

**(c) The sixteen L lineages run again** (48 sessions, none flagged; `results/2026-12-01-new-guide-n2-rerun/`),
beside N2's G arm as it was run:

| | L as run in N2 | L run again | G |
|---|---|---|---|
| held-out records right | 97.2% | 95.2% | 99.6% |
| records that conform | 98.5% | 92.7% | 99.9% |
| records that do not | 95.3% | 99.2% | 99.1% |
| physio, donation, pharmacy, dental | 98.9%, 97.6%, 94.8%, 98.3% | 100%, 100%, 84.9%, 98.3% | 100%, 100%, 99.8%, 98.1% |
| guides right on every held-out record | 8 of 48 | 33 of 48 | 35 of 48 |
| guides whose own resources HL7's validator passes | 36 of 48 | 45 of 48 | 47 of 48 |
| a session | 306k input tokens, 108 s | 299k, 107 s | 266k, 104 s |

L − G = −4.3 points (95% interval −13.2 to +0.3; permutation p = 0.84): no difference shown,
and a worse point estimate than N2's. Both are one lineage. Fifteen of the sixteen L lineages
are right on every record their use case can decide (physio and donation in all four,
pharmacy in three) or miss only the 7 wrong-system codes a dental lineage's guide cannot
make HL7's validator refuse offline — 28 records in all, each of which this toolkit's
validator refuses. The sixteenth, a pharmacy lineage, lost 366 of its 605 records: it wrote
a time's form as `matches('…(\.[0-9]+)?…')`. By the FHIRPath specification a backslash that
begins no escape is dropped, and so it is here; HL7's engine refuses the expression
("Unknown FHIRPath character escape \."), and its validator then fails that constraint for
every record. This toolkit said nothing — the cause N named, once more, in a place nobody
had looked. It is now a note at the rule (fhirpath 12b10c1, fsh 4687a3e), made after this
run and not in it.

Every cause of N2 is gone from the rerun: no reference to the wrong kind of resource passed
(every L lineage wrote the invariant the guide now gives), no missing patient, no range
written as a cardinality, no value set over an undefined code system. On records that should
be refused L is level with G (99.2% and 99.1%).

What this says, and does not. On this material the toolkit's route can now be as right as
the general one — in fifteen lineages of sixteen it is — and one unsaid departure of the
reference still costs a whole guide. That is three runs (N, N2, this) in which the damage
was the checker's silence about HL7's validator, each time somewhere new; the list of such
places is longer after each run, and nothing here shows it is complete. Measured on the
material the changes were read from: a claim about the toolkit as it now is needs use cases
nobody has seen, again.

## N-small. The guides written by a smaller model (2026-12-01)

The protocol's entry of that name, stated before the run: N2's four use cases, both arms, the
prompts to the byte, four lineages an arm, `haiku`. A pilot on material the toolkit had been
fitted to. `results/2026-12-01-new-guide-small/` (`report.txt`, `causes.txt`, `run.json`).

| | L: FSH with this toolkit | G: FHIR JSON with HL7's validator |
|---|---|---|
| held-out records right (8,288 an arm) | 99.8% | 100.0% |
| L − G | −0.2 points (−0.5 to −0.0; permutation p 0.056) | |
| guides right on every record | 38 of 48 | 47 of 48 |
| a session | 1,549k input tokens, 38 turns, 341 s | 1,430k, 42 turns, 304 s |
| input tokens, L's of G's | 1.08 (0.93 to 1.25) | |

**The prediction was wrong, both halves.** I wrote that the smaller model would be right on 85 to
96% of records when it writes StructureDefinitions as JSON by hand and that Shorthand would be
ahead by two to six points. It is right on 8,287 of 8,288 as JSON. It gets there by trying: a
`haiku` session makes about forty calls of the model and re-reads 1.4 to 1.5 million tokens,
where a `sonnet` session of N2 made thirteen and read a quarter of a million. With a checker in
the loop that gives a verdict on every record, the smaller model pays in calls, not in
errors, and it pays the same on either route.

**The toolkit route's nineteen wrong verdicts are one thing**, the same as in N2's rerun: codes
of the wrong code system in dental's guides, which HL7's validator run offline passes
(`causes.txt`: this toolkit's validator refuses seventeen of the nineteen). All nineteen are
records that should be refused; no conforming record is refused under either route.

**What it says.** There is nothing here to confirm: for writing a guide that a validator will
judge, with that validator (or one that agrees with it) at hand, neither the route nor the
model separates the arms on being right, and the cost is level within each model. That makes
five comparisons of the route as a way to WRITE a guide or data (M, D, B and C, N2, this) and
no win. The programme's wins are elsewhere: the executable specification against prose (S,
S2). The next experiment asks a different question — not how a guide is written but what it
is for (the protocol's entry I: an application developed from its guide).

**Found beside it**, reading N2's kept guides with both validators (exploratory; the fix and
its test are in the fhir repository): a JSON lineage's profile named a choice element by its
type (`Observation.component.valueCodeableConcept`, with `.coding` and `.coding.system` below
it). HL7's validator reads that as a type slice under a closed slicing; this toolkit's
snapshot generation read it as a new element holding only the children named, and its
validator then refused conforming records for a `display` in that coding. Fixed
(`fhir/sd/snapshot.rkt` `typed-choices`); under the fix that lineage's three stages are judged
as the brief says by this validator.

## I. An application developed from its guide: the pilot (2026-12-01)

The protocol's entry I, stated before its author started. A small FHIR R4 service for a use
case, built and then kept up through two changes of its requirements, with the toolkit at hand
(L: an implementation guide in FSH served by `raco fhir-server serve-ig`, and code in front
of it where a guide cannot state a rule) or without it (G: Python's standard library by hand).
Judged by scenarios of HTTP requests the developers did not see, sent to a newly started
service (`ig-driven/ig-driven.rkt score`). The pilot: two use cases (`waitlist`, `homebp`),
three lineages an arm, 36 sessions, `sonnet`. `results/2026-12-01-ig-driven-pilot/`.

The material: 18 to 24 scenarios a version, 920 held-out steps a lineage over its three
stages; an author that had not seen the toolkit, and a second agent that decided all 1,832
steps the same way from the requirements alone. A FHIR server with no rule of the use case
answers 55 to 64% of the held-out steps rightly; the rest turn on the service's own rules.

| | L: with the toolkit | G: Python by hand |
|---|---|---|
| held-out steps right | 99.3% | 100.0% |
| L − G | −0.7 points (−2.1 to +0.0) | |
| services right on every step | 16 of 18 | 18 of 18 |
| steps the service's rules decide | 98.3% | 100.0% |
| the build, a session | 638k input tokens, 21 turns, 126 s, $0.44 | 155k, 7.5 turns, 77 s, $0.27 |
| a change, a session | 318k, 15 turns, 57 s, $0.18 | 155k, 8.4 turns, 17 s, $0.11 |
| input tokens, L's of G's | 2.74 (2.31 to 3.25); dollars 1.63, seconds 2.15 | |
| what a stage holds | 5.8k characters of guide and 7.0k of code | 14.2k of code |

(One L session's record, homebp-L-3-v3, holds a single turn's 37k tokens for 15 commands:
its cost is understated, which favours L.)

**The prediction was wrong.** I wrote that a hand-built service would be right on 85 to 95% of
held-out steps and that the toolkit's sessions would cost under two thirds of its tokens. The
hand-built services are right on every one of 5,520 held-out answers, and cost a third of the
toolkit's. A developer of this model writes the whole service — store, the searches the
requirements name with their prefixes, sorting, paging and `_include`, every rule, history —
as one Python file of 14k characters in a single write, tries it once and stops, in 77 seconds.
A change is a 17-second edit.

**What the toolkit's developers built.** All six wrote a guide AND a program in front of the
generated server (4k to 13k characters of Python beside 1.5k to 8k of FSH): the requirements
hold rules a guide cannot state (one open offer per referral, a closed referral is not
changed, an appointment for a referral of the same patient), and two of the six put most of
the single-record rules in the program as well. So the toolkit's route was the hand-built
route's work plus a guide, plus reading two guides to the language at every call. Its one
miss is that split: a lineage whose developer, at the change that made a referral number
required, allowed the element in its program and never stated the rule in its guide (10 steps
in each of two stages). Nothing the toolkit did wrongly was found: no L miss is the generated
server's.

**What it says.** For a single small service whose requirements are written out completely in
prose, by a developer of this model, the guide is not the cheaper program and not the more
correct one. This is the sixth comparison of the route with no win (M, D, B and C, N2,
N-small, I's pilot), and the clearest, because here the other route was the cheaper by a
factor of 2.7.

Why, as far as the pilot shows:
- The requirements were themselves the specification. The author was asked to state them
  "completely enough that two developers working apart build services that answer every
  request alike", and did (15k characters, numbered rules, tables): two agents decided 1,832
  answers from them without one difference. Where the programme HAS found value (S, S2) the
  starting point was a narrative that did not decide every case, and the executable
  specification did. Here nothing was left for a specification to decide.
- The service is small and the contract closed: a request the requirements do not name is not
  sent. What a generated FHIR server gives beyond a hand-built one — every other standard
  search, paging links, versions, conditional requests, transactions — was never asked for,
  so it counted for nothing.
- One component. Nobody else had to consume the guide: no client built apart, no second
  system, no validator of another party.

**What I am not running, and why.** The entry kept four use cases for a measurement after the
pilot. The pilot found nothing to fix in the harness or the toolkit that would move either
arm, both arms are at the ceiling, and the cost ratio's interval is far from one: sixteen
more lineages an arm would say the same thing more narrowly. The four use cases stay unseen.

**What the measurement is for now.** The harness measures what was asked for: an application
built two ways, judged on behaviour by hidden requests, through change, at a known cost. It
can carry the comparisons this pilot points to, each to be stated before it is run:
1. *The guide exists already.* A developer is handed a published guide (profiles, search
   parameters, a CapabilityStatement) and must deliver the service: with the toolkit that is
   one command and no session; by hand it is the guide read as JSON and built. Truth can be a
   third party's (HL7's validator's verdicts on changed examples, as V-profile holds them).
   This is the case IG-driven development is argued for, and V-profile's by-product already
   bears on it (a validator an agent wrote from the published definitions: 96.3%; this
   toolkit's: 99.1%).
2. *What was not asked.* The same services, sent standard FHIR requests their requirements
   never named, written by an agent that has seen neither: how much of FHIR each answers.
3. *Two parties.* A server and a client built apart from a brief that is NOT complete, the
   contract between them a guide or a document one party writes: do they interoperate.

## J. The guide exists already (2026-12-02)

I's pilot started from requirements in prose. This starts where implementation guides are
used: a published guide, and a service that must enforce it. The owner, on I: "Even if writing
python from a spec works without any way to validate or verify I'm thinking this could be
problematic", and asked what else in Python is worth using. Protocol: "J: the guide exists
already" and the three entries after it. Code: `ig-driven/given.rkt`; the kept run, report,
misses and HL7's reasons: `results/2026-12-02-given-guide/`.

**The task.** AU Core 2.0.0, a guide this toolkit's validator had never been set beside
HL7's on. Six profiles (Patient, pathology result, Condition, MedicationStatement,
PractitionerRole, Practitioner), their 26 published examples and 602 copies with one change:
628 records, each judged by HL7's validator (offline), 493 of them held out. A service takes
`PUT /Type/id` and must accept exactly the records HL7's validator finds valid.

**The arms**, `sonnet`, five sessions for each hand-built arm:

| arm | what it is | right | valid refused | invalid accepted | input tokens | time | code |
|---|---|---|---|---|---|---|---|
| L | this toolkit's server over the package as published | 49.1% | 251 | 0 | none | none | one command |
| **L2** | this toolkit's server over a 25-line guide that depends on the package | **96.1%** | **0** | 19 | none | none | 25 lines of FSH |
| P | `pyfhircheck` 0.2.0 from PyPI, thirty lines around it | 65.9% | 80 | 88 | none | none | 30 lines |
| G0 | Python by hand from the definitions, nothing to check against | 94.7% | 4.8 | 21.4 | 1.74M | 507 s | 51k characters |
| G1 | the same, with HL7's validator's verdicts on the sample records | 96.8% | 5.0 | 11.0 | 2.63M | 530 s | 49k characters |
| G2 | the same as G0, with `fhir.resources` and `fhirpathpy` | 94.1% | 7.6 | 21.4 | 2.28M | 327 s | 32k characters |

L2 − G0 = +1.5 points (+0.4 to +2.7); L2 − G1 = −0.6 (−2.5 to +1.3); L2 − G2 = +2.0 (+0.2 to
+4.2); L2 − P = +30.2 (+26.0 to +34.7); G1 − G0 = +2.1 (+0.1 to +4.1); G2 − G0 = −0.6 (−2.8
to +1.3).

### What happened to each

**L, as I stated it, could not do the task.** AU Core's own server CapabilityStatement asks
for read and search and no write, and a server generated from a guide does what its statement
says: every PUT was a 405. That is the arm's result. It is also the point of the method: the
guide is the program, so a service that takes writes is a guide that says so. L2 is that
guide — a sushi-config.yaml naming AU Core as a dependency and one CapabilityStatement in FSH
(`ig-driven/given-service/`) — stated in the protocol and committed before it was scored, and
not adjusted afterwards.

**L2 refused no valid record and accepted 19 invalid ones.** 17 are one cause, and it is this
toolkit's validator: AU Core types the entries of `identifier` with AU Base's Identifier
profiles (the HPI-I, Medicare provider number, DVA number and IHI), and this validator does
not hold a value to the profile its element's type names — so a provider number with no
value, or of another system, or given twice, went through. One more is a code its code
system lacks, one an extension given twice inside a coding. This is the fourth experiment in
a row in which a fresh guide showed the validator silent somewhere new (N, N2, N2's rerun, J).

**The hand-built services** were each about a thousand lines of Python that took four to
seventeen minutes and one to five million tokens to write. Ten of the fifteen refused valid
records (4 to 15 of the 251; five refused none) — for example a made-up unit code, which
HL7's validator offline passes and a careful program refuses: the service is stricter than
the judge, and a client sending what HL7 calls valid is turned away. Each accepted 5 to 29
invalid ones. The spread between services of one arm is wide: G1's five are at 94.3 to
99.0%, and two of them are above L2. The same 17
identifier cases are in every arm's list, for a different reason: the definitions the
sessions were given (a profile, its types, extensions and terminology, by V-profile's rule)
do not hold a dependency's datatype profiles. They could not have known; on those cases the
experiment compares nothing.

**Verification is worth two points** (G1 − G0 = +2.1, interval just above zero), and it
halves the invalid records let through (11.0 against 21.4), at one and a half times the
tokens. That is the owner's worry, measured: Python from a specification with nothing to
check against works to about 95%, does not know which 5% it has wrong, and what it has wrong
is silent — a record stored that should not have been. Checking against HL7's validator on
the 135 sample records is what moved it. The Python libraries did not (G2 − G0 = −0.6): 
`fhir.resources` checks FHIR's own shape, which the hand-written validators already did, and
knows nothing of a guide.

**The Python validator off the shelf is not there yet.** `pyfhircheck` refused 80 of 251
valid records (53 because it could not evaluate one of the guide's FHIRPath invariants, and
says so as an error; 13 for an extension's context; 12 for a required birth date given as a
data-absent-reason extension, which FHIR counts as present) and accepted 88 of 242 invalid ones, 74 of them an element the
type does not have. It is a beta, and its own account is of HL7's test cases, not of a
national guide.

### What J says

- For a guide that already exists, **the toolkit's route is level with the best hand-built
  route and costs nothing to build**: 25 lines of FSH and one command against a thousand
  lines of Python, two and a half million tokens, nine minutes and a Java validator to check
  against. By the protocol's second definition of significant value (not worse by three
  points at two thirds of the cost) this is the first comparison of the ROUTE that meets it:
  the interval's lower end against G1 is −2.5, against G0 and G2 it is above zero. It is not
  the first definition (five points): the toolkit is not more often right than a hand-built
  service that was checked against HL7's validator.
- **It refused no valid record.** Ten of the fifteen hand-built services, and the Python
  validator, turned away records the reference accepts; which five would not could not be
  told from the inside.
- **What it is not.** L as I first stated it scored 49%; the 25 lines were written after I
  saw why, by me, with the published statement open. One guide, six profiles, single changes,
  writes only, one model. The judge is HL7's validator without a terminology server, which
  passes things a careful reader refuses. No HAPI server is in the comparison, and that —
  not Python by hand — is what most teams would set beside this.
- **What it found in the toolkit**: a datatype profile named by an element's type is not
  enforced. Until it is, a guide that profiles its identifiers (AU Base, and others built
  that way) is enforced by this toolkit to about 96%, by HL7's validator fully.

### J, after the fact: the validator changed, and the same records again

Stated in the protocol before the change ("J after the fact"). fhir-validation now holds a
value to the datatype profile its element's type names, and tells a slice by what that profile
pins (the fhir repository's CLAUDE.md, "A datatype profile named by a type"; every gate of the
validator, the servers, the FSH corpora and this repository's suite where it was). On AU
Core's 628 cases this toolkit's validator and HL7's gave the same verdict on 605 before the
change and give it on **623** now; neither refuses a record HL7's passes (`ig-driven/given.rkt`'s
test holds 623 as a floor where the guide has been fetched).

The service guide, scored again on the same 493 held-out records
(`results/2026-12-02-given-guide-rerun/`): **491 right (99.6%)**, no valid record refused, two
invalid ones accepted — as the entry expected. The two: a code its terminology.hl7.org code
system lacks, under a binding left undecided; an extension given twice inside a typed choice's
coding. Three more of the five cases still differing are sample cases, and are the context's:
a nested extension given twice, whose definition is in the extensions package, which was not
among the packages fetched.

This is measured on the records the change was read from. It shows the cause was the one
named, and that 25 lines of FSH now enforce this guide as HL7's validator does on 491 of 493
records. It is not a result of the experiment: the comparison with the hand-built arms is the
one above (96.1%), and the next guide may show the validator silent somewhere else, as each
of the last four did.

## The gaps J left, and two guides the validator had not been set beside HL7's on (2026-12-02)

The owner, on J: "Deal with the gaps in my toolkit." No agents and no bar, as in H: this
toolkit's validator beside HL7's (7.0.6, offline), by cause. Stated first in the protocol ("the
gaps J left, and the next unread sets", then "the unread sets as first measured, and their second
pass"); HL7's verdicts on the new sets were committed before this validator was run on them.

| set | cases | same verdict, as first measured | after | refused here, passed by HL7's |
|---|---|---|---|---|
| AU Core 2.0.0, J's six profiles | 628 | 623 | **628** | 0 |
| US Core 9.0.0, third set (20 profiles) | 1,118 | 1,100 | **1,112** | 1, by decision (as before) |
| AU Core 2.0.0, third set (13 profiles), unread | 740 | 721 (97.4%) | **738** | 2, by decision |
| SDC 4.0.0, first set (4 profiles), unread | 736 | 697 (94.7%); 588 of the 622 held out | **717**; the sample 114 of 114 | 2, by decision |
| IPA 1.1.0 | — | no profile with four published examples: skipped | | |

US Core's first and fresh sets are where they were (740 of 741; 3,145 of 3,145). The numbers
"after" for the two new sets are of sets whose every disagreement has been read: they describe
those sets. The numbers "as first measured" are what the validator did on material nobody had
looked at.

### What J's five cases were

Two were the walk. Three were not the validator at all: AU Core declares the extensions and the
terminology packages as dependencies, and this toolkit left both out of every validation context
by rule, and dropped a dependency that is not installed without a word.
- **A guide's dependencies are what it declares** (fhir `package-set`): the terminology and
  extensions packages a guide names are in its context like any other package; one that is not
  installed is said (`raco fhir-validate --package`, `raco fhir-server serve-ig`), with the
  command that gets it — `raco fhir fetch <package> [version]`, which downloads a published
  package and everything it depends on from packages.fhir.org and checks each against the
  registry's checksum.
- **A slice inside a slice** holds its maximum (an extension given twice inside a typed
  choice's coding).
- **A code its code system lacks is refused under a binding that decides nothing**, where the
  packages hold that system whole — except a terminology.hl7.org system read from a core
  package's own old copy with no terminology package in context.

The third is not what the protocol stated ("a value set nothing defines still decides
nothing"). Measuring it on US Core's third set showed why the stated rule could not stand as
written, and where HL7's validator is silent: of an unknown code beside a SIBLING coding in a
system it cannot check offline (SNOMED CT). This validator refuses such a code when its system
is FHIR's own, a guide's own, or read from the terminology package the guide declares — a
decided departure, and the "2, by decision" of the two AU Core rows and of SDC's are not the
same thing: AU Core's two are exactly this (`not-a-code` in `v3-RoleCode` beside a SNOMED
coding); with the terminology package in context US Core's third set has five more of them
(1,107 of 1,118: `verify/profile-cases.rkt`'s test states which context it ran in).

### What the unread sets showed

**AU Core's third set**, 19 disagreements, three causes, all this validator's but the two above:
- 14, one profile: FHIR's blood pressure profile tells `component` by `code.coding.code` and
  fixes the code inside a slice OF that path (`component:SystolicBP.code.coding:SBPCode.code`;
  AU Core adds a SNOMED slice beside it). Nothing was read at the discriminator's own path, so
  the slice was undecided and held nothing. Read as HL7's validator reads it — an entry is the
  slice's when it holds every value pinned in a required slice of the path — all 14 agree.
- 3: a Quantity's `system` and `code` were not held to the code system (a dose in
  `v3-orderableDrugForm`).

**SDC's first set**, 39 disagreements:
- the sample's five (read under the first entry): SDC's dependencies were not installed (the
  `version-algorithm` code system), and a profile's snapshot writes a nested item as a
  `contentReference` to the BASE type's `item`, which this validator followed into the
  profile's own. 18 cases with the three small dependencies fetched and the reference followed
  where its url points.
- 1: a constraint of an element was evaluated on the outermost occurrences only (que-1 on an
  item inside an item): what an element says is now said of every element defined as it, at
  every depth.
- 1: a canonical written `#id` with no contained resource of that id.
- 13, **HL7's**: one published example (`framingham-hchd-lhc`) and its changes. HL7's validator
  loads the newest extensions package it has (5.4.1), not the one the guide declares
  (5.3.0-ballot-tc1), and the `questionnaire-minOccurs` extension's context invariant changed
  between them: under the newer one the guide's own example is refused. Named, not followed.
  (This validator does not evaluate an extension's `contextInvariant` at all: named below.)
- 2, **HL7's**: R4 publishes que-12 as `enableWhen.count() > 2 implies …` under the words "more
  than one"; HL7's validator applies the corrected rule (R5's `> 1`). This validator evaluates
  what the definition publishes. Named.
- 2, **HL7's**: an extension slice's maximum on an item three deep. Asked of HL7's validator
  directly with one record moved between depths: the same doubled extension is refused at
  depth 1, passed at depth 2 and refused at depth 3 — it follows the reference to the base
  type's `item`, and from there back into the profile. This validator holds every nested item
  to the base type, as the snapshot says.
- 2, **by decision**: a date that is no date (`not-a-value`) in an item two deep, which HL7's
  validator passes for the same reason.

### What it says

Two more guides, and the same lesson as N, N2 and J: each guide showed the validator silent, or
wrong, somewhere the ones before had not — here nested slices on a discriminator's path, the
definition a `contentReference` names, constraints on nested elements, a Quantity's code, a
local canonical — and two things that were never the validator's: what a guide's context is
made of, and what HL7's validator itself does off the specification (a newer package than the
guide declares; a corrected erratum; an alternation by depth). As first measured on unread
material the agreement was 97.4% and 94.7%, with 9 of 1,476 cases refused that HL7's passes
(5 of them one cause, read in SDC's sample and fixed; the other 4 the two decisions above). That is the number to carry to the next guide, not
the 99.6% after.

Not done, named: an extension's `contextInvariant` is not evaluated; a guide's invariant that
calls `memberOf()` is a warning that it was not checked; SDC's two large dependencies
(`hl7.fhir.r4.examples`, `hl7.fhir.uv.xver-r5.r4`) were not fetched on this machine, so SDC was
measured without them; R4's que-12 is evaluated as published.

## G. The language derived from a guide (2026-12-07)

The owner: "the ability to develop an IG and derive the language for the IG should be an
entirely new capability", and "Derived lang should be a racket lang." What was built is in the
fhir repository (`fhir/ig`): `#lang fhir/ig <guide>` is Racket with the guide's words. Each
resource profile of the guide, by its id and by its name, is a form; inside a form the words
are the profile's elements and the names of its slices; what the guide fixes is not written.
A form whose values are all written is built and held to the profile by the validator when the
module is COMPILED, and the built module holds the resource as a literal; a form with computed
values (`,expression`) is built and validated when it runs.

```racket
#lang fhir/ig hl7.fhir.us.core
(us-core-blood-pressure
  (status final)
  (subject (reference "Patient/ann"))
  (effectiveDateTime "2026-01-05")
  (systolic (valueQuantity (value 120) (unit "mmHg")))
  (diastolic (valueQuantity (value 80) (unit "mmHg"))))
```

Nothing else derives a language from a guide, so there is no alternative to set it beside and
no bar. It is shown by laws it holds, each over published material (PROTOCOL.md, "G").

### 1. The language says what the guide's authors wrote

Every resource of a guide's package that claims one of the guide's profiles is written as a form
(`guide-form/how`), the form is printed as text, read and built again, and must be the resource
exactly. A resource counts as IN THE GUIDE'S WORDS when that holds with its slices by name and
what the profile settles left out.

| guide | resources claiming a profile | in the guide's words | compile with no error |
|---|---|---|---|
| US Core 9.0.0 | 216 | 216 | 216 |
| US Core 6.1.0 | 174 | 174 | 174 |
| IPS 2.0.1 | 44 | 44 | 44 |
| mCODE 4.0.0 | 121 | 121 | 121 |
| QI-Core 6.0.0 | 82 | 82 | 82 |
| CH Core 6.0.0 | 45 | 45 | 45 |
| CARIN Blue Button 2.2.0 | 42 | 42 | 42 |
| SDC 4.0.0 | 59 | 59 | 59 |
| PDex Plan-Net 1.2.0 | 49 | 49 | 49 |
| FR Core 2.2.0 | 30 | 30 | 30 |
| BE Core 2.2.0 | 9 | 9 | 9 |
| **eleven guides** | **871** | **871** | **871** |

As first run 869 compiled: FR Core's two Organization examples were refused ("the slicing of
`identifier` cannot be evaluated"), and HL7's validator had not been asked about them (its jar
was no longer on the machine). Asked since (validator_cli 7.0.9), it accepts both: the refusal
was this validator's false positive, fixed ("The four gaps", below). QI-Core's 82 were 80 as
first run: two published examples were refused by another defect of the validator, found here
and fixed (below).

What the words add to writing every value by its element is naming, not size: 353 of the 871
forms are written otherwise in the guide's words (a slice by its name, a settled value left
out), and the text is between 91% of the plain form's and a few characters more. The files that matter are the short
ones a person writes, not the published examples, which carry narratives and displays.

### 2. A program compiles when HL7's validator accepts the resource

Stated before it was run. On the case sets this repository holds HL7's verdicts for (a
published example, or one changed in one way; validator_cli's verdict committed earlier), each
case claimed as its profile, written as a form and held to the guide as a build holds it
(`guide-language/verdicts.rkt`; every case's verdicts under
`results/2026-12-07-guide-language/`):

| set | cases | the language's verdict is HL7's | compiles, HL7 refuses | does not compile, HL7 accepts | differs from this validator's own |
|---|---|---|---|---|---|
| US Core 9.0.0 (first set) | 741 | 740 | 1 | 0 | 0 |
| QI-Core 6.0.0 | 953 | 952 | 1 | 0 | 0 |
| CH Core 6.0.0 | 862 | 828 | 34 | 0 | 0 |
| **all** | **2,556** | **2,520 (98.6%)** | **36** | **0** | **0** |

As expected, it is the validator's own agreement: the language adds nothing wrong to it and
takes nothing away (0 differences in 2,556), and the 36 it passes are the validator's known
gaps (33 are a resource inside a Bundle not held to the profile the Bundle names: CH Core's
documents). No program is refused that HL7's validator accepts. Of the 1,290 cases that do not
compile, 763 cannot be WRITTEN: no form states them, because the words are the guide's elements
and an element the type lacks, a value of the wrong kind or a code outside a small required
set has no word. The other 527 are build errors. Every one of the 1,266 that compile is in the
guide's words.

### 3. A change to the guide breaks the programs it concerns, at their lines

`examples/guide-language/`: a guide written new in FSH (`guide/`: two profiles, an extension, a
value set — blood pressure measured at home) and a program in its language (`diary.rkt`,
`#lang fhir/ig guide`). The guide's files are what the module is built from, so the compilation
manager builds it again when they change. `guide-language-test.rkt` edits the guide three ways
and builds:

| change to the guide | the build's error |
|---|---|
| the slice `systolic` renamed | `diary.rkt:23:4: … HomeReading has no element or slice `systolic`` |
| `telecom 1..*` added to the patient profile | `diary.rkt:12:1: … Patient.telecom: minimum required = 1, but found 0` |
| the code `left` taken out of the value set | `diary.rkt:22:8: … `valueCode` is "left", which is not one of its codes: right` |

and with the guide as it was, the program builds again. The program's five resources (two
written, three made by a loop) hold the codes, units, category and status the guide fixes
without saying any of them, and each written back is in the guide's words.

### 4. The same guide, read: its CQL data model

The owner: "deriving the cql model could also be valuable." cql's `model/guide-package.rkt`
makes a CQL data model from a guide's package (a class for each profile; the extensions and
slices by their names; a mapping model over FHIR, as the reference translator's QI-Core and US
Core models are). The reference's own documents for those two guides are its oracle:

| guide | profile classes of the reference's ModelInfo | derived, under the same name | same elements in the same order | elements with the same type and mapping |
|---|---|---|---|---|
| US Core 6.1.0 | 49 | 49 | 48 | 1,045 of 1,071 (97.6%) |
| QI-Core 6.0.0 | 57 | 57 | 57 | 1,163 of 1,198 (97.1%) |

The rest is the reference's special cases and one departure on purpose: a named slice is read
here as the entries that hold what its slicing tells it by, where the reference reads most
slices as the whole element or as nothing. So in the new guide's words
(`examples/guide-language/Diary.cql`, over the resources `diary.rkt` made):

```
$ raco fsh guide --pack homebp.tgz
$ racket -l- cql/model/guide-package homebp.tgz HomeBP models/homebp-0.1.0.rktd
$ CQL_MODEL_PATH=models raco cql Diary.cql --data data
Clinic Number: C-1042
Readings: {@2026-01-05T07:30:00+01:00, @2026-01-05T19:00:00+01:00, @2026-01-06T19:00:00+01:00, @2026-01-07T19:00:00+01:00}
High Readings: {@2026-01-05T19:00:00+01:00}
Arms Used: {left}
```

`High Readings` is `[HomeReading] R where (R.systolic.value as Quantity) > 130 'mm[Hg]'`:
the profile, the slice and the unit are the guide's. One guide, written once, is then the
language its data is written in and the model its data is computed over.

### What it found on the way

- **The snapshot generator gave an element stated inside a datatype the wrong base** (fhir
  `sd/snapshot.rkt`): a profile's `* name.family 1..1`, with no snapshot of its own (every FSH
  guide before it is published), made `family` an element that repeats, so the structure reader
  wrote it as a list and the validator passed a list where one name belongs. Fixed; found
  because the new guide's patient printed `"family": ["Chalmers"]`.
- **A validator false positive on a published example** (fhir-validation): a choice of several
  types whose published snapshot lists under it only the children every type shares
  (`medication[x]` with a sliced extension) had those taken for all its elements, and QI-Core's
  own MedicationDispense examples were refused ("element 'text' is not defined"). The value's
  type now says which elements there are.
- **Named, not fixed**: a pattern on a whole element (`valueQuantity = 'mm[Hg]'`) gives the
  language nothing to fill once a form writes inside the element; fixed parts do — a guide
  written for its language fixes the parts.

### The four gaps, dealt with (the same day)

The first write-up named four things as not fixed. The owner: "These should be dealt with."
Each was read against a third party before anything was changed.

- **FR Core's two refusals, asked of HL7's validator.** It accepts both Organizations. FR Core
  slices `Organization.identifier` by two discriminators, `system` and `type`; its `finess`
  slice pins the system and gives a value below `type`. Five variants of that profile given to
  HL7's validator: with both discriminators it accepts (with or without a binding on `type`);
  with `type` alone it refuses every identifier ("Slicing cannot be evaluated"), whatever the
  binding's strength. So it refuses a slice that says nothing at ANY discriminator and tells
  the others by the discriminators they speak at; this validator wanted a value at every one.
  Fixed in fhir-validation; all 30 FR Core examples compile.
- **A list of one where one value belongs** is an error now, and so is one value where a list
  belongs (HL7's validator, asked: "must be a simple value, not an Array"; "must be a JSON
  Array, not an Object"). The check found two defects the day it was written: this toolkit's
  lenient reader raised on a list given for a date, and its FSH compiler wrote an element that
  may repeat, narrowed to `1..1` with an assigned value, as one object.
- **The FSH compiler fills what an instance writes into**: `* component[systolic]
  .valueQuantity.value = 128` has the unit, system and code the slice fixes; so has an optional
  element written into, each entry of a list, a required choice of one type. Held to SUSHI
  3.21.1's own output for the same texts (six instances, each the same resource).
  `examples/guide-language/fsh-examples/` writes the diary's entries that way, beside `diary.rkt`.
- **`Patient.race.text` in CQL** reads its value, under the model derived from the guide and
  under the shipped US Core model (where it had read nothing either). The cause was not the one
  written down ("a mapping under a mapped value"): the extension's class was taken for a FHIR
  class of its own name, so the mapping's condition compared a value that was not converted.

Measured again after these: the laws' numbers are what they were (871 of 871 stated and built
again to themselves, now 871 compiling; a program's verdict HL7's on 2,520 of 2,556, 0
differences from the validator's own, nothing HL7 accepts refused).

### What this is and is not

It is a capability, shown to be faithful (871 of 871), as strict as the validator behind it
(2,520 of 2,556 beside HL7's, nothing accepted by HL7 refused), and bound to its guide (a
change breaks at the line). It is NOT shown that anyone, person or agent, writes FHIR better
in it than in FSH or JSON: no experiment here asks that, and the experiments that compared
routes for agents (M, B, C, N) found the checked route level with the general one. Not built:
a derived language for the guide's extensions, value sets and operations on their own; forms
for datatype profiles; in the CQL model, the classes of the guides a guide depends on.

```sh
raco test ../fhir/fhir-validation/tests/ig-language-test.rkt     # law 1, the four vendored guides
raco test ig-servers/language-test.rkt                            # law 1, the fetched guides
racket value-experiment/guide-language/verdicts.rkt               # law 2, US Core (PROFILE_GUIDE / PROFILE_TRUTH / --all for the others)
raco test examples/guide-language/guide-language-test.rkt         # law 3
raco fhir language examples/guide-language/guide home-reading     # the language, said
raco test ../cql/tests/guide-model-test.rkt                       # the CQL model beside the reference's
```

## V-profile: a resource inside a resource (2026-12-07)

Protocol: "V-profile: a resource inside a resource, and a set nobody read" and "the IPS set as
first measured, and its second pass". No agents: the validator beside HL7's, by cause.

**Where it started.** `compare/python`'s second pass: 828 of CH Core 6.0.0's 862 cases, none
refused that HL7's validator passes. Each of the 34 was run through both validators again.
Five were the harness (a case's own `meta.profile` dropped; HL7's validator had it): 833. The
other 29 were the validator's — 20 a resource inside a Bundle or contained (the profiles it
claims; what a reference resolved inside the instance may point at; the entry slice told by
profile), 7 a datatype profile inside a slice or a typed choice and an extension slice typed
with a profile of another extension, 1 a `_prefix` entry holding nothing, 1 a RESTful fullUrl
on a resource with no id. With them: **862 of 862**, read.

**A set nobody read.** IPS 2.0.1, every profile two published examples claim: eight profiles,
599 cases, 155 of them its document Bundle's. HL7's validator 7.0.9 (no terminology server,
example urls allowed) judged them once; its verdicts were committed (7e9131e) before this
validator was asked.

| | cases (valid by HL7's) | as it was the day before | as first measured | after the second pass |
|---|---|---|---|---|
| Bundle-uv-ips | 155 (21) | 119 | 122 | 123 |
| the seven other profiles | 444 (217) | 432 | 432 | 442 |
| all | 599 (238) | 551 | **554 (92.5%)** | 565 (94.3%) |
| refused that HL7's passes | | 0 | **0** | 0 |

Against what was stated: no wrong refusal, as expected. The Bundle profile is not near the
others' level, and the rules read from CH Core moved three of its cases: the two guides'
documents fail in different places.

**The second pass** (all 45 read, with HL7's messages):
- **IPS tells its entries by two discriminators at one path, a `type` and a `profile`.** A
  `type` discriminator was not read at all, so the whole slicing was undecidable. Read for
  resources now: +1 (a Composition that no longer meets its profile: "a matching slice is
  required").
- **A choice element given only by its `_` sibling was never walked**
  (`_onsetDateTime`, `_performedDateTime` with a data-absent-reason): an element the type
  lacks, an extension without a value or a url, an empty object, all passed. +10.
- **32 are HL7's validator offline.** Its message: "Element matches more than one slice —
  observation-pregnancy-edd, observation-pregnancy-outcome", on a laboratory Observation. With
  no terminology server it cannot hold the Observation's LOINC code to the value set each of
  IPS's Observation profiles requires, so the Observation meets every one of them and the
  entry is refused as ambiguous. Three of IPS's own 26 published examples are refused this
  way, and every change made to those three inherits it. This validator decides the codes
  from the value sets the guide's package enumerates and finds each entry's one slice. Not
  followed; an error for "certainly of two slices" was written and taken out again, since on
  this material it fired nowhere here.
- **2 more, named**: a DICOM code HL7's validator knows from a package this context does not
  hold; a Range whose two quantities have different units, where FHIR's rng-2 answers nothing
  (held here for a constraint of FHIR itself, failed there).

`verify/ips-cases-test.rkt` and `compare/python/chcore-cases-test.rkt` hold both sets as
floors where the guides' dependencies are fetched. Every earlier floor is where it was (US Core
740/741, 3,145, 1,112; AU Core 628; SDC 717; QI-Core 952/953).

What this says: on documents — resources inside resources — the validator had been measured
on almost nothing (US Core's, AU Core's and QI-Core's sets hold few Bundles), and the first
guide whose examples are documents found twenty cases. The unread number for the new rules is
the IPS row's 554, not CH Core's 862. And a third party's verdict is worth what the third
party could check: 32 of 34 remaining disagreements are the reference deciding less than it
would with its terminology server.


## I again: the guide only (2026-12-14)

PROTOCOL.md, "I again, the guide only" and the three entries after it. The question: now that a
guide can state a rule enforced on writes (`targetConstraint`) and an operation answered by a
Library (`cqf-library`), what share of a small FHIR service is the guide ALONE — its generated
server, and nothing its developer writes beside it. Two use cases nobody had seen
(`immunisation`, `labresults`), three versions each, the requirements and held-out scenarios
written by `opus` and checked by `sonnet`; three lineages an arm, three sessions a lineage,
`sonnet`. Arm O: the guide only (the scorer serves the guide, whatever else is left in the
directory). Arm G: Python 3's standard library by hand. Kept as
`results/2026-12-14-guide-only/` (`racket ig-driven.rkt report results/2026-12-14-guide-only/stages.json`
prints the table below).

Found before the run and stated in the protocol: a guide alone cannot hold an ordinary client's
write to most rules across records. `targetConstraint` acts on a record that NAMES the
definition it follows, may stand on no profile, and sees the store after the write, not the
version before; the requirements' clients send plain records. Of the seven rules across records
of the two use cases, one each ("refers to a patient the service holds", `referencePolicy:
enforced`) is stateable; the others (a dose needs a matching active consent, no second dose of a
vaccine and number, a unique pupil number, an order of the same patient and test, a reported
result only corrected or cancelled, a closed order not changed) are not. The owner chose to run
as the toolkit stands.

A first run was discarded (`results/2026-12-14-guide-only-discarded/`): the harness gave the
sessions a list of command prefixes, Claude Code 2.1 refused every compound or heredoc command
outside it, and the guide-only developers — who edit FSH from the shell — lost 5.6 commands a
session (the Python developers 1.0), then reported the edits as made. Sessions now get every
command and the audit judges after; the rerun's sessions had no command refused and none was
flagged.

| held-out steps (6 lineages an arm, 831 a lineage) | O, guide only | G, by hand | O − G (95% interval) |
|---|---|---|---|
| every step | 85.1% | 96.6% | −11.5 (−14.9 to −8.1) |
| what a guide can state (all but the rules out of its reach) | 95.4% | 95.8% | −0.4 (−3.5 to +2.8) |
| a rule of one record | 100.0% | 98.8% | +1.2 (+0.0 to +3.2) |
| a query | 93.6% | 92.0% | +1.6 (−5.2 to +8.4) |
| the life of a record | 92.5% | 98.3% | −5.8 (−11.7 to −0.8) |
| a rule across records, stateable | 92.3% | 100.0% | −7.7 (−15.4 to +0.0) |
| a rule across records, not stateable | 41.5% | 100.0% | −58.5 (−66.0 to −50.9) |
| writes that must be refused | 65.5% | 100.0% | −34.5 (−41.1 to −28.4) |

Cost a session: O 454k input tokens, 13 turns, 79 s; G 105k, 5 turns, 24 s — O's input tokens
4.3 times G's (3.3 to 5.6). What a stage holds: O 8.6k characters of guide (160 of anything
else, never run); G 13.5k characters of Python. Services right on every held-out step: G 11 of
18, O none.

**Every miss read by cause.** O's 372 wrong steps are three things and nothing else: 279 a
write that a rule out of a guide's reach should have refused, 87 a later step of the same
scenario that shows that write's record (a search total, a history count, an ordered list), 6
a lifecycle rule that turns on the version before (a dose marked entered-in-error is not
changed again). Not one is the generated server answering a request wrongly, or a guide failing
at something it can state; the stateable column's −7.7 is one step (`labresults` s11.18,
tagged X1) whose wrong answer is the not-stateable X4's record in a search. G's misses are its
own code: two `labresults` lineages' sort and paging raise (`req() takes 2 positional
arguments`, a 500).

**What it says.** The prediction held: O 11.5 points behind overall (predicted 5 to 12), level
on what a guide can state (predicted within 3; it is −0.4, the interval −3.5 to +2.8), behind
by the rules out of its reach (predicted most of them lost; 58.5 points on those steps), and
dearer (predicted more input tokens; 4.3 times). On the steps a guide CAN state, a guide written
by a model in FSH and served by the generated server is as right as a hand-written Python
service, with no line of server code; it never answered a request wrongly. Its whole deficit is
one thing the standard does not give a guide: a rule across records enforced on a write that
does not name its definition, and a rule over the version before. That gap, not the route's
execution, is what stands between a guide and a service — and for these use cases it is a
third of the rules that decide anything.

**Limits.** Two use cases, one model, small services, three lineages an arm. Which rules a
guide can state is this toolkit's reading of the published constructs; another server could
apply a definition's constraints otherwise. No computed answers were asked for, so
`cqf-library` operations are not measured. One O session's record (the discarded run's
immunisation-O-2-v1) held only its last turn's tokens; none of the rerun's.

## I again: the build (2026-12-15)

PROTOCOL.md, "I again: the build". Arm B: the developer writes the guide as arm O did, writes each
rule a guide cannot state as a SHALL sentence in it, and `raco fhir-server build` compiles that
English to code (Claude Code, `opus`, high effort, as the build's agent), checked by the build
and served with the generated server. One lineage per use case (six stages), set beside the O and
G lineages of 2026-12-14 (the same material and developer model). Kept: `results/2026-12-15-build/`
(stages, report, each stage's guide, rules, tests and lock).

| | right, every held-out step | rules across records | a stage costs |
|---|---|---|---|
| O, the guide alone | 85.1% | 51.5% | $0.27 |
| G, Python by hand | 96.6% | 100% | $0.13 |
| B, the guide and its build | **100%** (831 of 831) | 100% | $0.70 ($0.49 of it the build's agent) |

- Every B stage built with every statement implemented, and was right on every held-out step;
  none of G's 18 stages was right on all of v2 of labresults. B − G +3.4 points; the bootstrap
  interval is above zero (+1.2 to +5.8) and the permutation test with two B lineages against six
  G is not (p = 0.56). As stated: a direction, not a difference shown.
- What B gained over O is exactly the gap O lost on: rules across records 51.5% → 100%. What a
  guide can state, B 100% (O 95.4%, G 95.8%).
- Not equal: B's code was written by `opus` and G's by `sonnet`. The effect of the build cannot be
  told from the effect of the model from this run. B costs 5.2 times G's dollars and 6.9 times its
  input tokens.
- The developers wrote the rules as the build reads them: e.g. "A write of an Immunization SHALL
  be refused when, among the Immunization records the store holds, the one with the same id as the
  written one has status entered-in-error, …". The build's agent made each a Racket rule with tests
  the generated server alone accepts.

What it needs before it says more: more B lineages, and a G arm with `opus` (or B's build with
`sonnet`), so that the build and the model are measured apart.

## I again: the build and Python with one model (2026-12-15)

PROTOCOL.md, "I again: the build and Python with one model". The same material, both arms'
developers `opus`; B's build in its three passes (tests, code, review: fhir cf84224); three lineages
of each arm for each use case. Kept: `results/2026-12-15-one-model/` (stages, report).

| | right, every held-out step | services right on every step | a stage costs | input tokens a stage |
|---|---|---|---|---|
| G, Python by hand (opus) | **100%** (2,493 of 2,493) | 18 of 18 | $0.44 | 201k |
| B, the guide and its build (opus) | **100%** (2,493 of 2,493) | 18 of 18 | $1.72 ($0.95 of it the build's agent) | 1,497k |

- B − G = 0 on every class of step. As predicted: with the model held equal, Python by hand reaches
  the ceiling too, so B's +3.4 points of the run before (sonnet against opus) was the model's.
- B costs 3.9 times G's dollars and 7.5 times its input tokens; the build's agent is 2.1 sessions a
  stage now (it was 1.2) and the developer's sessions are longer (they wait on and read the build).
- The build's new passes, read in every B build: no decline anywhere, so the review pass never ran;
  no test of the test pass changed by a code pass; one dispute (immunisation-B-2: a refusing test
  whose record the profile already refused, disputed with that reason and corrected by the next
  round's test pass).
- The audit flagged three B sessions: each named a made-up identifier system (`http://x`) inside a
  test record it wrote; no request left the machine. Not counted, as J's lesson says.

What this says: on a small service with complete requirements, judged by scenarios of those
requirements, an agent good enough to get it right in Python needs no harness, and the harness
costs four times as much. What it does not test is where the harness is meant to help: obligations
the brief does not state (a published guide's hundreds of SHALLs), changes over a guide's versions,
and what the agent's work can be trusted with. That is the next experiment.

## U: US Core 8.0.0 served, judged by Inferno (2026-12-15)

PROTOCOL.md, "U: US Core 8.0.0 served, judged by Inferno" and the three entries after it. ONC's US Core
test kit (Inferno 1.2.1, suite `us_core_v800`, its FHIR API group: 543 tests with the one TLS test left
out) over Inferno's own reference data, profiles validated by HL7's validator offline. No session saw
the kit or its data. The toolkit: fhir a85f734. Kept: `results/2026-12-15-us-core/` (each arm's
Inferno JSON, what its server accepted of the data, the builds' rules and tests, the G sessions' code).

| | Inferno tests passed (of 543) | a run costs | time |
|---|---|---|---|
| ceiling: Inferno's reference server (HAPI, with terminology), as Inferno publishes it | 525 | | |
| L0: the generated server, no agent | **520** | $0 | |
| G: Python by hand (`opus`, high effort) | **519, 519, 518** | $5.34, $6.13, $5.84 | 20–22 min |
| B: `raco fhir-server build` (`opus`, high effort) | **331, 331, 331** | $7.35, $6.53, $5.97 | 19–23 min |
| B-1 with its UDI rule file removed (after the fact) | 520 | | |

**What every arm misses.** L0's 23 non-passes are non-passes for every G server too (G adds one
or two of its own, below). 14 of them are the ceiling's as well: the reference data holds no
QuestionnaireResponse (Inferno's published run skips that group too), nor what the ADI and
asserted-date searches look for. The other 9 are this setup's: six profiles' validation tests fail
because the judge runs offline (stored value-set expansions name terminology versions the validator
cannot check without a server), and three tests behind them, or behind data files the protocol does
not load, are skipped. The ceiling in turn misses 4 tests L0 passes: 525 against 520.

**G against L0.** My prediction (G at 70–90% of the ceiling) was wrong: in twenty minutes each
Opus session wrote a 3,200–3,900-line server that passes every search, read, `_revinclude` and
must-support test L0 passes, but one or two:
- **All three repeat a defect the toolkit had until this morning** (fhir a85f734): a transaction
  rewrote every string equal to an entry's fullUrl, so a DocumentReference's `identifier` (system
  `urn:ietf:rfc:3986`) became `DiagnosticReport/…`, which HL7's validator refuses. Fixed once in the
  toolkit, it is fixed for every guide it serves; each hand-written server makes it again.
- G-3 also answers a CapabilityStatement with empty `searchInclude` arrays, which FHIR JSON forbids.

**B: 331, and why.** Every build's agent turned one US Core sentence into a write rule: "Implantable
medical devices that have UDI information SHALL represent the UDI code in
`Device.udiCarrier.carrierHRF`". ONC's reference data breaks it — patient 355's implantable
defibrillator has a `deviceIdentifier` and a barcode image (`carrierAIDC`) and no `carrierHRF` — so
each build refused patient 355's whole transaction (473 resources) and Inferno found nothing for
that patient: 207 skips. The build did what it is designed to do: the rule's refusing test is one
the generated server alone accepts, and the sentence is a SHALL of the guide. With that one rule
file removed, B-1 scores L0's 520 exactly: nothing else the agents wrote (UCUM codes, data-absent
reasons, Provenance, the other UDI elements) cost a read. Three of three builds, the same rule.

**Writes, beside the protocol** (Inferno does not test them). Four invalid Patients POSTed to each
server — `gender: florp`, one claiming US Core with no identifier or name, an element the type lacks
(`birthdat`), a date off the calendar (`1990-02-30`): the generated server refuses all four (422,
naming the profile or the base type); all three hand-written servers store all four (201).

**The audit.** G-1 was flagged for an identifier system (`https://github.com/synthetichealth/synthea`)
in a test record it wrote, G-3 for naming its own test file `inferno_like.py` (from what it knows of
US Core certification); neither read a path outside its directory or fetched anything. Counted, by
the lesson of J. Read strictly (the protocol's rule counts a session that names Inferno as failed),
G is 519, 519 and 0. Also found: G-2 and G-3 both tested on port 8765 while running at the same
time, so some of their own checks may have reached the other's server; it did not touch the judge.

What this says.
1. **On reading and searching, the deterministic half and an agent by hand are level** (520 against
   519, 519, 518). The generated server costs nothing and takes a command; a hand-written one costs
   about $6 and twenty minutes, and carries its own copy of each defect.
2. **What the generated server adds is on writes**: it holds every record to the guide's profiles,
   which the hand-written servers do not do at all. Inferno cannot see that.
3. **The build's agent rules can be right by the guide and wrong for the data a server is given.**
   Here a SHALL on the data itself (an implantable device's UDI in `carrierHRF`) was held on every
   write, and ONC's certification data breaks it; FHIR's transaction rule (all or nothing) made one
   refused entry cost a patient. US Core 8's server statement does offer that write (Device:
   create, update and patch at MAY), so the build applied the guide as written. Where the fault
   lies is the data's: it is not US Core-conformant, and HL7's validator cannot say so because the
   requirement is prose. (An earlier version of this paragraph said US Core's server offers no
   writes; it offers them at MAY.)
4. Not measured, as stated: SMART, bulk data, `$docref`. The builds' check found one more gap of
   the generated server: `$docref` with no date range answered every document where US Core says
   the most recent of each type. Fixed after the run (fhir 30d992d); B-1's build checked again
   with no agent: 183 statements implemented, none unmet (it was 182 and 1).
