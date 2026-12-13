# FHIR from Python, third pass: after the compiler work (2026-12-13)

The same measures as [RESULTS-2.md](RESULTS-2.md), run again on one machine after a week of work on
the toolkit's engines (FHIRPath, validation, views and maps through a compiled form, tiers that
prepare only what earns it, the standalone layout). agentfhir at fhir `7e6658c`, from source over
`raco fhir-api`; the other libraries at the versions of the second pass (fhirpathpy 3.0.2,
fhir.resources 8.4.0, fhircraft 0.10.0, fhir4ds-v2 0.0.27, pyfhircheck 0.2.0), installed again.
The outputs are in `results/2026-12-13/`.

One change to the harness, made before this pass's numbers were kept: `compare.rkt`'s `claimed`
now keeps a case's own `meta.profile` beside the profile asked about, as HL7's validator was given
each file. It had replaced them, so CH Core's document cases were held to the asked profile
alone (`profile-cases.rkt` was corrected the same way on 2026-12-07; this copy was missed). Every
library was asked again under the change; it moved pyfhircheck by five cases and no other
library's count.

## Right answers

| Measure | agentfhir now | agentfhir, second pass | next best |
|---|---|---|---|
| FHIRPath, HL7's R4 suite (934) | 933 | 933 | fhir4ds 927 |
| SQL on FHIR views, the shared suite (144) | 144 | 144 | fhir4ds 144 |
| Validation, US Core first set (741) | 740 | 740 | fhir.resources 632 |
| Validation, US Core third set (1,118) | 1,112 | 1,112 | fhircraft 932 |
| Validation, QI-Core 6.0.0 (953, unread when first measured) | 952 | 952 | fhir.resources 817 |
| Validation, CH Core 6.0.0 (862, unread when first measured) | **862** | 828 | fhir.resources 632 |
| Classes from a profile, US Core examples (216) | 216 | 216 | fhircraft 197 |
| The mapping tutorial (37) | 37 | 37 | fhircraft 11 |

On the two guides of the second pass: **1,814 of 1,815 of HL7's validator's verdicts (99.9%)**,
where the second pass had 1,780 (98.1%): the 34 CH Core misses were five of the harness (above)
and 29 of the validator, fixed on 2026-12-07 (a resource inside a Bundle held to the profile the
Bundle names). fhir.resources 1,449, pyfhircheck 1,177, fhircraft 788.

**Where the error is** (of 978 invalid changed cases of the two guides, a location at the
changed element): agentfhir **926 (94.7%)**, second pass 905; fhir.resources 609, pyfhircheck
424, fhircraft 393. HL7's own validator: 814 in the second pass.

## Speed

`speed.py`, wall time a caller sees, the best of five runs, every library timed today but
fhircraft (its environment lacked `jinja2`; its library is unchanged, and RESULTS-2.md has its
times).

| Job | agentfhir now | second pass | others today |
|---|---|---|---|
| one FHIRPath expression of one Patient | 0.100 ms | 0.11 ms | fhirpathpy 0.013, fhir4ds 0.012 |
| the expression over 5,000 Patients | **44 ms** (one call) | 51 ms | fhirpathpy 68, fhir4ds 61 |
| one US Core blood pressure against its profile | **1.77 ms** | 2.43 ms | pyfhircheck 6.06; fhir.resources 0.18 (the base type only) |
| 1,000 of them | **1,357 ms** (one call) | 2,140 ms | — |
| a view of two columns over 5,000 Observations, sent in the call | **77 ms** | 120 ms | fhir4ds 2,427 |
| the same over data loaded once | **32 ms** first, then 5.67 | 76, then 7.00 | fhir4ds 129 |
| a new process to its first FHIRPath answer | 0.79 s | 0.78 s | fhirpathpy 0.07, fhir4ds 0.45 |

So the engine work shows where there is work to do: validation 27% to 37% faster, a view over
loaded data 58% faster the first time, FHIRPath over many resources 14%. What it cannot move is
the cost of crossing into the engine for one small question (0.1 ms, against a hundredth of that
for a library in the same process) and the start of a process.

## What changed in what can be said

POSITIONING.md's first claim gets stronger: on two guides nobody here had read when they were
first measured, agentfhir now gives HL7's validator's verdict on all but one of 1,815 cases, and
places the error at the changed element more often than HL7's validator does itself. Its
"before saying any of it loudly" list has two items done (resources inside a Bundle; start-up of
the standalone build, 2026-12-11). The rest stands, publishing first.

## Commands, as run

```sh
python3 -m venv --system-site-packages /dev/shm/pyenv
/dev/shm/pyenv/bin/pip install fhirpathpy==3.0.2 fhir.resources==8.4.0 fhircraft==0.10.0 fhir4ds-v2==0.0.27 pyfhircheck==0.2.0 jinja2
/dev/shm/pyenv/bin/pip install -e <fhir>/clients/python
P=/dev/shm/pyenv/bin/python
$P -I speed.py --guide <fhir>/fhir-spec/hl7.fhir.us.core.tgz --core <fhir>/fhir-spec/hl7.fhir.r4.core.tgz
racket <fhir>/clients/python/bench/fhirpath-suite.rkt --python $P --bridge bridges/fhirpath_bridge.py agentfhir --name agentfhir
racket compare.rkt views $P agentfhir 4.0.1
racket compare.rkt validation $P first agentfhir fhir.resources pyfhircheck fhircraft   # and third
FHIR_PACKAGE_PATH=../../ig-servers/packages PROFILE_GUIDE=…/ch.fhir.ig.ch-core-6.0.0.tgz PROFILE_TRUTH=truth/chcore \
  racket compare.rkt validation $P all agentfhir fhir.resources pyfhircheck fhircraft   # and QI-Core 6.0.0
racket compare.rkt models $P agentfhir
racket compare.rkt maps $P agentfhir
```
