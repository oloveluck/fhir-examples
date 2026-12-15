#!/bin/bash
# judge.sh DIR PORT : the arm in DIR served on PORT (arms.rkt serve), the reference data loaded, Inferno's
# group 4 run, scored; results in DIR/judge/
set -u
DIR=$1; PORT=$2; J=$DIR/judge; mkdir -p $J
US=/home/user/fhir-examples/value-experiment/us-core
export FHIR_CACHE_DIR=$SCRATCH/cache-empty
setsid racket $US/arms.rkt serve $DIR $PORT > $J/serve.log 2>&1 &
SP=$!
for i in $(seq 1 600); do curl -s -o /dev/null http://localhost:$PORT/metadata && break; sleep 2; done
racket $US/us-core.rkt load $PORT > $J/load.txt 2>&1
$SCRATCH/inferno/run-api.sh http://localhost:$PORT $J/inferno
racket $US/us-core.rkt score $J/inferno.json > $J/score.txt 2>&1
kill -- -$SP 2>/dev/null; pkill -f "port $PORT" 2>/dev/null; pkill -f "serve $PORT\$" 2>/dev/null
echo done > $J/done
