# A guide written new, and the language derived from it

`guide/` is a small implementation guide in FHIR Shorthand: blood pressure measured at home
(two profiles, an extension, a value set). The language `diary.rkt` is written in, and the data model
`Diary.cql` uses, are derived from it. Run these from this folder; the `racket` and `raco` commands need
[the source install](https://oloveluck.github.io/fhir/#(part._source)):

```sh
fhir language guide                      # the guide's words
fhir language guide home-reading         # what a reading may say, and a form to start from
racket diary.rkt                         # five resources, as FHIR JSON
raco make diary.rkt                      # builds it: a mistake is an error at its line
raco test guide-language-test.rkt        # the guide changed three ways breaks diary.rkt at its line each time
```

`diary.rkt` begins `#lang fhir/ig guide`. `diary-patient`, `home-reading`, `clinicNumber`,
`systolic`, `diastolic`, `pulse` and `arm` are the guide's own names; the codes, units, category
and status the guide fixes are in the resources and not in the file.

`fsh-examples/readings.fsh` writes the first entries in FHIR Shorthand, for comparison (`fsh
check fsh-examples --context guide`): an Instance says the same few values, and the compiler
fills what the guide fixes.

`Diary.cql` reads the same data in the same words (`[HomeReading] R where (R.systolic.value as
Quantity) > 130 'mm[Hg]'`), over the CQL data model derived from the guide:

```sh
fsh guide --pack homebp.tgz
mkdir -p models
racket -l- cql/model/guide-package homebp.tgz HomeBP models/homebp-0.1.0.rktd
racket diary.rkt | jq -s '{resourceType: "Bundle", type: "collection", entry: map({resource: .})}' > data.json
CQL_MODEL_PATH=models cql Diary.cql --data data.json
```

```
Clinic Number: C-1042
Readings: {@2026-01-05T07:30:00+01:00, @2026-01-05T19:00:00+01:00, @2026-01-06T19:00:00+01:00, @2026-01-07T19:00:00+01:00}
High Readings: {@2026-01-05T19:00:00+01:00}
Arms Used: {left}
```

What was measured about this, over published guides, is in `value-experiment/RESULTS.md`, "G".
