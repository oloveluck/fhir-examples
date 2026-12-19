# CLAUDE.md — fhir-examples

**Spec driven, first** (the owner, 2026-12-13: "the core point of the library"): the toolkit's
behaviour is generated from published packages and specifications, and what this repository adds is
the measurement — published content, third parties' verdicts, never expectations typed by hand
where a package or a reference states them. The rule is in the fhir repository's CLAUDE.md, "The
rule: everything is spec driven".

The examples repo of the fhir family (conventions, HTDP style and the package map live in the main
`fhir` repo's CLAUDE.md). Collection `fhir-examples`: `notes-to-fhir/` (free-text notes -> a model ->
FHIR checked against ig/ (FSH) with $validate, issues fed back by path; scored against answer keys;
recorded runs replayed by replay-test.rkt; `--brief` leaves the FSH out of the prompt), `screening/` (six FHIR languages — .fsh, .fhir6,
.fml, .vcl, .cql, .sof — each a module in its #lang, composed by main.rkt; `raco test` checks it),
`ig-servers/` (fetch.rkt: IG + transitive dependencies from packages.fhir.org into packages/,
gitignored, shasum-checked, packages.lock; verify.rkt: make-ig-server per IG, oracles from the IG
only — unmet, profiles resolve, examples accepted, read back, search by own values, includes,
mutations refused; main.rkt: the IG list + results/*.json; verify-test.rkt: results as floors, fetched
IGs only, no network), `examples/pipeline.rkt` (operations applied as
procedures, no server), `bench.rkt` (the spec-driven benchmark: tasks, scoring, model runs),
`cli.rkt` (`raco spec-bench`), `tests/bench-r4-test.rkt` (oracle/empty baselines on mCODE TumorSize),
`results/` (recorded runs: prompt, raw answer, FSH and score per round).

- A task = a published IG's FSH minus one leaf profile and its instances (`make-task!`), plus a prompt
  built from the published StructureDefinition's text: description/purpose and every constrained
  element's short/definition/comment — never constraint values (the test checks no pinned code leaks).
- `score-task` compiles the candidate inside the task's project with `fsh/check`, then: facet fidelity
  against the published differential (`facets`), the published examples against the candidate's
  profile, the candidate's examples against the published profile (fhir-validation, in the package
  context of the project / of the published IG).
- **A DSL against the representation it compiles to** (2026-11-16): a task has four prompts —
  `prompt.md`/`prompt-json.md` (DESIGN: the IG's words, the constraints for the model to decide) and
  `prompt-req.md`/`prompt-req-json.md` (REQUIREMENTS: the published differential in words,
  `requirements-text`: cardinality, must-support, types, bindings, patterns, slicing; neither FSH
  nor ElementDefinition syntax; only the definitions the profile uses are named) — and `score-task
  #:format 'fsh|'json`: a format's own front (`fsh-front`: `fsh check`; `json-front`: the resources
  validated as FHIR, the examples against the candidate's profile), then one FHIR-level tail.
  `json-oracle` (the published StructureDefinition and examples) scores as the IG's FSH does.
  `missed_facets` lists each published facet a candidate lacks; a primitive's fixed[x] and
  pattern[x] are one facet. `run-task! #:prompt 'requirements`, `raco spec-bench run … --format
  json --requirements`; a `claude -p --output-format json` answer is unwrapped and its tokens
  (thinking apart) recorded. `dsl-report.rkt --prompt requirements <task>…` sets the formats side
  by side over every run. The design prompt measures guessing (70% of its misses are shared by
  both formats) and names elements by ElementDefinition id, which favours JSON; the requirements
  prompt measures the encoding. Results: `results/2026-11-16-dsl-vs-json.md`.
- **Sizes and edits** (2026-11-16): `dsl-sizes.rkt [--count '<model command>']` sets each language
  beside the JSON it compiles to over published material (IPS and mCODE profiles, examples, value
  sets; fml's corpus maps; cql's corpus libraries), in characters and in the tokens the command
  reports (its input tokens less an empty prompt's); instances also with code systems aliased
  once (`aliased`) and as instances of their profile (fsh's `fhir->fsh/of-profile`: entries by
  slice, a lone `[0]` and what the compiler fills left out, each step kept only when the text
  compiles to exactly the resource). `edit-bench.rkt --model c --out d` is the paired test for instances: one
  change in words (status, date, note, quantity; `changes-of`) to a published example the
  languages round-trip, four arms (`fsh`, `fsh-rules` — the rules that change, compiled after the
  instance's own —, `json`, `json-patch`), one round, the changed resource compared whole.
  Findings: CQL is 13% of its ELM in tokens, VCL 28% of a compose, FML 52% of a StructureMap; an
  FSH instance is 96% of compact JSON as decompiled and 75% as an instance of its profile with
  aliases; every edit arm 60/60, the rules-only answer 26 tokens against 535 for the whole JSON
  (a JSON Patch: 50). Rounds 4 to 6 of the agent benchmarks: `agent-bench/results/2026-11-16-round4.md`
  (round 6, after a zone-less search date means the record's day and the summary says when no stay
  was open: FHIR-AgentBench 122 of 150; `…-misses-by-cause.md` sorts the misses).
- **A relational schema, defined by an agent** (2026-11-16, round 7; `agent-bench/results/2026-11-16-round7.md`).
  FHIR-AgentBench's truth is SQL over MIMIC-IV's tables, so: `fab/setup-tables.rkt` (one agent
  writes ViewDefinitions and `.sql` tables over the store until the benchmark's train queries give
  its answers: 2,074 of 2,098; `--amend` for one stated change; options before OUT_DIR),
  `fab/check-tables.rkt` (those queries asked of a workspace, no model; `--ids` for any list of
  questions), `fab/make-examples.rkt` (from the train split: kinds.md, `<n>.md`, phrases.md — the
  time phrases come from the CSV's `val_dict`, a Python literal read by `read-python`),
  `fab/run.rkt`'s arm `tables` (FAB_TABLES, FAB_EXAMPLES). Development 144 and 145 of 150 (round
  6: 122), unseen (`fab/test-heldout-150.json`) 145 and 144, at 72k input tokens a question;
  MedAgentBench 300 of 300 once the prompt says the grader's `route` shape. What moved agents from
  136 to 145 was the instruction to copy the example's query whole and change three things; told
  to "adapt" it they rewrote it. A question's `template` column is never given to an agent.
  The fourth prompt (2026-11-17: current ICU stay, exact name look-up, calendar "last year",
  value-only answers) over the WHOLE test split (`test-150`, `test-heldout-150`,
  `test-fresh-109`): 400 and 399 of 409. Eight are missed every time and none can be learnt from
  the train split (six of a kind only the test split has, whose query looks a label up in lower
  case; one organism query without the upper bound train always writes; one admission type the
  export does not carry). The tables, asked the benchmark's own queries, are right for 408 of
  409. The plan for the rest is in the round's write-up ("Plan for what remains").
  **Carried out, and the gate** (2026-11-17): the tables are held to the benchmark's rows and
  resource ids, not only its answers (`fab/check-rows.rkt`, `fab/check-ids.rkt`; workspace
  `tables4`: 409 of 409 test queries); an agent answers with `./answer --kind N "SELECT …"`
  (`fab/answer.rkt`: runs the query, writes answer.json with the rows' `fhir_id`s — three turns
  where there were five), which says what the train split's queries of that kind would not do
  (`fab/query-checks.rkt`, checks made from the train split by `make-checks`: a time phrase
  without its condition, a name not as stored, a value selected where the question asks whether
  …). Two notes are decisive (`hold?`: the phrase belongs to other kinds than the one given; a
  value where every train query of such a question selects a comparison): the answer is NOT
  written until the query is corrected or given a second time. `fab/gate.rkt RUN_DIR…` is the
  one verdict over scored runs: as scored; `fab/set-aside.json`'s 18 questions apart (the
  recorded answer contradicts the question or needs a value the export lacks: 8 test, 10
  validation; evidence in `results/2026-11-17-note-to-benchmark-authors.md`; never given to an
  agent); the rest right every time, missed sometimes, missed every time, or JUDGED BOTH WAYS
  (the same answer, word for word, marked right in one run and wrong in another: the judge is
  a model — one such in 4,147 repeated judgements); PASS = none missed every time and at most
  `--slips` (0) missed sometimes; then what a question costs. Whole test split, three passes:
  402, 401, 402 of 409 as scored, 1202 of 1203 in scope (the one is the judge's), PASS;
  validation sample 144 of 150, 144 of 144 in scope, PASS; 45.5k input tokens, 3.2 turns, 10 s a
  question — the baseline performance work is compared with (the gate must stay PASS).
  MedAgentBench run again on the same code, graded against our own server (`mab/grade RUN
  http://localhost:<port>/` over `serve-store.rkt`; it reproduces the benchmark server's grade
  of the earlier run): 300 of 300 at 39k tokens, 3.4 turns, 7.8 s a task.
  **Held out, then the loop on tokens and time** (2026-11-17/18;
  `agent-bench/results/2026-11-17-held-out-and-efficiency.md`). The 274 validation questions
  nobody had run or read (`fab/valid-rest-274.json`): 268 of 274 as scored, 267 of 270 in scope —
  the number for unseen questions; the three misses were questions of kinds the train split
  lacks (112 of 424 validation questions are), answered with the nearest example's SELECT. For
  them, each read from the train split and said of none of its 2,522 train and validation
  queries: `./answer` holds a time selected where the question does not ask when, or none where
  it opens with "when" (`when-regular?`: 471 of 471, 350 of 350), and a first or last row picked
  from several that differ (`tie-note`; kinds whose examples return every such row:
  `same-time-kinds`); a held answer prints the kind its note names (an agent in four had given
  the held command twice, which writes it); two prompt lines (no example selects what is asked:
  the schema's column; when a visit was is when it began). `transfers` rows name the Location
  (`location_fhir_id`): citation recall 0.971 -> 0.990. Tokens and time: the tables agent has
  the shell tool alone (`builtin`: Read and Write were 950 tokens a turn); `./kind N…` prints the
  kinds asked for and the time phrases once (they were in every turn's prompt); `./answer --say`;
  and when `./answer` writes the answer with no note it ends `done: …`, on which a PostToolUse
  hook (`fab/stop-when-answered.sh`, `run-agent.rkt` `#:settings`) ends the session — the closing
  turn was pure re-reading in 74% of 1,651 replayed sessions. Whole test split, three passes:
  1205 of 1227 as scored, 1202 of 1203 in scope (the one the judge's), PASS, at 29.1k input
  tokens (45.5k before) and 7.7 s (10.0) a question; whole validation split 415 of 424, 414 of
  414 in scope, PASS. Nothing is held out any more. Next, named there: the tool's cold start
  (0.45 s opening a workspace, half of it the search catalogue SQL does not use — a change to
  fhir-mcp's sources, so the kept views are computed again once), the kinds list and the schema
  in the prompt. A
  call of the model re-reads ~11k tokens at first (4.6k the runtime and its shell tool, the rest
  the prompt: kinds.md is in every one). Do not edit the modules agents invoke (`answer`,
  `query-checks`, `run`, the `kind` script), the examples or the toolkit's sources while a run
  is going: kept views are keyed by the engine's sources. A container restart kills a run;
  `fab/run --resume` picks it up from the records.
  **Iteration 3: three tools of one process** (2026-11-19, the same write-up). Arm
  `tables-tools`: `fab/tables-server.rkt` is an MCP server over the question's workspace whose
  tools are the arm's commands (`kind`, `sql`, `answer`: answer.rkt's `answer!`, the text
  `./answer` prints in tool wording, `tool-wording`); the agent has those alone (`--tools ""`,
  `mcp__tables`), a one-sentence system prompt (`run-agent.rkt` `#:system`), and the stop hook
  on `mcp__tables__answer`. Measured before building: a call carries 4.7k tokens with the shell
  tool and the runtime's system prompt, 1.4k with neither. Whole test split, three passes: 1206
  of 1227 as scored, 1203 of 1203 in scope, PASS, at 22.4k input tokens (29.1k) and 6.5 s (7.7)
  a question; validation 414 of 414 in scope at 22.0k. The `tables` arm's prompt is unchanged to
  the byte (the two run side by side). Tried and dropped first: picking a question's kinds by
  the words it shares with train questions (the kind used is in the top 3 for 350 of 424
  validation questions, the top 8 for 405). A second working copy (`git worktree`) is where the
  next iteration is written while a run uses this one.
  **Iteration 4: the prompt holds what the first call needs** (2026-11-19, the same write-up).
  A call of the model re-reads everything before it, so the tools arm's prompt keeps what the
  first call uses (schema, kinds, how to pick one and look names up) and the `kind` tool says
  the rest with the first example, once (`examples/next.md`, written by `tables-workspace!`):
  how to write the query and give it to `answer`, and the conditions of the time phrases the
  question's own words hold (`query-checks.rkt` `time-forms`, `said-times`: 424 of 424
  validation questions' phrases found, 1.7 kinds a question, where all 31 were printed;
  `every_phrase` lists them all). kinds.md names a slot by what it holds (`[when]`,
  `[first/last]`, `{patient}`: `make-examples.rkt` `shown-template`; two time slots of one
  question read alike — numbered, one answer compared them the wrong way round). Four checks
  came with it, each said of no train query: more than one thing selected, or every column
  (`one-selected?`: held); a name compared through `lower(trim(…))` is a name
  (`name-comparisons`); an empty answer under a name that is another name of its column plus
  the kind's own next word ("tf residual output": `own-word-readings`, `answer.rkt`
  `own-word-note`); a name matched by pattern (`by-pattern`, `exact-names?`: held — 0 of 2,098
  train queries use `LIKE`). Whole test split, three passes: 1206 of 1227 as scored, 1203 of
  1203 in scope, PASS, at 17.0k input tokens (22.4k) and 6.3 s (6.5) a question; validation
  414 of 414 at 16.7k. The confirming run was started three times (a validation miss, then a
  test-pass miss, each fixed by one of the checks above from the train split).
  **Iteration 5: what the first call can leave to the tools** (2026-11-21, the same write-up).
  Read from iteration 4's sessions call by call. (1) The shape note (`answer.rkt` `shape-note`)
  is printed only beside another note: alone it fired on 479 of 2,090 first answers, changed
  none, and cost a third call in 23% of sessions. (2) The `kind` tool takes the names the
  question gives (`names`) and answers how the tables write each (`tables-server.rkt`
  `names-text`: exact spellings by column, in the columns train queries compare with a name —
  `query-checks.rkt` `name-columns`, checks.json `names`; else the names that hold it and the
  names it holds as whole words), so the first call asks `sql` nothing and the schema comes
  with the first example, not in the prompt (`run.rkt` `next-steps`; the prompt 10.0k -> 6.8k
  characters; the other arms' prompts unchanged to the byte). (3) The agents do not inherit the
  hosted session they are started from (`run-agent.rkt` `withheld`: CLAUDE_CODE_REMOTE,
  CLAUDE_CODE_REMOTE_SESSION_ID, CLAUDE_CODE_ENTRYPOINT — 1,380 tokens a call of reminders
  about this session; `AGENT_BENCH_KEEP_SESSION=1` keeps them). The look-up replaced what the
  agents' own queries had shown them, and the confirmation found three misses, each fixed
  from the train split: a name is given with what every train query states beside it
  (`name-companions`, checks.json `beside`: `d_items.label` with `d_items.linksto`, 449 of
  449); beside an exact match, a longer name of the same columns that the question's own
  words spell (`held-statement`: "ostomy (output)"); a word that, in ten train questions or
  more, always goes with one selected column holds a query that selects another
  (`said-columns`, checks.json `says`: specimen, sex, discharged, terms; said of none of the
  2,522 train and validation queries). The container was replaced mid-run (a faster machine:
  iteration 4's code takes 5.4 s a question here, 6.0 before), so the comparison is on one
  machine, the same 150 validation questions back to back: iteration 4's code 16.7k tokens and
  5.4 s; the toolkit's changes 13.4k and 4.6 s; with the session withheld 11.5k and 4.5 s.
  Whole test split, three passes: 1205 of 1227 as scored, 1202 of 1203 in scope (the one the
  judge's: an answer word for word that of the passes marked right), PASS, at 11.8k input
  tokens (17.0k; the 90th percentile 12.5k, was 24.2k) and 4.6 s a question; validation 414
  of 414 at 11.5k. `tool-server.rkt` is the tool protocol the two tool servers share
  (`tool`, `handle`, `serve-tools`). Scratch analysis (`timeline.py` over the sessions'
  timestamps): of a question's 4.5 s the model's two calls are 2.8, the tools 0.4, the
  runtime's start and end 1.2.
  **Iteration 6: MedAgentBench by the same two moves** (2026-11-21, the same write-up). Arm
  `workspace-tools` (`mab/run.rkt`, `mab/tools-server.rkt`, `mab/stop-when-finished.sh`): the
  agent's only tools are `query` (the workspace's verb, defined by the arm in fhir-mcp's words
  for search, find and SQL, so the server says its tools 0.17 s after it starts and opens the
  workspace behind them — `open-reader`, `delay/thread`; loading the toolkit first took 0.70 s,
  which the first call of the model waited for), `post` (the payload as its argument;
  `mab.rkt` `post!`) and `finish` (`finish!`; its definition says an answer is a bare value,
  and a number written as a string is held once: `quoted-numbers`). Its prompt
  (`tools-template`, `tools-prompt`) is the question, three sentences on reading, how to act
  and the benchmark's definitions of the three functions that write (`writing-functions`,
  `tasks.rkt` `functions-text`): the six reading functions and the reading card are not in it
  (agents made 347 searches, five finds and one describe in 300 tasks). One machine, each
  graded by `refsol.py` against our server (`results/2026-11-21-mab/`): `workspace` (shell)
  300 of 300 at 40.6k input tokens and 6.4 s a task; the actions as tools 300 at 21.4k and
  4.9 s; with the prompt of what the first call uses 300 and 300 at 9.7k and 3.7 s (83% of
  sessions two calls of the model). The other arms' prompts are unchanged to the byte
  (`analysis/mab-prompt.rkt` against a working copy at the commit before). After adding an
  export to `tasks.rkt`, `raco make mab/*.rkt`: `racket -l-` loads the other modules' stale
  compiled files and fails on the contract.
  **Iteration 7: what a POST takes, said by `post`** (2026-11-21, the same write-up). The three
  POST definitions were 1.9k of a first call's 4.2k tokens and three sessions in four post
  nothing: the prompt names the functions that write (`function-url`, `function-title`), and
  `post` with the url alone answers that one's definition (`tools-server.rkt`
  `post-definitions`, read from the task's `functions.json`, which `run.rkt`
  `post-definitions` writes) as lines — `tasks.rkt` `function-outline`: each value of the JSON
  schema by its path, with the benchmark's words (1.2k tokens for the three where the JSON is
  1.9k) — with the grader's note for that resource (`grader-notes`: the route as plain text,
  `note` as one object; they were in every prompt). A POST written before its definition was
  said is held once (0 of 600 sessions). Two passes: 300 and 300 at 6.2k input tokens and
  3.7 s a task (iteration 6: 9.7k, 3.7 s); a first call is 2.3k tokens; agents ask for the
  definition in the same call as their first search four times in five.
  **Iteration 8: what both calls re-read** (2026-11-22, the same write-up). Counted in the
  model's tokens (scratch `count-tokens.py`: a one-word session with and without a text): the
  tools arm's prompt was 2.3k, 1.5k of it the kinds list, and the second call re-reads it; the
  `kind` tool's answer 3.6k, 1.5k of it the schema. For the tools arm alone (the other arms'
  prompts unchanged to the byte): the kinds list without what every kind says (`run.rkt`
  `short-kinds-list`, `short-kind`: "patient {patient}" is P, "of P" and `[when]` left out, a
  slot one word; about 1.0k tokens; which kind is picked moves no more than between two runs
  of one code, 7 of 150); the schema a line a table (`fab/schema-lines.md`, `schema-lines`:
  0.8k tokens; `schema-columns` holds it to schema.md's tables and columns in a test); and
  what each tool does said by its definition alone. Tried and put back: a shorter step 3 —
  its list of what the notes are about works as an instruction (left out, two questions of 150
  were answered with a time where they ask whether, and held: a third call). Same machine,
  the same 150 validation questions: 11.6k -> 9.9k tokens, 4.7 to 4.9 s either way. Whole
  validation split 414 of 414 in scope at 9.9k; whole test split, three passes: 1206 of 1227
  as scored, 1203 of 1203 in scope, PASS, at 10.0k input tokens (11.8k; a first call 3.3k, a
  second 6.3k) and 4.8 s. A working copy run by `racket <copy>/…/run.rkt` must be compiled
  whole (`raco make fab/*.rkt *.rkt`): its tool server, started by path, otherwise compiles
  itself at every start (1.5 s a question, which looked like a slower prompt).
- **The value experiment** (2026-11-22; `value-experiment/PROTOCOL.md`, written and committed
  before any run): does the language route (the languages, checked and run by the toolkit) make
  an agent more often right, cheaper or safer than the general route (FHIR JSON over REST and
  Python), with everything else held equal — model, harness (tools of one process, no shell),
  training material, a preparing agent, the validator behind writes, tuning effort (an agent
  whose only goal is to make the general route win gets 5 iterations on the development tasks),
  rounds. Four experiments: A1 FHIR-AgentBench and A2 MedAgentBench (third-party truth, but L
  has been scored on every question of both), B writing under rules with traps and C computing
  over a population (truth by construction, tasks written by an agent that has not seen the
  toolkit: what a claim should rest on). "Significant value" is defined there (right more often
  by 5 points with the interval above zero; or not worse by 3 at two thirds of the cost).
  `value-experiment/analysis.rkt`: the paired bootstrap, McNemar's exact test, Holm, the
  verdict; `analysis.rkt fab L=RUN,… G=RUN,…` over scored runs. Built so far: arm `rest-tools`
  (`fab/rest-server.rkt`; the other arms' prompts unchanged to the byte). Its smoke, ten
  development questions, unprepared and untuned: 9 of 10 at 40k input tokens and 5 calls (the
  shell REST arm of round 4: 69k), so the harness alone is a large part of what the tools arms
  saved. Ten questions decide nothing.
  **Narrowed and run: M** (the same day; the protocol's amendment, `value-experiment/RESULTS.md`).
  The owner asked for just enough to tell whether the FHIR tools add value over the harness
  alone. Arm `mcp-tools` (`raco fhir-mcp`'s query and describe, the reading card; the same
  `python` and `answer` from `rest-server.rkt WORK -`, which then reaches no data) against
  `rest-tools`, one pass of `test-heldout-150` (never run on either, nor on the workspace or MCP
  arms): 125 and 126 of 150; the difference −0.7 points (interval −4.0 to +2.7); input tokens
  25.5k against 29.9k, ratio 0.85 (0.69 to 1.05). No difference shown, a clear null by the
  protocol's bounds: the generic reading tools add nothing significant over REST and Python
  under the same harness. 21 questions are missed by both, and `tables-tools` is right on 19 of
  them (148 of the 150 at 10k tokens) — but that arm also has the training split's examples and
  checks, so what carries it is not isolated (the protocol's A1 would). `analysis.rkt` says
  whether a null is a clear one (`clear-null?`). A first start was discarded: the REST server
  had died before it (started with `nohup … &` from a tool call; start it with `setsid`), and
  the run script now checks the server before and after each arm.
  **S: narrative first against spec first** (the same day; the protocol's second amendment, the
  same RESULTS.md). The owner's hypothesis: English lacks the specificity a language provides;
  the spec, not the narrative, is the source of truth. `value-experiment/spec-first/`:
  `materials.rkt` (cql's vendored ecqm-content-qicore-2024: four measures, each with its
  published English narrative, its CQL and included libraries, its terminology, its authors' 190
  test cases — a fifth shown to implementers without expected results and with names removed,
  the rest scored), `try.py` (the implementers' own check: a `measure.py` over their sample, no
  expected results), `call-measure.py` (the scorer's bridge: it loads an implementation, calls
  it for a patient and passes back what it returned or raised, and decides nothing),
  `spec-first.rkt`
  (`run`, `score`, `report`, `misses`, `reference`). Five independent implementers for each
  measure and description write a Python `evaluate` from the narrative (N) or from the CQL (S,
  read, not run); the two prompts differ in the sentences naming the description alone. Right on
  the 151 held-out cases: N 93.0%, S 98.4% (+5.4 points, interval +2.1 to +9.3, none of 20,000
  label shuffles as large); implementers giving the same answers: 88.1% and 96.0% of cases
  (+7.9, +2.6 to +13.2); implementations right on every case: 0 and 10 of 20; the CQL executed
  by cql's engine (X): 150 of 151. The protocol's bar (5 points, interval above zero) is met,
  narrowly. The narrative fails two ways: implementers differ (breast's exclusions: 74%
  agreement), and implementers agree on a reading the measure does not mean (four cases all
  five got wrong the same way: which encounter statuses are "a visit"; a diagnosis "during" a
  window that the CQL says STARTS in it). S's own misses are translation slips (do-not-perform
  through a function two libraries away), which executing the specification does not make.
  S reads 250k input tokens against N's 139k. Four measures, one model: to be repeated on
  other systems.
  **Scoring is Racket** (the owner, 2026-11-22: "Code for scoring things should still be written
  in racket"). `spec-first.rkt score` holds everything that decides a result (`call-measure`,
  `answer-of`, `yes?`, `case-seconds`: the cases and expected results from the published test
  cases, the answer's shape, Python's truth of a JSON value, 20 s a patient with the
  implementation started again after one it does not finish); the Python bridge only calls the
  candidate's function. Scored again this way the 1,900 case results, the report and the misses
  are what they were. `analysis.rkt fab L=… G=… [OTHER=…]` prints every figure of RESULTS.md's
  M (the questions by arm, a session's tokens, calls and seconds, each kind of call, a third
  arm on the same questions); a number in a write-up comes from committed Racket, not from a
  scratch script (two 90th percentiles and one rounding of M's table were corrected by that).
  **D: the definition as the implementation** (2026-11-22; the protocol's third amendment, which
  also states the programme: one claimed advantage to an experiment — D, then B and C, then E
  (an error said at its cause) and S2 (S on another kind of system) — each stated before its
  run). The owner: "Operation definition make the implementation." `value-experiment/
  definition-first/`: `tasks.rkt` (tasks/<slot>/v1…v4: an operation's OperationDefinition,
  statement, change and cases, written by an agent that has not seen the toolkit —
  `definition-first.rkt author` — and every request decided again by a second agent given the
  requests alone — `check`: what it decides otherwise is dropped; the contract; each arm's
  prompt and directory; `fault-kind`: what a request asks, read from the definition), `try.py`
  (the implementers' own check), `definition-first.rkt` (`run`: a lineage is four sessions, the
  build and then each change in a new session over what the one before left; `score`: each
  stage's server started and sent its version's requests, in Racket — `call-with-server`,
  `post`, `wrong`; `report`, `misses`). `../implementers.rkt` is the analysis S and D share
  (two-level bootstrap, cases drawn within strata, permutation, cost ratios; S's report
  unchanged to the byte). Three operations (eGFR, corrected QT, anion gap), 752 requests, 30
  lineages, 120 sessions: by hand in Python 100.0% in all 15 lineages; declared in the capability
  language 94.0% (−6.0 points, −8.1 to −4.1) at 2.46 times the input tokens. The prediction
  (level when built, apart after changes) was wrong both ways. Every miss is one kind of
  request, a value POSTed under the key of another type than declared, which the capability
  runtime converted as it converts a GET query's text; on the other 506 requests both arms are
  right every time. Most of the extra cost is one session (a decimal input became a Quantity:
  548k tokens against 46k), because the guide did not say how a handler reads a Quantity and
  implementers parsed its printed form. Both gaps were fixed in fhir-server after the run (a
  POSTed value held to its key's type; `field`/`fields`; a tested guide example) and the same
  120 servers scored again: every declared server 100%, level — reported apart, as after the
  fact. No advantage found for the declared route for an agent; two defects found in it. From
  the trial: the audit's list must not name the agents' own directory (`/tmp/agent-bench/`),
  and an implementer told only "use this directory" searched the toolkit's source (the prompt
  now says to read nothing outside it; 0 flags in the 120 sealed sessions).
  **V: verifying against the source of truth** (2026-11-22; the protocol's amendments "after D: V",
  "V is every kind of artifact", "V-profile in full"). The owner: "without a single source of
  truth it's impossible to verify correctness", and then "beyond measure implementations. Also
  FHIR spec implementation, mappings, valueset definitions". An implementation written outside
  the toolkit is checked and corrected by agents that can read (R), have a third party's
  expected answers for a sample (T), or can run the published artifact on any input (O); truth
  is the third party's on inputs no session sees; the oracle's own agreement with it is
  reported as its ceiling. `value-experiment/verify/`.
  *V-measure* (`oracle.rkt`: the CQL executed by cql's engine; `verify.rkt`: `run`, `score`,
  `report`, `changes`, `broken`, `keep` — a scored run kept as one JSON file that the reports
  read): S's forty implementations, 120 sessions. No difference shown on the bar (O − R −0.7
  points, −4.4 to +2.8, on the twenty written from the narrative). R and T changed almost
  nothing (5 and 6 of 65 wrong answers fixed); O fixed 31 (48%), took implementations right on
  every held-out case from 10 to 17 of 40, and broke 25 right answers at seven times the
  tokens: 12 by copying the oracle's own disagreement with the authors on two diabetes patients
  (data exported without the value the case describes; one of them a sample patient), 8 in one
  session cut off at the 60-turn limit. An oracle is what makes checking find anything, and
  whatever it gets wrong is written into every implementation checked against it.
  *V-profile*: six US Core 9.0.0 profiles by rule
  (`profile-cases.rkt`: `profiles`, `cases` — the 28 published examples and 713 copies with one
  change of five kinds —, `truth`: HL7's Java validator's verdicts, committed under
  `verify/truth/`, `label` to make them again with a validator_cli jar; `agreement`, `ceiling`),
  `profile-materials.rkt` (what a session is given, by a rule: `spec-files`), `profile-oracle.rkt`
  (valid or invalid, nothing more), `profile-verify.rkt` (`build`, `run`, `score`, `report`,
  `changes`; a Python `valid(resource)` called through `call-valid.py`, scored in Racket).
  Measuring the oracle first was itself a result: this toolkit's validator agreed with HL7's on
  659 of the 741 cases, refusing nothing HL7's passes; the misses on the 158 sample cases were
  read and fixed as classes in fhir-validation, and it agrees on 736 (578 of the 583 held out)
  — the module's test holds those as floors. Disk: a session directory is ~2.7 MB (spec/);
  HL7's validator keeps 1.2 GB under ~/.fhir.
  The run (thirty implementations built, each checked in the three arms; 120 sessions; `built`,
  `broken`, `keep` as for measures): no difference shown on the bar (O − R +0.4 points, −0.3 to
  +1.2). R, T and O fixed 33, 27 and 48 of 109 wrong verdicts; O broke 5 right ones, four by
  copying the oracle's own disagreement with HL7's validator. The by-product is the finding:
  **an agent's validator written from the published definitions in one two-minute session was
  right on 96.3% of the held-out cases, where this toolkit's validator, as it was before any of
  HL7's verdicts was seen, was right on 89.5%** (21 of the 30 implementations ahead of it;
  `results/2026-11-22-profile-toolkit-before.json`, made by `profile-cases.rkt verdicts`); held
  to those verdicts on the sample cases it is at 99.1%, ahead of 29 of 30. What V shows, both
  parts: an executable source of truth makes checking find errors (44% and 48% of wrong answers
  fixed, against 8% to 30%), its checkers trust it completely, so it is worth what its own
  agreement with a third party's truth is — and setting the toolkit beside a third party's
  verdicts on inputs changed in one small way is what found its errors (61 of 583 verdicts,
  now 5). A trial's lesson: a session may write beside its directory (`../t.py`); run-agent's
  `settle!` keeps such files under `_outside/` instead of failing. And one of process: run
  `raco test -p fhir-examples` (the fetched guides' gate) BEFORE committing a validator change,
  and `raco setup --pkgs …` the dependents after one (a stale compiled dependent fails with
  `instantiate-linklet: mismatch`).
  **H: each engine held to its reference implementation** (2026-11-23; the protocol's entries "H
  begins" and "H part 1 after its first read"). No agents and no bar: the method that found the
  validator's misses, applied to an engine at a time. `value-experiment/reference/`:
  `fhirpath-cases.rkt` (the Pairs — `fp-pair`: search parameters and invariants of R4 core and US
  Core over US Core's examples, each search expression continued by one of `continuations`,
  V-profile's well-formed changed copies, HL7's R4 suite; `sample-expression?`: a fifth of the
  published expressions by SHA-1, the rest held out), `FhirPathReference.java` (the bridge to the
  validator jar's own engine: it calls and prints), `fhirpath-reference.rkt` (`pairs`, `ask`,
  `keep`, `ours`, `report`, `read` — the sample only —, `classes`, `suite`; each engine's answer
  in one compared form; `classes`: rules over the expression, the two answers and the
  reference's message, each under `ours`, `reference` or `open`; its test runs the live engine
  over all 172,527 pairs against `answers/fhirpath-reference.jsonl.gz` with the write-up's
  agreement as floors, in twelve seconds). Part 1, FHIRPath: held-out agreement 85.5% -> 89.1%
  (99.1% with the reference's departures from the specification set aside); three defects of
  this engine fixed (toString() of a complex value raised; children() in a hash walk's order;
  type().name of a nested element), seven of HL7's engine named with the specification's
  sentence. A struct named `pair` hides Racket's `pair?` in every module that imports it: the
  class rules matched nothing for one run. The jar's packages are not HAPI's published ones
  (`org.hl7.fhir.services.fhirpath.FHIRPathEngine`, `…elementmodel.Element.getChildList`):
  find a class with `javap -cp validator_cli.jar`, and set `JAVA_TOOL_OPTIONS=` to quiet the
  JVM. **Second pass** (the protocol's entry of that name, stated first): part 1's 678 unread
  held-out pairs opened (`read-opened`) — one more defect of this engine (hasValue() of several
  items), three more departures of the reference (conversions of a value read from the
  resource answer nothing; a path rooted at another type is no error), three things left open —
  and a FRESH set under the same rules (`fresh-pairs DIR ips|mcode`: `current-guide`,
  `current-fresh?`), 142,488 pairs nobody read: the same answer on 89.7%, 99.5% with the
  reference's departures aside, 66 (0.05%) under no class, none under a class that is this
  engine's (`classes … fresh`). The test holds the live engine to all three kept sets (40 s).
  **Part 2, the mapping language** (the protocol's "H part 2"): `map-cases.rkt` (`map-pair`: the
  tutorial's 25 maps over its 18 sources; `source-changes`, `map-changes` — a rule removed, a
  list mode, a `where`, a transform, each a text change to one rule line; a changed map gets its
  own url; `sample-map?`: a third of the maps), `MapReference.java` (one validator engine per
  step: its logical models loaded, each map parsed by the engine's own parser and cached, then
  `transform`), `map-reference.rkt` (the same commands as part 1's; an Answer is `error` or the
  result as canonical JSON; the report says how many agreements are both engines raising). 887
  pairs: held-out agreement 88.0% -> 89.8%, the sample 92.5% -> 96.4%; three defects of fml
  fixed (a text that is no number written into a number's element; an implicit copy where the
  target names a variable; `check` after the list mode), one of the reference's (a FHIRPath
  variable with an underscore). 52 held-out pairs differed under no class: eight sample maps
  did not cover seventeen. **Its second pass** opened them (two more fixes in fml: `append` and
  `truncate` of a complex value; the check warns of a FHIRPath function that does not exist;
  one gap named, not fixed: a `types` group for a primitive type is never run) and ran a fresh
  set (`fresh-pairs DIR`, `current-fresh-maps?`: matchbox's seventeen top-level maps over FHIR
  resources, 667 pairs, none read): the same result on 74.1%, 168 of 173 differences under no
  class — the mapping engine is not covered yet, and that set is the next to open (with the
  reference run as R4). `keep-ours!` in both modules refuses to write answers when the engine
  raised on every pair (a stale compiled engine does, and `error` is an answer).
  **Third and fourth passes** (the protocol's entries of those names): both engines as R4 over
  the matchbox set (`ask DIR JAR 4.0.1`, `ours DIR FILE 4.0.1`, `read-r4`; `load-version!`: a
  process holds one FHIR version, and the version's core package is this engine's context as it
  is the reference's; `MapReference.java` takes the version). The sample (six maps) tied as R4
  and R5 and held two causes, neither a wrong result here (`qty` of three arguments — fml's
  check warns now; `conformsTo()` without a validator in the reference); 98 of the other
  eleven maps' 108 differences were under no class. Opened (`by-map DIR REF OURS [4.0.1]`: every
  disagreement by its map, class and the reference's message): four causes, three this
  engine's and fixed in fml and fhirpath (`translate` into a choice element; a literal given to
  copy/cast/truncate; `memberOf()`), one the reference's (`resolve()` inside a Bundle: 61
  pairs). After: 561 of 667 the same as R4 (523), 529 as R5 (494), no difference left that is
  this engine's (`map-reference-r4-test.rkt`, a process of its own). The next unread set
  (`suite-pairs DIR`, `current-fresh-maps?` `'suite`): HL7's own structure-mapping tests, 199
  pairs, 183 the same before and after, 14 of the 16 differences the `conformsTo()` rule. The
  lesson: for maps a third of the MAPS is the wrong sample (a map is one feature); read by
  cause.
  **Part 3, the FSH compiler held to SUSHI** (the protocol's "H part 3" and "after its first
  read"): `SushiReference.js` (SUSHI 3.21.1 from npm as a library: what its own
  `sushiClient.fshToFhir` runs — the tank, the duplicate check, the exporter — with the
  definitions loaded once; `check N` gives N texts to that client too and counts the outputs
  that differ: 0 of 50), `fsh-cases.rkt` (`fsh-pair`: whole texts — SUSHI's 515 importer test
  inputs, the golden texts, the guide's blocks; `text-changes`: one rule line removed, or its
  cardinality, flag, binding strength, `(exactly)` or assigned value changed; `sample-text?`: a
  third of the published texts), `fsh-reference.rkt` (`pairs`, `ask DIR NODE_MODULES [N]`,
  `keep`, `ours` — `compile-project` over a one-file project with a config of the same facts —,
  `report` (same answer, same verdict), `read`/`read-opened` (disagreements BY CAUSE: the
  reference's message with what it quotes left out, or every path at which two answers differ:
  `difference-paths`), `classes`; an Answer is `error` or the resources as one JSON text, each
  beside its first error's message; `as-compared`: this compiler's `status` left out where
  SUSHI's client wrote none; its test runs the live compiler over all 2,802 texts against
  SUSHI's kept answers, with the write-up's agreement as floors and no text on which this
  compiler alone errs). 2,802 texts: the same answer on 57.6% -> 84.0%, the same verdict on
  75.5% -> 87.5%; ten causes of the sample fixed in fsh, three named, two open; 183 of the
  1,985 unread texts differ under no class. SUSHI is installed with `npm install
  fsh-sushi@3.21.1` into a scratch directory (83 MB; it reads ~/.fhir/packages) and takes 3.5
  min for the texts. Next, each with its own entry first: the unread FSH texts opened, SQL on
  FHIR.
  **B and C: the route as a whole, on truth by construction** (2026-11-30; the protocol's entry
  "B and C are run" and the four after it; RESULTS.md "B", "C", "B and C together"). The two
  experiments the protocol called what a claim should rest on. `value-experiment/`: `arms.rkt`
  (stores, a server started on a free port, a session of tools-only, a session's tool calls
  from its transcript), `tuning.rkt` (`tune!`, `tune-arm!`: an arm is a directory — prompt.md
  with placeholders, prepared/ — and a tuner agent whose only goal is that its arm wins gets
  five iterations on the development tasks; a tuner session that names a path under /home or
  /root is thrown away and run again), `audit.rkt` (`outside-paths`, `audit-run`: every
  session of a run searched the same way; a flagged session counts as not right),
  `stop-when-done.sh`, and `analysis.rkt`'s `writes`, `population`, `holm`, `keep` (a scored
  run kept as one JSON file under `results/`, read where a run's directory is).
  B, `writes/` (`author.rkt`: the agent that wrote the clinic's rules, store and 100 notes with
  truths, 50 plain and 10 each of five traps; `rules/clinic.fsh`: the rules as one profile, an
  invariant a rule; `serve.rkt`: a FHIR server that holds Observation writes, a Bundle's too,
  to the profile, or checks nothing; `tools.rkt`; `facts.rkt`: right / harm / missing from the
  store a session left; `writes.rkt`: `run`, `score`, `try`, `tune`). C, `population/`
  (`author.rkt`: conventions, 75 questions each over its own messy population, the answer for
  every patient; `check.rkt`: a checker agent that works every answer out again and an
  adjudicator for where it differs — it differed nowhere; `tools.rkt`; `population.rkt`).
  Sealed, three passes, `sonnet`: writing, language 99.2% right, general (REST on a validating
  server) 99.6%, unchecked server 99.6% (−0.4 points, −2.5 to +1.2), the language route at
  1.49 times the input tokens, harm in 2 language sessions and no other (a time nobody
  measured, which no profile refuses), and NOT ONE write refused in 720 sessions: the traps
  trapped nobody and the check was never exercised. Computing: every arm right on all 5,406
  patients' answers in every pass; tokens a task general 3.6k, SQL 4.3k, CQL 4.6k. So no
  significant value by the protocol's definition, either way it defines it; both at the
  ceiling, which is their limit. On other models, the arms unchanged (RESULTS.md "B and C on a
  smaller and a larger model"; `results/…/haiku/`, `…/opus/`): `opus` right everywhere;
  `haiku` writing 240, 235 and 236 of 240 (language, general, unchecked: +2.1 points, +0.4 to
  +4.6) and computing 180, 180 and 175 of 180 (CQL, SQL, Python: +2.8, +0.6 to +5.0) — under
  the protocol's five points, and the general route's misses are the form of the hand-off (a
  long JSON body that did not parse; a program that saved its answers and a session that
  never called `finish`: all five files it left were right, `left_unsent` in a score), not
  wrong data or wrong computing. No write was refused for any model: 1,680 sessions.
  Running `haiku` found a defect of the toolkit, fixed in fhir (a package index forced by
  two threads at once raised "reentrant promise"; sessions are scored on threads):
  `writes.rkt score` scores a session whose scoring failed from the store it left. Every tuner built the same thing in its route's terms: the conventions applied once
  in a prepared library (a Python module, a CQL library, SQL tables over views).
  Three things went wrong on the way and are the method's lessons. (1) The general arm's
  validating server let a transaction Bundle past the profile; that arm's tuner found it in
  one iteration. (2) Tuners left their directories: one listed the repository and counted the
  generator's lines, one read the experiment's code and another arm's tuned prompt. No sealed
  task was opened; both tunings were discarded and run again under the rule above. Move the
  author's files and other arms' tunings out of the tree while a tuner runs (`--roots DIR`
  keeps a tuning's directories elsewhere), and audit every session. (3) The first sealed
  result of C gave the language arms "significant value" (0.63 and 0.58 of the general arm's
  tokens): the whole of it was one call of the model, the one-message form that I had told
  the rerun tuners of and the general arm's tuner had not been told. Tuned again under the
  same tuner prompt the general arm cost 3.6k, not 7.4k. EVERY arm's tuner gets the same
  prompt; when it changes, every arm is tuned again. Where a departure from a stated rule
  was needed (which general prompt goes to B's sealed run), it was taken against the toolkit
  and said before the run. `git mv -k` of untracked files does nothing and exits 0: look at
  `ls` after a move.
  **S2: a guide's profiles from its narrative and from FSH** (2026-11-30; the protocol's "S2" and
  "S2 after its run"; RESULTS.md "S2"). S on another kind of artifact. `value-experiment/
  spec-first-profiles/`: `narrative.rkt` (a profile's published page cut to its words by a rule:
  title to "Formal Views"; `narrative/*.md`, SOURCE.txt), `described.rkt` (V-profile's build task
  with the profile as that narrative, N, or as the published definition decompiled to FSH, F —
  its test holds the FSH to the published differential: what does not come back is what the
  publisher restates from the base; the same `spec/` less profile.json; `run`, `score`,
  `report`, `misses`, `strata`, `keep`; J = V-profile's thirty builds read from its kept run),
  `every.rkt` (the second set: EVERY single change to each held-out example, HL7's validator's
  verdict against the profile and against the type alone — `truth-every/` —, `score`, `report`,
  `misses`). Sixty sessions, `sonnet`. As stated, on V-profile's 583 held-out cases: N 97.0%,
  F 97.4% (+0.3 points, −0.8 to +1.4): a null. The set could not have said more: its changes
  know nothing of the profile, and of 1,562 cases made the same way 875 are valid, 607 are
  refused by FHIR itself and 80 turn on the profile. On those 80 (the second set, stated and
  its truth committed before any implementation ran on it): N 89.0%, F 96.8% (+7.8 points,
  +3.5 to +13.0; permutation p < 0.0001), J 92.2%; level everywhere else. What the narrative
  did not say: `requester` is required when the intent is an order (an invariant), an
  identifier has a value, an extension occurs once. The lessons: MEASURE what share of a case
  set the factor can move before the run (I wrote "half" in the protocol; it was 5%), and sort
  cases by the reference's own verdict under the weaker definition (HL7's validator against
  the type alone), not by this toolkit's. HL7's validator labels 1,562 cases twice in ten
  minutes (`JAVA_TOOL_OPTIONS=` works: its package cache is under ~/.fhir); a report that
  bootstraps 1,500 cases over sixty implementations four ways takes ten minutes.
  **A1's untangling: the route against the training material** (2026-11-30; the protocol's
  "A1's untangling" and the three entries after it; RESULTS.md "A1's untangling"). M left the
  tables arm's 148 of 150 confounded with the training split it uses. Four cells, one pass
  each on `test-heldout-150`: R0 (M's `rest-tools`) 126 at 29.9k tokens; R1 (the general route
  prepared and tuned) 144 at 10.8k; T0 (the tables with their schema alone) 133 at 7.5k; T1
  (`tables-tools` as last run) 148 at 10.0k. The training material is +12.0 points on the
  general route (+7.3 to +17.3) and +10.0 on the tables (+5.3 to +15.3); the route is +4.7
  unprepared (−0.7 to +10.0) and +2.7 prepared (+0.7 to +5.3, McNemar p 0.12): under the
  protocol's five, though the tables alone answer at a quarter of REST's tokens. And the
  general route's tuner, given the same material, BUILT THE TABLES (a Python library that
  loads a patient from the FHIR server into SQLite under the benchmark's names): prepared,
  the two routes are one design in two implementations. Code, `agent-bench/fab/`:
  `prepare.rkt` (`dev`, `tune RUNS --roots DIR`, `try`, `prepared ARM`: `tuning.rkt`'s loop
  over `dev-50.json` with the benchmark's grader; the tuner is given train/ and the examples),
  `arms/rest/` (the chosen arm: prompt.md, prepared/fhirdb.py, items.json, sitecustomize.py),
  `tuning/rest/iter-0…5`, `plain-server.rkt` and the arm `tables-plain` (T0: `sql` and a
  plain `answer`; `plain-workspace!`; the other arms' prompts unchanged to the byte). Three
  things that cost time, each now guarded or noted: (1) an agent's Python program printed
  without end and filled the disk in a minute (1 GB of `program.out`): `rest-server.rkt` runs
  a program under `ulimit -f` (20 to 40 MB); a full disk also loses every command's output —
  write to /dev/shm to see anything. (2) The tuner's library kept 754 per-patient SQLite
  files under /tmp (300 MB): look in /tmp after a tuner, and delete such extracts before a
  sealed pass so that it reads what the committed arm builds. (3) Kept views are keyed by the
  toolkit's sources: after ANY change to fhir-mcp, sql-on-fhir, fhirpath or the foundation's
  serializers, the first statement over a tables workspace computes its views again — do it
  once, one process at a time (`raco fhir-mcp call query language=sql text="SELECT count(*)
  FROM <table>"` for each table, FHIR_MCP_DAEMON=0: five minutes for tables4), BEFORE starting
  sessions; four tool servers doing it at once took 4 GB each and were killed for memory.
  The session's own transcript and old `-tmp-agent-bench*` transcript directories are what
  fill the disk between runs.
  **N: a new guide for a new use case** (2026-11-30/12-01; the protocol's "N", "N: the material
  as made" and "N after its run"; RESULTS.md "N"). The owner, on S2: "US core profiles are one
  thing. Im thinking for the use case of developing applications and data models with FHIR.
  Creating new IGs for use cases." `value-experiment/new-guide/`: `tasks.rkt` (four use cases an
  agent that had not seen the toolkit invented — tasks/<slot>/v1…v3: BRIEF.md, CHANGE.md,
  cases.json with whether each record meets the brief; `dropped.json` what a second agent decided
  otherwise, `base.json` what HL7's validator refuses against the bare type; every fifth case a
  sample; the contract; each arm's prompt and directory), `try-l.py` / `try-g.py` (an arm's own
  check: this toolkit's validator / HL7's), `toolkit-verdicts.rkt` (this validator's verdicts on a
  guide's records, one process a guide), `new-guide.rkt` (`author`, `check`, `base`, `run` — a
  lineage is three sessions, the build and each change over what the one before left —, `score`:
  HL7's validator as a process over each stage's guide and its held-out records, `report`,
  `misses`, `causes` (wrong verdicts by HL7's message, and for records wrongly passed by the
  brief's reason), `keep`). 16 lineages an arm, 96 sessions, `sonnet`: **L (FSH with this
  toolkit) 86.9% of held-out records right, G (FHIR JSON with HL7's validator) 99.1%: −12.2
  points (−18.8 to −6.4)**, the same tokens. On every one of the 1,061 conforming records refused
  under an L guide this toolkit's validator had said valid: 590 it forgave or never looked at (a
  slice's value beside its discriminator; anything inside a slice below its direct children; a
  constraint that answers nothing), 471 are HL7's validator departing from the specification or
  unable to decide offline (a negative number before `and`; `toDate()`; a filter-made value set
  bound to a `code`) — asked of HL7's own FHIRPath engine through H's `FhirPathReference.java`,
  which is how the first reading of the causes (mine: "empty invariants") was found wrong. The
  toolkit was changed (the main repo's CLAUDE.md, "A guide written new"; fhirpath's and fsh's),
  and, AFTER THE FACT: the two validators on N's sixteen L guides agree on 94.6% (86.5%), and
  the L lineages run again (`results/2026-12-01-new-guide-rerun/`) are at 98.0% against G's
  99.1% (−1.1, −1.9 to −0.2), 20 conforming records refused where it was 1,061. What is left:
  132 records that should be refused for where a reference points (`only Reference(Patient)`,
  which HL7's validator given a record alone does not hold; G's agents wrote an invariant on the
  reference's text). **N2** (2026-12-01; the protocol's "N2" and "N2: the material as made";
  RESULTS.md "N2"; `results/2026-12-01-new-guide-n2/`): the same on four use cases nobody had
  seen (`physio`, `donation`, `pharmacy`, `dental` in `tasks.rkt`'s `areas`), both arms, the
  toolkit fixed before the author started: L 97.2%, G 99.6% (−2.3 points, −4.8 to −0.6), the
  two validators the same on 98.7% of L's records, tokens and time level. The changes after N
  carry; the route is still behind. L's 229 wrong: 101 a reference to the wrong kind of
  resource, 75 one lineage's value set of codes from a code system nothing defines bound to a
  `code` (HL7's validator refuses every such code; this toolkit's check said nothing), 21
  wrong-system codes HL7's validator offline passes, 14 `subject only Reference(Patient)`
  without `1..1` on an Observation (FSH says what changes: its author must know the base), 13 a
  range written as a cardinality. Found beside: this validator checks neither
  `minValue[x]`/`maxValue[x]` nor an extension's `context`. HL7's validator refuses a `Money`
  offline (it cannot look a currency up): 182 dental records left out. A `report` over 8,288
  records an arm takes over ten minutes: start it detached (`setsid nohup`), a tool call's
  limit kills it. **After the fact** (protocol "N2 after its run"; RESULTS.md "N2, after the
  fact"; `results/2026-12-01-new-guide-n2-rerun/`): the validator and the compiler changed
  (ranges, slices by type, extension context; a typed choice's children as SUSHI writes them;
  two warnings; `raco fsh <dir>` writes its files when there are only warnings), the validators
  the same on 8,192 of 8,288, and the L lineages run again: 95.2% against G's 99.6% (−4.3,
  −13.2 to +0.3) — fifteen lineages of sixteen right on every record but 28 wrong-system codes
  HL7's validator offline passes, and one that lost 366 records to `\.` in a regular
  expression, which the FHIRPath specification reads as `.` and HL7's engine refuses (now a
  note of fhirpath/reference-notes). Each run so far found the checker silent about HL7's
  validator somewhere new. Lessons: (1) every gate of the validator was a PUBLISHED guide
  with its examples, which measures refusing wrongly and says nothing of passing wrongly on
  rules nobody has debugged; (2) read a cause with the reference's own engine before naming it;
  (3) a wait loop on `pgrep -f "raco test -p X"` never matches (the process is `raco/main.rkt
  test`): wait on the log's last line or a marker file, or two suites run at once; (4) HL7's
  validator over 48 stages of ~200 records takes 25 minutes at three in parallel, the report's
  bootstrap ten.
  **N-small and I: a smaller model writes the guides; an application from its guide** (2026-12-01;
  the protocol's entries "N-small", "I", "I: the material as made", "I after its pilot";
  RESULTS.md "N-small", "I"). *N-small*: N2's use cases with `haiku`, 96 sessions: L 99.8%, G
  100.0% (−0.2, −0.5 to −0.0), tokens level (1.08) — the smaller model gets there by trying
  (forty calls and 1.5M tokens a session where `sonnet` took thirteen and 250k). My prediction
  (G at 85 to 96%, L ahead) was wrong. *I*: the owner asked for "a way to measure the
  effectiveness of developing software directly with this tooling. The idea of FHIR IG Driven
  development." `value-experiment/ig-driven/`: `tasks.rkt` (the six use cases the protocol names;
  the contract; each arm's directory and prompt — L: FSH.md, fhir-server's `store/app-guide.md`
  as SERVER.md, a `./serve` that is `raco fhir-server serve-ig guide`; G: Python's standard
  library), `try.py` (the one check both arms get: starts `./serve` on a free port for each sample
  scenario, sends its requests, prints the answers, no verdict; the service's temporary files under
  `.try/tmp`), `ig-driven.rkt` (`author` — requirements with rules of one record R, across records
  X, queries Q, lives L, and scenarios of steps `{do, path, body, expect, kind, tests}` —; `check`:
  a second agent decides every step from the requests and what each asks, `after-dropped`;
  `baseline`: a generated server over a guide that names only the types, `plain.json`; `run`;
  `score`: each stage's `./serve` started once a held-out scenario with its own TMPDIR, `send`,
  `meets?`; `report`, `misses`, `keep`). The pilot (`waitlist`, `homebp`; three lineages an arm;
  36 sessions, `sonnet`; 920 held-out steps a lineage): L 99.3%, G 100.0% (−0.7, −2.1 to +0.0);
  G right on every step in all 18 stages; L's input tokens 2.74 times G's (2.31 to 3.25). A
  hand-built service is one Python file of 14k characters written in one go in 77 seconds. Every L
  developer wrote a guide AND a program in front of the generated server (the requirements hold
  rules across records, which a guide cannot state), and the one L miss is that split (a rule
  added to the program's element list and never to the guide). Nothing was the generated server's.
  The four other use cases are NOT run (the protocol says why) and stay unseen. What the pilot
  points to: a guide that already exists (one command against a hand build, truth HL7's
  verdicts); requests that were not asked for; two parties and an incomplete brief. Method notes:
  an agent started from a linked directory leaves servers whose cwd is the RUN's path, not the
  agent's (`kill-under!` takes both); a generated server leaves `fhir-ig-*.db` and
  `guide-*.tgz` in the temporary directory (give it a TMPDIR of its own: 45 files after one
  run); a session's record can hold only its last turn's tokens (homebp-L-3-v3: look at
  `turns` beside the commands); a requirements author told to be complete writes a
  specification, and then there is nothing left for an executable one to decide — that is the
  design's limit, not the harness's.
  **J: the guide exists already** (2026-12-02; the protocol's "J: the guide exists already" and the
  four entries after it; RESULTS.md "J"). The owner, on I: "Even if writing python from a spec
  works without any way to validate or verify I'm thinking this could be problematic", and asked
  what else in Python is worth using. `value-experiment/ig-driven/`: `given-guide.rkt` (the guide
  by environment: AU Core 2.0.0 from `ig-servers/packages`, truth under `given-truth/aucore/`),
  `given.rkt` (`run`, `score`, `report`, `misses`, `reasons OUT DIR [ARM]` — HL7's own message
  for each record a service wrongly accepted, from the outcomes its labelling kept —, `keep`),
  `try-given.py`, `check-given.py` (HL7's validator on the sample records: arm G1's check),
  `serve-pyfhircheck.py`, `given-service/` (the 25-line guide that depends on AU Core and states
  the writes). Six profiles by V-profile's rule, 628 records (26 published examples, 602 single
  changes) judged by HL7's validator offline, 493 held out; a service takes `PUT /Type/id` and
  must accept exactly the valid ones. Arms, `sonnet`, five sessions a hand-built arm: L (the
  toolkit's server over the package as published) 49.1% — every write a 405, because AU Core's
  own statement asks for none; **L2 (the toolkit's server over `given-service/`, no session)
  96.1%, no valid record refused**; G0 (Python by hand, nothing to check against) 94.7%; G1
  (with HL7's validator on the sample) 96.8%; G2 (with `fhir.resources` and `fhirpathpy`) 94.1%;
  P (`pyfhircheck` 0.2.0 off the shelf) 65.9%. L2 − G0 +1.5 (+0.4 to +2.7), L2 − G1 −0.6 (−2.5
  to +1.3), G1 − G0 +2.1 (+0.1 to +4.1), G2 − G0 −0.6. A hand-built service is ~1,000 lines,
  1.7M to 2.6M input tokens and five to nine minutes; ten of the fifteen refused valid records.
  The first comparison of the ROUTE that meets the protocol's second bar (not worse by three at
  two thirds of the cost), and not the first. 17 of L2's 19 misses were this toolkit's
  validator (a datatype profile named by a slice's type was not enforced: AU Base's Identifier
  profiles); the same 17 are in every hand-built arm's list because the definitions tree
  (`spec-files`) holds no dependency's datatype profiles — on them the experiment compares
  nothing. After the fact (fhir f8338cf): the two validators the same on 623 of AU Core's 628
  cases (605), L2 491 of 493; `given.rkt`'s test holds 623 where the guide is fetched. Lessons:
  (1) READ the guide's CapabilityStatement before stating an arm that serves it — L as stated
  could not do the task, and L2 had to be stated after L was seen; (2) the audit's url rule
  flags a guide's identifier systems in program text (six sessions, no request sent): read a
  flag before counting it; (3) a session's record can hold one turn's tokens (aucore-G0-3);
  (4) `fhircraft` was not run (161 MB installed, 290 MB free); HAPI is the comparison a sceptic
  would add and is not here.
  **The gaps J left; two guides unread** (2026-12-02; the protocol's "the gaps J left, and the next
  unread sets", "the unread sets as first measured, and their second pass", "as it came out";
  RESULTS.md "The gaps J left, and two guides the validator had not been set beside HL7's on").
  The owner: "Deal with the gaps in my toolkit." No agents: the validator beside HL7's, by cause.
  AU Core's 628 cases 623 -> 628; US Core's third set 1,100 -> 1,112. Three of J's five cases
  were not the validator: AU Core declares the extensions and terminology packages, which the
  toolkit left out of every context by rule and dropped without a word when missing (now
  dependencies like any other, a missing one said, `raco fhir fetch <package> [version]` gets
  them from packages.fhir.org). Then two sets nobody had read, HL7's verdicts committed first
  (`ig-driven/given-truth/aucore/third/`, `verify/truth-sdc/`; `verify/sdc-guide.rkt`,
  `verify/sdc-cases-test.rkt`): AU Core's third set 721 of 740 as first measured, SDC 4.0.0's
  first set 697 of 736; IPA has no profile with four examples. After every disagreement was read
  (a second pass, stated before any held-out case was opened): 738 and 717. This validator's:
  nested slices on a discriminator's path (FHIR's blood pressure profile: 14 cases), the
  definition a `contentReference` names, constraints on elements defined by reference, a
  Quantity's code, a `#id` canonical with no contained target. HL7's, named: a newer extensions
  package than the guide declares (SDC's own framingham example is refused), R4's que-12
  corrected, items held to the profile at odd depths only (asked of the jar with one record at
  depths 1, 2, 3). By decision, refused here and passed there: a code its terminology.hl7.org
  system lacks beside a SNOMED coding (2 AU Core; 5 more in US Core's third set when the
  terminology package is in context — the test states its context), an invalid date two items
  deep (2 SDC). Lessons: (1) a guide's CONTEXT is part of what is measured: look at
  `missing-dependencies` before reading a disagreement; (2) HL7's validator loads the newest
  extensions and terminology packages in ITS cache, whatever the guide declares, so two runs of
  it on two machines can differ; (3) the disk: a labelling run plus the package store's cache of
  newly fetched packages filled it during a test run, and a full disk makes suites FAIL with
  stack traces (run them one at a time when under 300 MB, and delete case files once measured —
  `write` makes them again); (4) a protocol entry that limits reading to "sample cases" leaves a
  third set (which has none) unreadable: say what a second pass may open when stating the first.
  **G: the language derived from a guide** (2026-12-07; the protocol's "G" and "G: as it came
  out"; RESULTS.md "G"). The owner: "the ability to develop an IG and derive the language for the
  IG should be an entirely new capability", "Derived lang should be a racket lang." Built in the
  fhir repository (`fhir/ig`, `#lang fhir/ig <guide>`; its CLAUDE.md, "A language derived from each
  implementation guide"). No agents, no bar: three laws. (1) `ig-servers/language-test.rkt` (the
  fetched guides; the four vendored ones are held in fhir): every published resource claiming a
  profile of its guide is written in the guide's words and built again is itself — 871 of 871
  over eleven guides, 871 compiling (869 as first run: two FR Core Organizations were refused —
  a false positive of the validator, see the end of this entry).
  (2) `value-experiment/guide-language/verdicts.rkt` (`--all`, PROFILE_GUIDE, PROFILE_TRUTH as
  `profile-cases.rkt`; stated before it ran): a program compiles when HL7's validator accepts
  the resource on 2,520 of 2,556 cases (US Core 740/741, QI-Core 952/953, CH Core 828/862) —
  the validator's own agreement exactly, 0 differences from it, nothing HL7 accepts refused;
  763 of the 1,290 wrong cases have no form at all. (3) `examples/guide-language/`: a guide
  written new in FSH (`guide/`), a program in its language (`diary.rkt`, `#lang fhir/ig guide`)
  and `guide-language-test.rkt`, which edits the guide three ways (a slice renamed, an element
  required, a code removed) and sees the build fail at the program's line each time. Found on
  the way and fixed in fhir: the snapshot generator's base for an element stated inside a
  datatype (the new guide printed `"family": ["Chalmers"]`), and a validator false positive on
  QI-Core's own examples (a choice whose snapshot lists only shared children). (4) The same
  guide READ: cql's `model/guide-package` derives a CQL data model from a guide's package, held
  to the reference translator's documents (US Core 6.1.0: 49 of 49 classes, 1,045 of 1,071
  elements the same; QI-Core 6.0.0: 57 of 57, 1,163 of 1,198), and `examples/guide-language/
  Diary.cql` reads the diary in the guide's words (`R.systolic`, `R.arm`,
  `Patient.clinicNumber`). Not shown, and
  not to be claimed: that a person or an agent writes FHIR better in it.
  **The four gaps it named, dealt with the same day** (RESULTS.md, "The four gaps, dealt with";
  the fhir repository's CLAUDE.md, "The gaps the guide language left"). HL7's validator, fetched
  again (`validator_cli.jar` from the hapifhir releases: 205 MB, into the scratchpad), accepts
  FR Core's two Organizations: the validator refused a slice that says something at one of two
  discriminators; five variants of the profile given to HL7's settle the rule (refused only
  when a slice says nothing at any). A list of one where one value belongs, and one value where
  a list belongs, are errors (HL7's says both). fsh fills what an instance writes into, held to
  SUSHI 3.21.1 run on the same texts (`npm install fsh-sushi@3.21.1` into the scratchpad;
  `examples/guide-language/fsh-examples/readings.fsh`, checked `--context guide` by the demo's
  test — kept out of `guide/`, whose test edits the guide and wants the PROGRAM to break, not
  the guide's own example). `Patient.race.text` reads in CQL. Verdicts re-measured: unchanged.
  Method: write a cause beside a gap only after reproducing it (the CQL one was wrong), and a
  refusal "not asked of HL7's" is a question, not a finding.
- `model.rkt` is the shared model runner (`ask`, `extract-block`); `run-task!` and notes-to-fhir use it.
- `run-task!` talks to the model through files (`round-N.prompt.md` on stdin, `round-N.answer.txt`),
  kills the process group past `--timeout`, and feeds `check`'s diagnostics into the next round.
  (A `system` call with string ports once hung for 90 minutes after the model exited; do not go back.)
- **FHIR from Python, beside the alternatives** (2026-12-06; `compare/python/`: README.md is the
  method, committed before any scored run; RESULTS.md; `results/2026-12-06/`). The owner: "Once
  more I want to evaluate how good my FHIR tooling is compared to alternatives … maybe compare
  using FHIR from python?" `bridges/*.py` only call a library and print (fhirpath, view, validate,
  model, map: agentfhir, fhirpathpy, fhircraft, fhir4ds, pyfhircheck, fhir.resources);
  `compare.rkt` (`views`, `validation <set>`, `models`, `maps`) decides, with the judges this
  toolkit is held by (sql-on-fhir's `judge-answer`, `../../value-experiment/verify/
  profile-cases.rkt`'s cases and HL7 verdicts, fml's `judge-tutorial`); FHIRPath is the fhir
  repository's `fhirpath-suite.rkt --bridge`; `speed.py` times. Right: FHIRPath 933 of 934
  (fhir4ds 927, fhirpathpy 788, fhircraft 617); views 144 (fhir4ds 144); validation 1,112 of
  1,118 and 740 of 741 — as first measured, unread, 1,095 and 659 — (fhircraft 932 and 548,
  fhir.resources 912 and 632, pyfhircheck 742 and 499); classes from a profile 216 of 216
  (fhircraft 197, fhir.resources 144); the mapping tutorial 5 of 37 as found (the hub pinned a
  logical model's first definition: fixed in fhir), 37 after (fhircraft 11). Speed: quickest
  over many resources in one call, five to six times slower for one small question, 0.8 s to
  start. Method notes: install the other libraries into `/dev/shm` (a venv with
  `--system-site-packages`: 520 MB the disk does not have); pyfhircheck prints `TRACE:` lines on
  standard OUTPUT (keep a bridge's answers apart: `ask` reads only lines that begin with `{`);
  fhircraft takes 20 s to import and 4 minutes to register a guide with the base specification;
  fhir4ds 0.0.27's `fhirpath.models` import fails on a `__pycache__` pip leaves, its views need
  `create_connection()` to be fast (2.6 s to connect, then 137 ms; 21 s without), and it refuses
  `resourceType: "ViewDefinition"` in a view.
  **Second pass** (the same day; `compare/python/PASS2.md` the method, committed first;
  `RESULTS-2.md`; `POSITIONING.md`; `results/2026-12-06-pass2/`; `truth/qicore/`, `truth/chcore/`).
  The owner: "another pass evaluating agentfhir as a python library compared to alternatives and
  help me understand how I can market it as better". (1) Newest versions: fhirpathpy 3.0.2 is 796
  of 934 (2.2.4: 788); the rest as they were. (2) Validation on two guides the validator had
  NEVER been set beside HL7's on, HL7's verdicts (validator_cli 7.0.9) committed before any
  library was asked, each asked once: QI-Core 6.0.0 952 of 953 and CH Core 6.0.0 828 of 862 —
  1,780 of 1,815 (98.1%), nothing valid refused — against fhir.resources 1,449, pyfhircheck
  1,172, fhircraft 788 (no class for 8 of 21 profiles). 33 of the 35 misses are one gap: a
  resource inside a Bundle held to the profile the Bundle's slice or a reference names (CH
  Core's documents). (3) Where the error is, by the path of each case's one change
  (`profile-cases.rkt` `case-changes`; `compare.rkt` `where`, `points-at?`, `hl7-said`): of 978
  invalid cases agentfhir's report has a location at the change for 905 (92.5%), HL7's own 814,
  fhir.resources 609, pyfhircheck 421, fhircraft 393. (4) The wheel: 81 MB, 143 MB installed,
  the same 933 of 934 with no Racket on the PATH, first answer 1.3 s (source: 0.78 s).
  (5) A survey (downloads, stars, licences, each project's own claims; the FHIR MCP servers).
  `profile-cases.rkt` has the set `all` (`--all`: every profile two examples claim; a guide and
  its truth by PROFILE_GUIDE / PROFILE_TRUTH); `compare.rkt validation` reads COMPARE_HL7 (the
  labelling directory, for HL7's own report) and COMPARE_KEEP. Method notes: a NEW CONTAINER has
  the repositories and nothing else — link the packages by directory (`raco pkg install --link
  --deps force --no-setup ./vcl/ …`: a bare name is looked up in catalogs, and
  planet-compats.racket-lang.org is not reachable), install db-lib and unix-socket-lib, then
  `raco setup` EVERYTHING before `build-tools.sh`: an executable that embeds an uncompiled
  module compiles it at every start (3.0 s to answer `version` instead of 1.0;
  `PLT_LINKLET_TIMES=1` shows "compile-linklet … 242 times"). QI-Core 7.0.2 cannot be loaded by
  HL7's validator here (us.nlm.vsac 0.18.0 is on packages2.fhir.org alone). HL7's validator
  loads a guide in about 20 s once its cache is filled. fhircraft does not find an extension
  named by a versioned canonical though its package is registered. pypistats, pepy and other
  GitHub repositories are not reachable; a research agent with web search got the adoption
  numbers.
  **After it: a resource inside a resource** (2026-12-07; the protocol's "V-profile: a resource
  inside a resource, and a set nobody read" and the two entries after it; RESULTS.md, the
  section of that name; RESULTS-2.md, "After the fact: CH Core, read"). The 34 CH Core misses
  run case by case through both validators: 5 were `profile-cases.rkt`'s `toolkit-valid?`
  dropping a case's own `meta.profile` (HL7's validator is given the file as written: it keeps
  them now — every other floor held under that), 29 the validator's (the fhir repository's
  CLAUDE.md, "A resource inside a resource"): 862 of 862, read. Then IPS 2.0.1 as a set nobody
  read (`verify/truth-ips/`, HL7's verdicts committed first; `verify/ips-guide.rkt`,
  `ips-cases-test.rkt`; `compare/python/chcore-guide.rkt`, `chcore-cases-test.rkt`): 554 of 599
  as first measured (551 the day before), none refused that HL7's passes, the Bundle profile
  122 of 155; 565 after its second pass (a `type` discriminator, a choice's `_` sibling). 32 of
  the 34 left are HL7's validator run OFFLINE refusing an entry as "matches more than one
  slice" because it cannot check a LOINC code against a profile's value set — three of IPS's
  own published examples. Method notes: (1) the note this started from grouped the misses by
  HL7's messages and was wrong — run each miss through this validator before naming its cause;
  (2) a guide module that sets FHIR_PACKAGE_PATH must do so BEFORE anything loads
  fhir/spec-package (`ips-guide.rkt` asks for `spec-package-path` by `dynamic-require` after
  the `putenv`; required statically, the test skipped itself for "missing" dependencies);
  (3) while agents edit the language repositories, a `raco setup` or a test that compiles
  against them fails or crawls for reasons that are not the change under test (`tokenize:
  contract violation`, a corpus test at fifteen minutes that takes fifteen seconds): look at
  which module the error blames before reading it; (4) HL7's validator labels IPS's 599 cases
  in about ten minutes.

- **The published guides the ecosystem work is held to** (2026-12-12; the fhir repository's
  `docs/ecosystem-alignment-plan.md`, phases A and B; `ecosystem/`). `guides.rkt`: seven guides other
  people wrote (CQL IG 2.0.0, CPG 2.0.0, SDC 4.0.0, CDC's opioid decision support, WHO's
  immunization guide, CQF Measures 5.0.0, the Subscriptions backport), fetched with their
  dependencies into `ig-servers/packages` and pinned in `packages.lock` (`racket
  ecosystem/guides.rkt`). `census.rkt`: what they hold (378 Libraries, 363 with their CQL, 359
  stating `parameter`; 189 PlanDefinitions, 182 of them event-condition-action rules; the
  expression languages: three, in five spellings) — the plan's section 3, every number held by
  `census-test.rkt`. `expressions.rkt`: every one of their 2,393 Expressions asked through the
  foundation's seam (`fhir/expression`): 2,249 prepared (WHO's 1,844 all; CDC's 17 all), 114 that
  need what applies them (CPG's ActivityDefinitions are read in the Library of the plan that
  applies them), 26 that name a definition their own Library lacks (read one by one: the guides'
  own mismatches, and one Library that is a comment from its third line on), two that are not
  their language (a guide's typo; a query of another server), two that call `weight()`. And the
  guides' Libraries translated whole by cql: 359 of 363 with no error (the four are cql's: its
  CLAUDE.md). `reference/` and `reference.rkt`: the reference engine, `cqf-fhir-cr` 4.17.0 from
  Maven Central behind a bridge that only calls and prints (its README says what it answers and
  what to know before trusting an answer: errors arrive as answers; it finds a Library by a
  naming convention CPG's do not follow; it compiles FHIRPath as CQL); built by
  `reference/build.sh fetch` (222 MB of jars, not committed, pinned by `lib.sha256`), and its
  tests skip themselves where it is not. Method notes: `ig-servers/fetch.rkt` downloaded from the
  registry entry's `dist.tarball`, which is another host (packages.simplifier.net) and refused
  here — it asks the registry's own `<name>/<version>` first now, as the foundation's fetcher
  does; my first census, a scratch Python script, counted CQF Measures' Libraries as 28 (those
  with parameters) where there are 36: the plan's numbers were made again from committed Racket;
  a subagent's harness refuses to write a report `.md` file: ask for its findings as its final
  message and write the file yourself.

- **The Library as the module, held to published content** (2026-12-12; the fhir repository's
  `docs/ecosystem-alignment-plan.md`, phase C; cql's CLAUDE.md, "The Library as the module").
  Five things in `ecosystem/`, each a law over other people's Libraries:
  - `libraries.rkt`, `libraries-test.rkt`: each of the 363 published Libraries that carry their
    CQL, translated, and its `parameter`, `dataRequirement` and `relatedArtifact` lists compared
    with the published ones entry by entry; every difference in a class named by a rule over the
    two sides. `parameter`: 5,609 the same, 35 named (24 wider there, 2 narrower there, 9 not in
    the CQL). `dataRequirement`: 300 the same. `relatedArtifact`: 1,659 the same. Nothing under no
    class. All 363 translate (`census-test.rkt`'s floors: CDC 27 of 27, WHO 279 of 279).
  - `library-evaluate.rkt`, `library-evaluate-test.rkt`, `truth/library-evaluate.jsonl.gz`:
    `Library/$evaluate` against the reference engine for 594 cases (every Library of the CQL IG,
    CDC's opioid guide and WHO's immunization guide, for the guide's example patients). The truth
    was asked (`racket ecosystem/library-evaluate.rkt ask`) and COMMITTED before the operation was
    run on a case; this toolkit is asked at the instant the engine was (the libraries read the
    clock) and for private definitions too (the engine returns them whatever is asked). Both
    answers are read into a normal form (`normal`: the engine's encoding of a value is its own)
    and each difference classed leaf by leaf (`kinds`). As first measured, unread: 8,530 of 9,051
    values the same. After reading (cql's CLAUDE.md lists what was this toolkit's: ten things,
    four of them defects of the engine and one of fhirpath): 8,557 the same and 494 a named
    difference of encoding or clock — `empty-string` 470, `date-period` 15, `time-format-there`
    6, `clock` 2, `bare-there+null-in-list` 1 — none an error here, none under no class. Four
    cases the engine could not evaluate (`error-there`).
  - `library-elm-test.rkt`: the CQL IG's and CDC's 36 Libraries with their CQL taken out, so each
    and every Library it includes is held by its PUBLISHED ELM (the reference translator's):
    `Library/$evaluate` answers the same 534 definitions as from the CQL. WHO publishes no ELM.
  - `library-profiles-test.rkt`: the 363 Libraries as this toolkit computes them (ELM beside CQL,
    parameters, dependencies, data requirements) validated against the CQL IG's cql-library,
    cql-module and elm-json-library and CRMI's computable and shareable Library profiles: nothing
    the toolkit writes is an error; one CQL and one ELM content in all 363 (75 as published); 59
    with no error at all (50 as published). One minute.
  Method notes: (1) `guide-content` builds a guide's whole content at every call (16 s for WHO):
  bind it once a guide; (2) an issue's severity is a string, not a symbol (my first profile run
  filtered on `'error` and reported every Library clean); (3) the engine writes a null and an
  empty list inside a tuple alike, as a part with a name and nothing else, and an empty string as
  null: read `normal`'s header before reading a difference; (4) asked with one patient the
  engine takes about a second a Library, 594 cases ten minutes.

- **Measures, held to published content** (2026-12-12; the fhir repository's
  `docs/ecosystem-alignment-plan.md`, phase E; cql's CLAUDE.md, "Measures, completed"). In
  `ecosystem/`, each a law over other people's measures:
  - `ecqm.rkt` (`racket ecosystem/ecqm.rkt` fetches it): cqframework/ecqm-content-qicore-2024 at a
    pinned commit, 71 measures and the 3,509 test cases MADiE exported with them (proportion, ratio,
    continuous variable and cohort; patient- and episode-based; several groups; stratifiers;
    supplemental data), into `ecosystem/content/` — 359 MB, NOT committed; a test that reads it
    skips itself with a note. A measure's cases are read two ways: a Case a patient (ids as
    written), and the measure's loose files with every id made unique (what a summary is over).
  - `measure-evaluate.rkt`, `truth/measure-evaluate.jsonl.gz`: the reference engine (`cqf-fhir-cr`
    4.17.0) asked 3,815 questions (each eCQM patient's individual report, each measure's summary
    and subject list; WHO's 41 measures the same three ways) and its answers COMMITTED before this
    toolkit was asked. For reports it is a weak reference, which is itself the finding: no report
    for 753 of the 3,509 patients, MADiE's populations for 2,528, others for 228.
  - `ecqm-cases.rkt`, `ecqm-cases-test.rkt`: every case's populations and measure observations
    against MADiE's expected individual report. **As first measured 2,906 of 3,509 the same (32
    measures with every case); after the differences were read, 3,378 (59 of 71 measures).** The
    131 others, every one under a class: 75 the seconds-and-milliseconds rule (the same once cql's
    `current-subsecond-precision` is `'combined`: the owner's decision, cql's notes), 43 a value
    set the content does not carry (two value sets), 7 the reference engine's answer and not
    MADiE's, 6 named in the test (four expect a numerator exclusion outside the numerator, one
    names resources the export lacks, one a CQL `Message` of severity Error). No case on which the
    reference engine agrees with MADiE is missed (the test holds that). What reading them fixed in
    cql is in its notes (ten things, among them that a query's `return` is distinct by default).
    Three and a half minutes. **Since cql's default is the specification's seconds rule
    (2026-12-14): 3,452 (60 measures); the `subsecond` class is the other way round now** — the
    same once the two are SEPARATE precisions — and holds one case (HF beta-blocker: a heart rate
    at 14:40:00 `during` an encounter from 14:40:00.000, which cql-execution, MADiE's engine,
    compares as two precisions while it reads a duration's as one).
  - `measure-requirements.rkt`, `measure-requirements-test.rkt`: `Measure/$data-requirements`
    against the effective data requirements each of the 71 Measures publishes of itself (1,773 in
    all, computed by the authoring tool from the same CQL): 1,407 the same; 180 published with
    MORE filters (the tool turns conditions around a retrieve into filters); 63 published for a
    medication by reference (which cql does not follow); none stated here only, none there only.
  - `measure-reports.rkt`, `measure-reports-test.rkt`: WHO's 41 immunization measures, 164
    questions, against the reference engine — 160 the same populations and scores, 4 the one
    measure whose library is in `context Immunization` (the reference counts nobody, this toolkit
    evaluates once a patient; neither is the count of events it means); and CPG's nine published
    MeasureReports (continuous-variable "metric" measures, asked with the patient's Encounter as
    the library's parameter and on the report's day) — 6 the same, 3 the published library's own:
    its definition subtracts two choices, which its published ELM reads as Integers (null for the
    weights), while the published reports state a rate in kg/d.
  The Library comparison of phase C moved with it (`libraries-test.rkt`): `parameter` 5,611 the
  same and 33 named (5,609 and 35): the two "narrower there" were definitions that subtract a
  choice from a choice, which cql now types as the reference translator does.
  Method notes: (1) MADiE writes a measure observation as a population entry coded
  `<population>-observation` whose `count` is the VALUE observed; (2) a case is one patient's
  record whatever its resources' `subject` says (some name `Patient/Patient-1`, the id before
  export); (3) MADiE's report for a two-group measure may state one group: compare as many groups
  as it states; (4) a full checkout of the content is 4.8 GB (the fetch reads four folders); (5) a
  first tally put 25 requirement differences under "here only" that were one published rule seen
  twice (a filter said twice): de-duplicate before classing.

- **Forms: a response held to its form, by HL7's validator** (2026-12-13; the fhir repository's
  `docs/ecosystem-alignment-plan.md`, phase F, first part; its CLAUDE.md, "phase F, forms"). In
  `ecosystem/`:
  - `forms.rkt`: the material. Three guides publish responses beside the Questionnaires they
    answer (SDC 5, WHO's immunization guide 33, CPG 3); each response is a case, and so is each
    of up to four single changes of each of seven kinds (`remove`, `twice`, `type`, `code`,
    `unknown`, `group`, `moved`: `response-changes*`, a seeded draw). `current-form-set` 2 is a
    second draw from the changes the first did not take. `racket ecosystem/forms.rkt write DIR
    [2]` writes the cases (and each guide's Questionnaires to `DIR/<guide>.forms/`: a guide may
    publish a form as an EXAMPLE, which HL7's validator does not load from the package);
    `… label DIR JAR [2]` asks HL7's validator and keeps its answers as `truth/forms/*.json`
    and `truth/forms-2/*.json`.
  - `reference/ValidatorBridge.java`: HL7's validator as a library (validator_cli 7.0.9: its
    `ValidationEngine` with the command line's own fetcher, `QuestionnaireMode.REQUIRED`, no
    terminology server), one answer a file: its errors, or what it RAISED. The command line
    writes nothing for a whole folder when it raises on one file, which it does on 46 of these
    cases ("Expected answer and actual answer have incompatible types"). Held equal to the
    command line on every case the command line answers (SDC's 129, CPG's 15).
  - `forms-validation.rkt`, `forms-validation-test.rkt`: each case's errors read as KINDS
    (`type option repeats unknown place order required disabled group both code other`:
    `kind-there` of HL7's message, `kind-here` of this validator's) and compared as sets. A case
    is `same`, `raised-there`, `undecided-there` (HL7's validator offline could not check a code
    the form's own value set lists) or `differs`. Truth committed before the validator was run on
    a case (a423e17, 4607cbb). **Set 1, as first measured, unread: 739 of the 794 cases HL7's
    validator decides** (SDC 123 of 129, WHO 601 of 650, CPG 15 of 15; the same verdict on 791).
    Read by cause, four things were this validator's (`enableWhenExpression` not evaluated; a
    contained value set with no listed codes not asked by its url; qrs-1 never asked of an item
    nested through an answer; `!=` of an unanswered question taken as true): 790 the same, 4
    undecided there, 0 differing. **Set 2, which nobody had read: 606 of 611 as first measured**;
    one more cause (an item moved out of its place counted for an `enableWhen`): 608, 3 undecided
    there, 0 differing. The test holds each guide's counts as floors and nothing under `differs`.
  Method notes: (1) WHO's published responses are mostly INVALID by HL7's validator (2 of 33
  pass: a `date` answer where the form asks a `dateTime`, thirty times), so "the published
  examples pass" would have been the wrong oracle here; (2) comparing KINDS, not verdicts, is
  what found three of the five causes (the verdict agreed on 791 of 794 at the first run);
  (3) HL7's validator takes about 45 s to start, so a bridge that keeps one engine is the
  difference between minutes and an afternoon once it has to be asked file by file.

- **Forms: `Questionnaire/$populate` over the published forms** (2026-12-13; phase F; the fhir
  repository's CLAUDE.md, "Forms: generated from the guide's package where the package says it").
  In `ecosystem/`:
  - `forms-data/population.json`: no guide publishes what a populated form should hold, so the
    data is written — a patient with two names, two addresses and identifiers, a practitioner,
    related persons (one of another patient), observations chosen to turn the observation-based
    rules (an older weight, a later preliminary one, one with a `focus`, another patient's, a
    height in another unit), a condition, medication requests, an immunization.
  - `forms-populate.rkt`: a Question is a Questionnaire of SDC, WHO's immunization guide or CPG
    (53), populated for that patient with the launch contexts `patient` and `user`. `ask` keeps
    the reference engine's answers (`truth/forms-populate.jsonl.gz`, committed BEFORE this
    toolkit's populate was run: 349d4ab). `populated`: this toolkit asked as an operation over a
    store that holds the data and the guide's definitions (`call-with-guide-store`). `findings`:
    answer by answer — an Answered's path is its items from the top, each `(linkId . n)`: a
    linkId may hold `/` and `.`, and a path written as text with either as its separator read
    wrongly. `mechanism-of` reads off the form which of the guide's mechanisms answers an item;
    `named` holds the differences read and decided. `map-outcome`, `map-through-operation`: the
    guide's own example of map-based population, directly and end to end.
  - `forms-populate-test.rkt`. The reference engine is a WEAK reference for forms (it compiles
    FHIRPath as CQL and runs no query: reference/README.md, note 4): it gives 23 answers. As
    first run, before anything was fixed: 17 the same, 7 only there (five a population context
    whose value — a patient's name, a datatype — was handed on as JSON and read as nothing; two
    the map route raising on a shadowed name). Now 21 the same and 2 only there, one named
    cause: the form names a StructureMap, which the guide says takes precedence and the
    reference engine ignores. 27 answers are given only here, each by a mechanism of the guide
    (floors by mechanism). What the written data must give is asserted answer by answer. The
    guide's map over its published Bundle: 7 of the 11 published answers, the 4 others the
    published response's own; through `$populate` over a store, with the form's queries run as
    searches (`%patient` where the published text has `%37patient`, which is no FHIRPath), the
    same 10 answers and no issue.
  Method notes: (1) the published PHQ-9 response states a total of 13 where its own weights sum
  to 10, and the form's scoring expression reads top-level items where its questions are inside a
  group: a published example is not a calculation oracle until it is checked against itself;
  (2) `resources->data-source` does not search, so an `x-fhir-query` needs a store (or a server)
  as its data: the first run said "this data cannot be searched" for every query.

- **Forms: `Questionnaire/$assemble` over 28 cases, beside a third party** (2026-12-13; phase F;
  the fhir repository's CLAUDE.md, "Forms: `Questionnaire/$assemble`"). In `ecosystem/`:
  - `forms-assemble.rkt`: a Case is a root Questionnaire and what a server would hold beside it.
    The guide publishes one worked example; it is three cases (as the package holds it; with its
    children at the version the root names; with its second prefix corrected) and 25 more are
    written, one to a rule of the guide's page, every extension made from the generated catalogue.
    `ask NODE_MODULES` keeps the reference's answers (`truth/forms-assemble.jsonl.gz`, committed
    BEFORE the operation existed: 6dbd086, ebc6f1d); `report` prints the comparison. An answer is
    read into FACTS (`normal`: a line for each item at its place, each extension, each condition's
    question, each contained id) and each difference classed by a rule over the case and the fact
    (`fact-class`, `reference-classes`; `outcome-causes` for the cases whose outcome differs).
    `published-findings` sets the corrected example beside the guide's own assembled form.
  - `reference/sdc/`: the bridge to CSIRO's `@aehrc/sdc-assemble` 2.0.3 (its README says what the
    library does and does not do: it is a partial reference).
  - `forms-assemble-test.rkt`: what each case must give is asserted from the guide's sentences;
    beside the reference the same outcome on 16 of 28, 96 facts the same where both assemble, and
    all 12 outcome differences and 144 fact differences classed (13 classes); beside the guide's
    assembled form 65 facts the same and 54 under five classes of the published form's own.
  Method notes: (1) the reference refused 17 of the first 27 cases for its own layout rule, so
  they said nothing: cases were moved into the layout it reads BEFORE any answer of ours existed;
  (2) a case added after the truth was kept (the corrected example) is asked of the reference
  first, and the other answers checked unchanged; (3) hl7.org serves a guide's pages under
  `/en/` (the page at the root is a redirect script of 800 bytes).

- **Forms: `QuestionnaireResponse/$extract` over 53 cases, beside three third parties** (2026-12-13;
  phase F; the fhir repository's CLAUDE.md, "Forms: `QuestionnaireResponse/$extract`"). No one
  implementation at hand does the guide's four mechanisms, so each is set beside the one that does
  it. In `ecosystem/`:
  - `forms-extract.rkt`: a Case is a form, a response and the guide whose package holds the form's
    map and structures. WHO's immunization guide publishes 33 responses to forms wired to
    StructureMaps (all 33 are cases); SDC's extraction examples are forms with no response, so one
    is written for the item tree its four "complex" examples share (`forms-data/extract/`, and a
    second that answers less), one each for its demographics, PHQ-9 and hunger forms; its
    multi-subject example has a published response; eight small forms are written, one to a rule
    of observation-based extraction. `ask-maps VALIDATOR_JAR` (HL7's validator's StructureMap
    engine: `reference/MapBridge.java`), `ask-cr` (cqf-fhir-cr), `ask-templates NODE_MODULES`
    (CSIRO's `@aehrc/sdc-template-extract` 1.0.17) keep each reference's answers
    (`truth/forms-extract-{maps,cr,templates}.jsonl.gz`, committed BEFORE the operation was run on
    a case: 19988ef). `report [CASE…]` prints the comparison. An answer is read into PARTS (a
    resource's type and a line for each value, generated ids masked wherever they stand, the
    entry's request among them); ours and theirs are paired resource by resource (`paired`: the
    most shared facts first); a case that one side does not answer has a cause (`outcome-causes`,
    a rule over the words said), a fact one side alone states a class (`fact-classes`).
  - `forms-extract-test.rkt`: what the written cases and the guide's own forms must give is
    asserted from the guide's sentences (which items are extracted, what an Observation takes
    from the response, categories, a code-level mark, components and members, an update where an
    id is answered, a choice named bare, the warning for values with no resource to go into);
    beside the references nothing is under no class and no case without a cause, with floors.
  - **As first measured, unread** (scratch, the facts of whole answers): map-based 0 of 36 cases
    the same (114 facts the same, 2,701 stated there only: all 33 of WHO's were refused here);
    template-based 2 of 4 the same (the other two the reference does not do); observation-based 0
    of 10, definition-based: the reference raised on all 3.
  - **After every difference was read**: map-based **34 of 36 the same, 2,630 facts**, and the two
    others one named cause — WHO's D13 map gives a Quantity to the NUMBER of a Quantity, which the
    reference engine writes (`doseQuantity.value.value`) and fml refuses at the rule. Four things
    were fml's (its CLAUDE.md, "Published maps"). Template-based: the same 91 facts on the two
    cases CSIRO's library does; a whole-Bundle template it does not do. cqf-fhir-cr is a weak
    reference here: it raises on 6 of its 13 cases (every definition-based form as the guide now
    writes one; a decimal under a coded group), and where it answers it extracts every coded item
    whatever the form marks — 236 facts the same, 24 here only and 449 there only, each under one
    of seven classes that names what it does and what the guide says (`reference/README.md`, "For
    extraction"). One thing read there was this toolkit's: a definition path naming a choice by
    its bare name (`Observation.effective`, the guide's own example) was "no element".
  Method notes: (1) a comparison of whole fact lists cannot say WHICH resource a fact is of: 325
  of the 449 facts cqf-fhir-cr alone states are Observations the form does not mark, seen only
  once answers were paired resource by resource; (2) a new list for `current-sd-packages` at every
  call rebuilds the definitions' context (it is kept by the list's identity): 8 s a case until
  one list a guide was kept; (3) an empty environment variable is not an unset one
  (`FML_INTERVERSION=` made two fml tests fail on `directory-exists?` of "").

- **Behaviour: `$apply` over 538 cases, beside the reference engine and CPG's own examples**
  (2026-12-13; phase G; the fhir repository's CLAUDE.md, "Behaviour: `ActivityDefinition/$apply` and
  `PlanDefinition/$apply`"). In `ecosystem/`:
  - `apply.rkt`: a Case is a definition, a subject and the guide whose package is the data. Every
    ActivityDefinition and PlanDefinition of CPG, CDC's opioid guide and WHO's immunization guide,
    with every patient of its guide (two drawn by SHA-1 where there are more than five), and CPG's
    63 worked examples (requests it publishes as made from a definition). `ask` keeps the reference
    engine's answers (`truth/apply.jsonl.gz`: a plan as a CarePlan and as a Bundle; committed
    BEFORE the operations existed: 80b0228). `applied-here` runs this toolkit's operation over the
    guide's package as the data source. An answer is read into PARTS (a resource's facts; ids left
    out, a reference to a resource of the answer written by the type it names, a resource's
    extensions by url). `report`, `unclassed`, `worked`. A Comparison's outcome is `answered` or
    `undecided-there|-here|-both`: an applicability condition one side could not ask, so the two
    answers are of different actions and are not set beside each other.
  - `facts.rkt`: what the fact comparisons share (`lines`, `minus`, `shared`, `paired`,
    `current-mask`), moved out of `forms-extract.rkt`.
  - `apply-test.rkt` (5 cases, about four minutes). From FHIR's steps and the guide's own words:
    CPG's administer-medication Library says which scenario proposes — scenario 1 gives a Task (a
    draft, an option, for the patient, linked to its definition), 2, 4, 5 and 6 give none, 7 fails
    in its Library and the answer says so; a plan's goals, in both shapes; a prohibition kept on a
    Task; WHO's dynamic values computed in the plan's Library. Beside the reference: 170 activity
    cases and 324 plan cases answered on both sides in each shape, 40 undecided there, 4 on both
    sides, none here alone; floors of facts the same (1,453; 8,512; 7,610); no fact under no
    class; every class used. Beside the worked examples: 63 answered, 456 facts the same, six
    classes.
  - **As first measured, unread** (whole answers, ids and all, the undecided cases too): no case
    the same; 19,225 facts the same, 3,636 only here, 14,253 only there.
  - Five things read there were this toolkit's (the fhir repository's notes list them): the two
    that mattered beyond `$apply` are that an in-memory data source did not give a patient their
    Tasks, and that a CQL run-time error escaped the Expression seam.
  Method notes: (1) the reference "answered" all 538 cases, and for 40 of them its answer is an
  action list with every condition unknown — look at the MESSAGES inside an answer before
  comparing its facts; (2) scenario 3 of CPG's example holds a Task `in-progress` where its
  Library's comment says "rejected proposal": a guide's comment is checked against its data before
  it is asserted; (3) the worked examples are requests at a LATER moment (completed, with inputs
  and outputs), so they are held element by element as what an author means, not as an engine's
  answer; (4) hl7.org serves CPG's pages (`/fhir/uv/cpg/STU2/…`), but the page that would say how
  a `product` becomes a ServiceRequest's code was not found: left to the owner.

- **Events and decision support: CDS Hooks over CDC's rules** (2026-12-13; phase H, first part;
  the fhir repository's CLAUDE.md, "Decision support: CDS Hooks"). In `ecosystem/`:
  - `truth/hooks/cdc/` (SOURCE.txt): from the guide's SOURCE repository (cqframework/opioid-cds-r4
    at a named commit, CC0; cloned read-only through the git proxy), its 67 CDS Hooks requests, 55
    expected responses and the 13 tables of its pages that pair them with a description. Committed
    (621f269) before a hook was served.
  - `hooks.rkt`: a Case is a ROW of one of those tables (38: order-sign 26, patient-view 8,
    order-select 4; the page is one plan's; 36 with an expected response — 19 no card, 17 one —
    and two whose response file is empty). `called-here` calls this toolkit's service
    (`fhir/reasoning/hooks` `hook-call`) with the request, the published package as what the service
    holds, ON THE DAY the request's data says it is as of (the guide's `dataDateRoller` extension:
    2023-05-01; its authors roll their test data's dates forward). `results`, `report`, `causes`.
  - `hooks-test.rkt` (two minutes): every one of CDC's 38 requests is a request by the
    specification's generated tables; discovery is 13 services (order-sign 9, patient-view 3,
    order-select 1), each with prefetch templates; every case is answered but one whose patient
    nobody holds (412). **The decision, a card or none: 22 of 36 as first measured, unread** (10
    expected cards missing, 4 cards unexpected); 23 once evaluated on the data's day; 24 after one
    defect of the CQL engine was fixed (a dose written `doseQuantity` read as null: cql's CLAUDE.md).
    The 12 others were each read and have one of four causes, whose evidence the test checks
    against the published material: 7 `record-not-in-request` (31 of the 38 requests bring only
    the Patient; the prescriptions, diagnoses and care plans their descriptions name were on the
    authors' test server and are in no package), 2 `request-not-as-described` (a 30-day
    prescription where the page says 6 days; an order for another product than the page names), 2
    `expected-of-earlier-rules` (excluded for a dose under 50 MME or for naloxone, which the
    published Library does not ask), 1 `response-contradicts-its-description`.
  - **No card's words are compared, and that is the finding about the oracle**: none of the 17
    expected summaries occurs anywhere in the published plans or their Libraries' CQL
    (`summaries-published`: 0 of 17). The responses were recorded from the rules as written for
    the 2016 guideline and never made again when the rules were rewritten for 2022.
  Method notes: (1) a public repository outside the session's scope is read by `add_repo` (read)
  and one shallow clone, per its instructions; (2) cds-hooks.org and cds-hooks.hl7.org are refused
  by the proxy: the specification is the repository cds-hooks/docs; (3) ask a test corpus what DAY
  it is as of before believing a date-dependent difference; (4) `guide-resources` answers (file .
  resource) pairs; (5) the reference engine's jar holds no CDS Hooks classes (they are HAPI's).

- **Events: notifications and triggers, held to published content** (2026-12-13; phase H, second
  part; the fhir repository's CLAUDE.md, "Events: a store that notifies, triggers, and the loop").
  In `ecosystem/`:
  - `subscriptions.rkt`: the Subscriptions R5 Backport package (fhir-spec's `inputs/`).
    `published-notifications` (its seven R4 notification Bundles), `published-subscriptions` (its
    three example Subscriptions), `built-for` (the scenario read off a published Bundle — its
    Subscription's payload content, the kind, the events with their focus and additional context,
    the counts — given to the foundation's `notification`), `compared` (published and built as
    facts, `facts.rkt`). `subscriptions-test.rkt`: all seven the same facts, none differing (24,
    22, 37, 19, 19, 26, 50); **as first measured six of seven** (147 facts), the seventh lacking
    the additional context a multi-resource notification sends (13 facts there only); what is
    built, and the seven as published, are valid against the guide's notification and status
    profiles by this toolkit's validator; the three Subscriptions' filters, payload content,
    heartbeat, timeout and max count are read by the generated extension definitions. The
    package's seven R4B Bundles are not held (R4B's SubscriptionStatus resource).
  - `triggers-test.rkt`: every trigger of CDC's and CPG's plans read by
    `fhir/reasoning/triggers` — CDC 15 named events (order-sign, order-select, patient-view: each
    a hook the generated CDS Hooks tables define), CPG 9 periodic, each `once a day` and so
    decided by `due?` (never 'unknown).
  No third party runs either here (no implementation of the backport at hand), so the truth is
  the guide's own examples: an example is held to its own profile first (all seven are valid),
  then reproduced.

- **Subscriptions and rules from published constructs** (2026-12-13; the fhir repository's
  CLAUDE.md, "Spec driven, all of it"). Nothing here changed: `ecosystem/subscriptions.rkt` reads
  the foundation's notification module, whose codes are now the backport guide's generated code
  sets (the seven published notification Bundles still reproduce fact for fact); a server's
  topics are R5 SubscriptionTopic resources (fhir-server's tests hold R5's two published
  examples). What this repository owes next is phase J's measurement — experiment I with the arm
  "guide only" — which no longer waits on a decision: a guide can state a rule across records
  (`targetConstraint`) and an operation of its own (`cqf-library`). Protocol entry first.
  Method: this repository's build installs the fhir repository's packages from nothing, so the
  commit of this note failed on CI for a fault that was the foundation's (two of its packages
  held a test of one module path; fixed there, with a test). A red build here is read from its
  install step first.

- **Four published guides served whole** (2026-12-13; phase I; the fhir repository's CLAUDE.md, "A
  published guide served whole"). In `ecosystem/`:
  - `served.rkt`: `serve-guide name` gives a guide to `make-ig-server` as the capability "held"
    (read from what the guide holds) over a temporary store and loads every resource;
    `calls s kind` asks every definition of a kind through the server's HTTP layer (`answer`, no
    socket) for the guide's first two patients — `populate`, `extract`, `plan`, `activity`,
    `measure`, `evaluate` —; `cause`/`causes` class what is not answered 200, `listed-causes`
    what did not validate; `in-process` is the same operation applied in this process over the
    same resources in memory (Bundles left out: an in-memory source unpacks them, a server does
    not), `differences`/`verdict`/`law` set the two side by side as facts (ids, times and urns
    masked). `racket ecosystem/served.rkt <guide> [--law] [kind …]` prints a guide's walk: the
    numbers of the write-ups come from it.
  - `served-test.rkt` (28 checks, about 100 s; a guide not fetched is skipped): for WHO's
    immunization guide, CDC's opioid rules, CPG and SDC, the resources stored (748, 131, 572,
    201) and listed (47, 1, 2, 0), the calls answered of those asked for each kind, each refusal
    under a cause the test names, and the law — 653 + 44 + 213 + 43 answers the same as in
    process, 7 refused both ways, 1 differing (SDC's `demographics` form: a query's refusal).
  What the first walk measured, before anything was fixed: WHO's 655 calls all answered but
  took 580 s (a request re-read every Library); after, the walk with the law takes 32 s. And
  the law's first run: 10 of 11 sampled extractions differed (the wire dropped what the
  server's types lack); CPG and SDC then showed six differences, four of them the REFERENCE's
  (it unpacked example Bundles), one a real refusal fixed in the foundation (`$extract` and a
  contained form), one named.
  Method notes: (1) `law4`-style whole runs go detached, a guide a process (one FHIR release to
  a process is no limit here: all four are R4); (2) a cause is cut to 90 characters before it is
  matched — write a test's pattern against the cut text; (3) HL7's validator, asked with
  `JAVA_TOOL_OPTIONS=` and its own package cache, labels 15 WHO files in about two minutes.


- **`.sql` table files are `CREATE VIEW`s now** (2026-12-13; the fhir repository's CLAUDE.md, "The
  agent workspace's `.sql` files are SQL on FHIR's"). A workspace `.sql` file is read as the SQL
  on FHIR guide's: `CREATE VIEW name AS SELECT …` is a table, a `SELECT` alone a query (run, never
  a table). Every file a run still reads was prefixed `CREATE VIEW <stem> AS` — the population
  SQL arm (`value-experiment/population/arms/sql/prepared/`) and the recorded FHIR-AgentBench table
  workspaces (`agent-bench/results/2026-11-16-tables/`, `…-17-tables/`); the setup agents' prompt
  says so. The tuners' iteration directories are records and were left as written. Their rows are
  the same SQL: a workspace made from them computes its kept `.sql` tables again once.

- **FHIR from Python, third pass** (2026-12-13; `compare/python/RESULTS-3.md`, `results/2026-12-13/`):
  the same measures after the compiler work. Validation on the two guides of pass 2: 1,814 of
  1,815 (pass 2: 1,780), a location at the change 926 of 978; validation 27–37% faster, a view
  over loaded data 58%. `compare.rkt`'s `claimed` now keeps a case's own `meta.profile` (it
  dropped them, as `profile-cases.rkt` once did: five CH Core cases were the harness's). fhircraft
  needs `jinja2` installed beside it, or `speed.py` leaves it out.

- **The CQL engine beside the other open-source CQL engines** (2026-12-13; `compare/cql-engines/`:
  README.md the method, committed first in 0491744; RESULTS.md; `results/2026-12-13/`).
  - What runs:
    - `compare.rkt` asks cql (`measure-results` a case, twice) and cqf-fhir-cr (the reference
      bridge, a JVM a measure).
    - `run-js.sh` / `js/run_cqljs.js` run cql-execution 3.3.2 with cql-exec-fhir 2.2.0, given
      the published ELM. They only print; the criteria values become populations in Racket by
      cql/scoring.
    - `run-all.sh` adds B (`../fhir4ds/` at 200 copies, and cql-execution at 200).
    - `attribution.rkt` and `run-attribution.sh` time cql under each evaluator setting.
  - The 71 eCQMs, 3,509 cases:
    - right: cql 3,378, cqf-fhir-cr 2,528, cql-execution 3,375;
    - warm median per case: 0.8, 8.6 and 70.6 ms.
  - Breast at 11,600 patients: cql 1.96 s on one thread, fhir4ds 4.5 s on four cores,
    cql-execution 766 s.
  - Attribution: the walker with everything off 2.87 ms, compiled to closures 0.79.
  - Found first: a per-subject measure call took 55 ms in cql. Fixed there (cql a8e41d3).
  - The reference bridge's answers carry `callUs` (`timing`).
  - Method notes:
    - fhir4ds is installed into /dev/shm (`python3 -m venv`).
    - cql-execution's own patient source needs a case as a Bundle. Its stderr "Failed to locate
      element" lines are warnings.
    - MADiE's engine (fqm-execution) is built on cql-execution, which is why it agrees with
      MADiE on the seconds-and-milliseconds cases. cql-execution reads seconds and milliseconds
      as one decimal in a duration and as two precisions in a comparison (its `durationBetween`
      and `sameOrAfter`): the 75 cases are durations (PCMaternal's `difference in days`).
  - **After: the specification's rule is cql's default** (2026-12-14, cql's notes): cql right on
    3,452 cases (60 measures); RESULTS.md, "After".

- **I again: the guide only** (2026-12-14; PROTOCOL.md, "I again, the guide only" and the three
  entries after it; RESULTS.md, the section of that name; `results/2026-12-14-guide-only/`). Arm O
  (`ig-driven/tasks.rkt`, `ig-driven.rkt`): the service is the generated server over `guide/` and
  nothing else (the scorer writes the given `./serve` again before scoring); arm G Python by hand;
  two unseen use cases (`immunisation`, `labresults`; `carehome` and `wardobs` stay unseen), three
  lineages, `sonnet`. Found before the author started, the owner's decision to run as it stands:
  `targetConstraint` holds only a record that NAMES its definition, stands on no profile and sees
  no version before, so of seven rules across records a guide can state one each ("refers to a
  patient held"); `tasks/<slot>/stateable.json` classes them, committed before any session. Result:
  O 85.1%, G 96.6% (−11.5, −14.9 to −8.1); on what a guide can state −0.4 (−3.5 to +2.8); the rules
  out of reach 41.5% against 100%; O's input tokens 4.3 times G's. Every O miss read: 279 such a
  rule, 87 a later step showing its record, 6 a rule over the version before; none the generated
  server's. G's: two lineages' own paging bug. **A first run was discarded**
  (`results/2026-12-14-guide-only-discarded/`): the sessions' commands were a prefix list, Claude
  Code 2.1 refuses any compound or heredoc command outside it, and the guide-only developers lost
  5.6 commands a session (G 1.0) — then reported the edits as made (every O lineage's v2 guide was
  its v1 guide). Sessions now get every command, the audit judges after (`allowed`), and
  `run-agent.rkt` `session-refusals` counts what a runtime refused into each record (`refused`),
  printed by arm in the report: look at it before reading any score. Lesson: an agent's own account
  of what it did is no evidence; diff what it left.

- **I again with one model** (2026-12-15; PROTOCOL.md entry of that name, stated first; RESULTS.md;
  `results/2026-12-15-one-model/`). G (Python by hand) and B (the guide and `raco fhir-server build`,
  now in three passes: tests, code, review), both developers `opus`, three lineages each per use
  case: both right on all 2,493 held-out steps of all 36 stages; B at 3.9 times G's dollars and 7.5
  times its input tokens. B's earlier +3.4 points was the model's. The build's passes as used: one
  test disputed and corrected, none put back, no decline (so no review). On a complete brief judged
  by its own scenarios the harness adds nothing a good model lacks; what it is for (a published
  guide's unstated obligations, version changes, trust in what the agent wrote) this experiment does
  not test. The audit's url rule flags a made-up identifier system in a developer's test record:
  read a flag before counting it.

- **A guide's site held to the official IG Publisher** (2026-12-17/18; `ig-site/`; the fhir
  repository's `docs/ig-publisher-plan.md` and its CLAUDE.md, "A guide's web site, built here").
  The oracle is one official run of IPS 2.0.1 (IG Publisher 3.0.11; its `temp/pages` and
  `output/`, not vendored: `baseline/` says how it was made and what it measured). Each harness
  takes the run's directory and reads the guide through `fhir/site/project`, so what is compared
  is what `raco fhir-site build` builds:
  - `data-compare.rkt` (`_data/*.json`: 13 files the same), `stubs-compare.rkt` (1,316 page
    stubs the same), `fragments-compare.rkt` (a census by kind, in a normal form; it gives the
    build a run-wide tree-image table, as the publisher keeps one), `jekyll-compare.rkt` (the
    official `temp/pages` rendered here against the official output), `snapshot-compare.rkt`,
    `profile-tables-compare.rkt`.
  - `xlsx-compare.rkt <official output> <our site> [n]`: the spreadsheets, workbook by workbook
    (sheets, every cell, hidden rows and columns, styles, defined names); column widths reported
    apart (POI's come from the publisher machine's font metrics, ours from Calibri's).
  - `incremental-law.rkt <run> <scratch> [edit …]`: THE LAW of an incremental build — for each
    of fifteen edits the site built again is, file for file, the site built from nothing, and
    with the edit undone the first site. It copies the run's resources beside links to the rest.
  Method notes: after a struct of `fhir/site/project` or `build` changes, `raco make
  ig-site/*.rkt` first; a law run's timings mean nothing while fhir-site's sources are being
  edited (the engine's own files are part of a build's stamp: everything is made again); start a
  whole law run detached (it takes about a minute an edit).
