#!/bin/sh
# attribution.rkt under each evaluator setting, one process each, one after the other.
#   sh run-attribution.sh > OUT/attribution.txt
here="$(cd "$(dirname "$0")" && pwd)"
off=NATIVES,CODE_INDEX,DISPATCH_CACHE,PROPERTY_CACHE,QUERY_LOOP,CALL_SITE_CACHE
echo "| cql, as | right | warm per case, median | all cases, warm |"
echo "|---|---|---|---|"
CQL_ELM_EVALUATOR=tree CQL_EXPERIMENT_OFF=$off racket "$here/attribution.rkt" "an ELM interpreter"
CQL_ELM_EVALUATOR=tree racket "$here/attribution.rkt" "the walker, with natives and indexes"
CQL_ELM_EVALUATOR=compiled racket "$here/attribution.rkt" "compiled to closures"
CQL_EXPERIMENT_OFF=NATIVES racket "$here/attribution.rkt" "the default, FHIRHelpers interpreted"
racket "$here/attribution.rkt" "the default (walked, then compiled through the Core IR)"
