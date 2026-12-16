#!/bin/bash
# run.sh: US Core 8.0.0 served with SMART Backend Services (--auth), Inferno's reference data loaded,
# then Inferno's SMART STU2.2 group 3 (Backend Services) and US Core v8 group 4 with a system token.
set -u
S=$SCRATCH
D=$S/smart-u; I=$S/inferno; US=/home/user/fhir-examples/value-experiment/us-core
export FHIR_CACHE_DIR=$S/cache-empty
IG=/home/user/fhir/fhir-spec/hl7.fhir.us.core-8.0.0.tgz
PORT=8093
cd $D
rm -f store.db*
# 1. load the data with no auth
setsid raco fhir-server serve-ig $IG --db store.db --port $PORT > serve-load.log 2>&1 &
for i in $(seq 1 600); do curl -s -o /dev/null http://localhost:$PORT/metadata && break; sleep 2; done
racket $US/us-core.rkt load $PORT > load.txt 2>&1
pkill -f "serve-ig.*--port $PORT"; sleep 3
# 2. serve with SMART
setsid raco fhir-server serve-ig $IG --db store.db --port $PORT --no-examples --auth $D/clients.json --log > serve.log 2>&1 &
for i in $(seq 1 600); do curl -s -o /dev/null http://localhost:$PORT/metadata && break; sleep 2; done
echo served > served
