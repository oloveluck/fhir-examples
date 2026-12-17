# The official IG Publisher, run here: the baseline

The fhir repository's `docs/ig-publisher-plan.md`, step 0. Recorded on 2026-12-17, before any of
this toolkit's site code exists. Every later step is compared with it.

## What was run

- **The guide**: IPS 2.0.1, from its full sources (github.com/HL7/fhir-ips at tag `2.0.1`: 123 FSH
  files, 26 pages, `sushi-config.yaml`, `ig.ini` with `template = hl7.fhir.template#current`).
- **The tool**: IG Publisher 3.0.11 (`publisher.jar`, 245 MB, from HL7's GitHub releases), on
  OpenJDK 21, with `-Xmx6g`.
- **What it needed installed besides itself**: Java; Node and SUSHI 3.21.1 (`npm install -g
  fsh-sushi`, for the FSH); Ruby and Jekyll 4.4.1 (`gem install jekyll`: 30 gems, for the pages);
  the template and every dependency package, downloaded into `~/.fhir/packages` (5.3 GB on this
  machine, shared with other tools).
- **What it reached over the network**: packages.fhir.org, build.fhir.org (the `#current`
  template), tx.fhir.org and ecosystem.hl7.org (terminology), terminology.hl7.org, fhir.github.io,
  hl7.org (the guide's publication history). A first run with four of those refused by this
  session's network took 350 s (`ips-run1.log` is the run after they were allowed); it also tries
  other guides' sites (profiles.ihe.net, hl7.eu, …), which stayed refused.
- **The machine**: the session's cloud container, 4 cores.

## Time

| | seconds |
|---|---|
| first build (`ips-run1.log`) | 212.6 |
| the same guide again, nothing changed (`ips-run2.log`) | 206.0 |

There is no incremental build: an unchanged guide takes as long as a changed one. Where the
second run's time went (the steps of 3 s or more; the rest is many small steps):

| step | s |
|---|---|
| SUSHI (FSH to resources) | 28.7 |
| connecting to the terminology servers, initialization | 9.3 |
| checking profiles and code systems | 12.0 |
| generating spreadsheets | 26.8 |
| generating summaries | 4.0 |
| rendering images' sources | 4.2 |
| Jekyll | 7.0 |
| checking the output HTML | 8.1 |
| the final zip | 7.2 |
| everything else in "generate" (fragments, narratives, validation) | ~100 |

## What it wrote

- `output/`: 411 MB, 3,849 files: 783 HTML pages, 481 PNG, 137 JSON, 120 XML, 118 Turtle, 72 CSV,
  70 XLSX, 29 Schematron, 12 zip, 5 package files (`ips-output-files.txt`: every file and its size).
- `temp/`: 1.1 GB, among it 17,850 HTML fragments (9,025 in each of two languages) that the pages
  include. A profile has 89 kinds of fragment, a value set 18, most other resources 11
  (`ips-fragment-kinds.json`).
- The QA report: 43 errors, 23 warnings, 64 hints (5,138 hints suppressed by the guide).

## This toolkit on the same sources, as it is today

Only the parts that exist (no pages, no fragments):

| | seconds |
|---|---|
| FSH to resources (`raco fsh ips/input/fsh -o …`, 117 files) | 1.6 |
| every example validated against its profiles (`raco fsh check`, 47 examples) | 2.1 |

Two things this run found here:
- **A defect, fixed** (fsh 288ed1c): a required choice given only by its extensions
  (`_performedDateTime` with a data-absent-reason) was taken for missing, and three of IPS's
  instances were refused; SUSHI counts it as present.
- **A second, fixed** (fsh, the commit after 288ed1c): the FSH project read every `.map` file
  under the folder as a mapping-language map, and the official tool's own output folders hold
  JavaScript source maps (`jquery-3.7.0.min.map`); a `.map` that is a JSON object is left out now,
  and the whole IPS folder compiles (117 resources).
- Known: IPS's three ActorDefinitions (an R5 resource in an R4 guide) are refused by this
  toolkit's validator; the official tool turns them into Basic resources.
