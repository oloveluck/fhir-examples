#!/bin/bash
# run-api.sh URL OUT: Inferno's US Core v8.0.0 FHIR API group (4) against URL; JSON results to OUT.json, console to OUT.txt
cd $SCRATCH/inferno/us-core-test-kit
export FHIR_RESOURCE_VALIDATOR_URL=http://localhost:3501 ASYNC_JOBS=false
# the kit's own setting (.env.production): the code system versions the validator expands with
eval "export $(grep '^FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS=' .env.production)"
I=(--suite us_core_v800 --suite-options smart_app_launch_version:smart_app_launch_2 --groups 4 --inputs url:$1 patient_ids:85,355 'smart_auth_info:{"access_token":"SAMPLE_TOKEN"}')
bundle exec inferno execute "${I[@]}" --outputter json > $2.json 2> $2.err
bundle exec inferno execute "${I[@]}" --outputter plain 2>/dev/null | grep -v "^D, \|^I, " > $2.txt
echo done > $2.done
