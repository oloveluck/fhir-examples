#!/bin/bash
# inferno.sh: SMART STU2.2 group 3 (Backend Services), then US Core v8 group 4 with a system/*.rs token
set -u
S=$SCRATCH; D=$S/smart-u; PORT=8093
cd $S/inferno/us-core-test-kit
export FHIR_RESOURCE_VALIDATOR_URL=http://localhost:3501 ASYNC_JOBS=false
eval "export $(grep '^FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS=' .env.production)"
B='{"auth_type":"backend_services","use_discovery":"true","client_id":"inferno","requested_scopes":"system/*.rs","encryption_algorithm":"ES384"}'
bundle exec inferno execute --suite smart_stu2_2 --groups 3 --inputs url:http://localhost:$PORT "backend_services_smart_auth_info:$B" --outputter json > $D/smart.json 2> $D/smart.err
bundle exec inferno execute --suite smart_stu2_2 --groups 3 --inputs url:http://localhost:$PORT "backend_services_smart_auth_info:$B" --outputter plain 2>/dev/null | grep -v "^D, \|^I, " > $D/smart.txt
T=$(cd $D && racket token.rkt $PORT | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
A="{\"auth_type\":\"backend_services\",\"token_url\":\"http://localhost:$PORT/token\",\"client_id\":\"inferno\",\"requested_scopes\":\"system/*.rs\",\"encryption_algorithm\":\"ES384\",\"access_token\":\"$T\",\"issue_time\":\"$NOW\",\"expires_in\":300}"
I=(--suite us_core_v800 --suite-options smart_app_launch_version:smart_app_launch_2 --groups 4 --inputs url:http://localhost:$PORT patient_ids:85,355 "smart_auth_info:$A")
bundle exec inferno execute "${I[@]}" --outputter json > $D/uscore.json 2> $D/uscore.err
echo done > $D/inferno.done
