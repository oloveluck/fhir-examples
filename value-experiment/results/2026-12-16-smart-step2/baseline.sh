#!/bin/bash
# baseline.sh: US Core v8 group 4 for patient 85 alone with a system/*.rs token (Backend Services),
# the comparison for the patient-app run (same server, same patient, no compartment)
set -u
S=$SCRATCH; D=$S/smart-u2; PORT=8094
cd $S/inferno/us-core-test-kit
export LANG=C.UTF-8 LC_ALL=C.UTF-8 FHIR_RESOURCE_VALIDATOR_URL=http://localhost:3501 ASYNC_JOBS=false
eval "export $(grep '^FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS=' .env.production)"
T=$(cd $D && racket token.rkt $PORT | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
A="{\"auth_type\":\"backend_services\",\"token_url\":\"http://localhost:$PORT/token\",\"client_id\":\"inferno\",\"requested_scopes\":\"system/*.rs\",\"encryption_algorithm\":\"ES384\",\"access_token\":\"$T\",\"issue_time\":\"$NOW\",\"expires_in\":300}"
I=(--suite us_core_v800 --suite-options smart_app_launch_version:smart_app_launch_2_2 --groups 4 --inputs url:http://localhost:$PORT patient_ids:85 "smart_auth_info:$A")
bundle exec inferno execute "${I[@]}" --outputter json > $D/baseline.json 2> $D/baseline.err
echo done > $D/baseline.done
