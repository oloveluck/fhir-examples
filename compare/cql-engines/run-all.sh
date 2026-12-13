#!/bin/sh
# Every timed run of README.md, one after the other, nothing else running.
#   sh run-all.sh OUT FHIR4DS_PYTHON
# FHIR4DS_PYTHON: a Python with fhir4ds-v2[measures]==0.0.27 installed (../fhir4ds/README.md).
set -e
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"; py="$2"
cql="$(dirname "$(racket -e '(display (path->string (collection-file-path "compile.rkt" "cql")))')")"
vendor="$cql/tests/vendor/qicore-2024"
input="$here/../../ecosystem/content/ecqm-content-qicore-2024/input"
mkdir -p "$out"
# A: every case of the 71 measures
sh "$here/run-js.sh" "$out"
racket "$here/compare.rkt" "$out" > "$out/compare.txt"
# B: at scale, the four measures fhir4ds compiles or was asked about
"$py" -I "$here/../fhir4ds/run_fhir4ds.py" "$vendor" cases > "$out/fhir4ds-cases.json"
"$py" -I "$here/../fhir4ds/run_fhir4ds.py" "$vendor" scale 200 > "$out/fhir4ds-scale-200.json"
racket "$here/../fhir4ds/compare.rkt" "$vendor" "$out" 200 > "$out/compare-200.txt"
for m in BreastCancerScreeningFHIR CervicalCancerScreeningFHIR ControllingHighBloodPressureFHIR \
         DiabetesGlycemicStatusAssessmentGreaterThan9PercentFHIR; do
  node "$here/js/run_cqljs.js" "$input" "$m" 200 > "$out/js-scale-$m.json" 2> /dev/null
done
