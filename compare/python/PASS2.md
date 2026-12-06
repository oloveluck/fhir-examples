# FHIR from Python, second pass (method)

Written on 2026-12-06, after the first pass (README.md, RESULTS.md) and before any run below is
scored. The first pass asked what is right and how long it takes. It left four things a reader
choosing a library, or the owner describing this one, could not rest a claim on. This pass is
those four, and a survey of who else there is.

Nothing below was run for a verdict before this file was committed. What was done first: the
libraries were installed again at their newest versions, the guides of measure 2 were fetched and
their profiles COUNTED (how many examples claim each, to choose guides that give cases at all),
and the standalone build of measure 4 was started. No library, this toolkit included, has been
asked anything about the new guides.

## 1. The newest versions

The first pass ran fhirpathpy 2.2.4 because it was installed; 3.0.2 was released on 2026-12-04.
Everything is run at what `pip install` gives today: fhirpathpy 3.0.2, fhir.resources 8.4.0,
fhircraft 0.10.0, fhir4ds-v2 0.0.27, pyfhircheck 0.2.0. The first pass's FHIRPath measure is run
again for every engine, and its speed table (`speed.py`). A number that moves replaces the first
pass's in what is said afterwards; both are kept.

## 2. Validation on guides nobody here has read

The first pass's validation numbers for this toolkit were not held out: its validator had been
set beside HL7's on those very cases and fixed. This measure is one where it has not.

- **Guides**: QI-Core 6.0.0 (`hl7.fhir.us.qicore`) and CH Core 6.0.0 (`ch.fhir.ig.ch-core`), from
  packages.fhir.org with what they depend on. (As first committed this said QI-Core 7.0.2. HL7's
  validator could not load it: it depends on `us.nlm.vsac` 0.18.0, which only packages2.fhir.org
  holds, a host this session cannot reach. Changed to 6.0.0, whose dependencies are all on
  packages.fhir.org, before HL7's validator had judged a case of either version and before any
  library was asked anything.) Neither has been a gate, a corpus or an experiment
  of this toolkit's validator; no example of either has been validated by it. (Rejected for
  having no profile that two published examples claim: CA Baseline 1.2.0, PDex 2.2.0, the EU
  laboratory guide 2.1.0. Left for another time: BE Core, FR Core, CARIN BB 2.2.0, PAS.)
- **Profiles**: every profile of a resource that at least two of the guide's published examples
  claim (`profile-cases.rkt`'s set `all`: its earlier sets were slices of the same ranking).
- **Cases**: each such example as published, and the single changes to it the case module has
  always made (an element removed, a code or its system replaced, a list's first entry doubled,
  a value replaced by text that is none, an element the type lacks added; six of each kind, by
  the seeded draw).
- **Truth**: HL7's Java validator (validator_cli 7.0.9, downloaded today), `-tx n/a`, each case
  held to its profile, as `profile-cases.rkt label` has always run it. Its verdicts are committed
  under `truth/qicore/` and `truth/chcore/` BEFORE any library is asked.
- **Asked once**: agentfhir (this toolkit at fhir `dc02178`, the commit the first pass ended at),
  pyfhircheck, fhircraft, fhir.resources, through `bridges/validate_bridge.py` as before. The
  number reported for this toolkit is that first run's, whatever it is. Its disagreements are
  not read before the number is written down; reading and fixing them is later work and will be
  said as after the fact.
- **Reported**: agreement with HL7's verdicts; invalid cases passed; valid cases refused; cases
  with no verdict; by kind of change.

Every library is given the same packages: the guide and everything it declares, as fetched.

## 3. Where the error is

A validator that refuses a resource is useful in proportion to what it says. Each changed case
was made by ONE change at a known place in the JSON (`profile-cases.rkt`: the change's path), so
whether a library's report points there is decided mechanically, with no judgement of wording.

- Over the cases of measure 2 that HL7's validator refuses and that are changed copies.
- A library **points at the change** when it refuses the case and one of its errors carries a
  location that agrees with the change's path: both read as their element names in order (list
  indexes dropped, a choice element's name matched with or without its type's suffix, a leading
  resource type dropped), one a prefix of the other, and the location no more than two elements
  short of the change. A location that is only the resource says nothing and does not count.
- It **names the element** when it does not point but some error's text holds the changed
  element's name as a word.
- Reported for each library: of the invalid cases, refused; pointed at; named; and the same
  three for HL7's validator's own report (the OperationOutcomes its labelling run wrote), which
  is the bar.
- The bridge prints each error's location and message as the library gives them
  (`{"valid": false, "errors": [{"at": …, "says": …}]}`); `compare.rkt locate` decides.

## 4. Installed like any Python package

agentfhir has so far been asked through `raco fhir-api`, on a machine with Racket. What a Python
user gets is the wheel. So: the standalone executable is built (`build-tools.sh dist fhir-api`),
the wheel made from it (`clients/python/build_wheel.py`), and installed into a new environment
on a PATH with no Racket. Reported: the wheel's size and what it puts on disk; the time `pip
install` takes; a new process to its first answer; and the first pass's FHIRPath measure run
through the INSTALLED package (it must give the same count). The package is not on PyPI; that is
said wherever the wheel is.

## 5. Who else there is

Not a measurement: a survey, made today from PyPI, GitHub and each project's own pages, of what
a Python user would find — downloads, stars, last release, licence, what each says it does, and
the conformance numbers each publishes about itself. A claim another project makes about itself
is quoted as its claim; where this comparison measured the same thing, both are given.

## What this still cannot say

- One machine, one run, today's versions.
- Two guides. HL7's validator offline does not check codes of external systems; neither can
  anyone here.
- Measure 3's rule rewards a location; a library whose message is right and has no location is
  counted under "names", not "points".
- Nothing here measures an agent using any of these. The owner's own experiments on that are
  `../../value-experiment/RESULTS.md`, and they are not all in this toolkit's favour.

`RESULTS-2.md` has what the runs printed; `POSITIONING.md` what follows from both passes for how
the package is described.
