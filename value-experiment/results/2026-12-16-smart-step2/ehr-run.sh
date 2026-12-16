#!/bin/bash
cd $SCRATCH/inferno/us-core-test-kit
export SSL_CERT_FILE=$SCRATCH/smart-u2/tls/bundle.pem CURL_CA_BUNDLE=$SCRATCH/smart-u2/tls/bundle.pem LANG=C.UTF-8 LC_ALL=C.UTF-8 FHIR_RESOURCE_VALIDATOR_URL=http://localhost:8082 ASYNC_JOBS=false
eval "export $(grep '^FHIR_RESOURCE_VALIDATOR_EXPANSION_PARAMETERS=' .env.production)"
bundle exec inferno execute_script $1.yaml --allow-commands --inferno-base-url http://localhost:4567 > $1.log 2>&1
echo done > $1.done
