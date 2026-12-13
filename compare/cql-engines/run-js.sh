#!/bin/sh
# cql-execution over every measure of the eCQM content: one file a measure, OUT/js/<measure>.jsonl.
#   sh run-js.sh OUT [measure …]
set -e
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"; shift
input="$here/../../ecosystem/content/ecqm-content-qicore-2024/input"
mkdir -p "$out/js"
measures="$*"
[ -n "$measures" ] || measures="$(ls "$input/resources/measure" | sed 's/[.]json$//')"
for m in $measures; do
  node "$here/js/run_cqljs.js" "$input" "$m" > "$out/js/$m.jsonl" 2> "$out/js/$m.err" || echo "$m: exit $?" >&2
done
