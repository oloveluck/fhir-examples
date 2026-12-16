#!/bin/bash
# all three Inferno runs against https://localhost:8443 (the TLS proxy in front of the server)
cd $SCRATCH/inferno/us-core-test-kit
export SSL_CERT_FILE=$SCRATCH/smart-u2/tls/bundle.pem CURL_CA_BUNDLE=$SCRATCH/smart-u2/tls/bundle.pem LANG=C.UTF-8 LC_ALL=C.UTF-8 FHIR_RESOURCE_VALIDATOR_URL=http://localhost:3501 ASYNC_JOBS=false
eval "export $(grep '^FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS=' .env.production)"
bundle exec inferno execute_script $SCRATCH/smart-u2/tls-standalone.yaml --allow-commands --inferno-base-url http://localhost:4567 > $SCRATCH/smart-u2/tls-standalone.log 2>&1
B='{"auth_type":"backend_services","use_discovery":"true","client_id":"inferno","requested_scopes":"system/*.rs","encryption_algorithm":"ES384"}'
bundle exec inferno execute --suite smart_stu2_2 --groups 3 --inputs url:https://localhost:8443 "backend_services_smart_auth_info:$B" --outputter json > $SCRATCH/smart-u2/tls-backend.json 2> $SCRATCH/smart-u2/tls-backend.err
bundle exec inferno execute_script $SCRATCH/smart-u2/tls-uscore.yaml --allow-commands --inferno-base-url http://localhost:4567 > $SCRATCH/smart-u2/tls-uscore.log 2>&1
echo done > $SCRATCH/smart-u2/tls.done
