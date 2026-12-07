# A guide written new, and the language derived from it

`guide/` is a small implementation guide in FHIR Shorthand: blood pressure measured at home
(two profiles, an extension, a value set). Nothing else in this folder was written for it by
hand: the language `diary.rkt` is in, and the data model `Diary.cql` uses, are derived from it.

```sh
raco fhir language guide                 # the guide's words
raco fhir language guide home-reading    # what a reading may say, and a form to start from
racket diary.rkt                         # five resources, as FHIR JSON
raco make diary.rkt                      # builds it: a mistake is an error at its line
raco test guide-language-test.rkt        # the guide changed three ways breaks diary.rkt at its line each time
```

`diary.rkt` begins `#lang fhir/ig guide`. `diary-patient`, `home-reading`, `clinicNumber`,
`systolic`, `diastolic`, `pulse` and `arm` are the guide's own names; the codes, units, category
and status the guide fixes are in the resources and not in the file.

`fsh-examples/readings.fsh` writes the first entries in FHIR Shorthand, for comparison (`raco fsh
check fsh-examples --context guide`): an Instance says the same few values, and the compiler
fills what the guide fixes.

`Diary.cql` reads the same data in the same words (`[HomeReading] R where (R.systolic.value as
Quantity) > 130 'mm[Hg]'`), over the CQL data model derived from the guide:

```sh
raco fsh guide --pack homebp.tgz
racket -l- cql/model/guide-package homebp.tgz HomeBP models/homebp-0.1.0.rktd
CQL_MODEL_PATH=models raco cql Diary.cql --data data     # data/: the resources diary.rkt prints, one file each
```

What was measured about this, over published guides, is in `value-experiment/RESULTS.md`, "G".
