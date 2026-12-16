#!/bin/bash
# Inferno's Bulk Data v2.0.0 suite against https://localhost:8443 (the TLS proxy in front of the server)
# usage: run.sh <name>   -> <name>.json, <name>.err, <name>.done
cd $SCRATCH/inferno/bulk-data-test-kit
export SSL_CERT_FILE=$SCRATCH/smart-u2/tls/bundle.pem CURL_CA_BUNDLE=$SCRATCH/smart-u2/tls/bundle.pem LANG=C.UTF-8 LC_ALL=C.UTF-8 FHIR_RESOURCE_VALIDATOR_URL=http://localhost:8082 ASYNC_JOBS=false
A='{"auth_type":"backend_services","use_discovery":"true","client_id":"bulk","requested_scopes":"system/*.read","encryption_algorithm":"ES384"}'
bundle exec inferno execute --suite bulk_data_v200 --inputs bulk_server_url:https://localhost:8443 "smart_auth_info:$A" group_id:bulk-group bulk_timeout:180 since_timestamp:2015-01-01T00:00:00Z --outputter json > $SCRATCH/bulk-run/$1.json 2> $SCRATCH/bulk-run/$1.err
echo done > $SCRATCH/bulk-run/$1.done
