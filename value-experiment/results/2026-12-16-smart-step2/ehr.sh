#!/bin/bash
# ehr.sh LAUNCH_URI [patient] [encounter] [practitioner]: the EHR's part of an EHR launch against this
# toolkit's server: open a launch on its EHR stand-in (/ehr-launch) for a practitioner, a patient and
# an encounter, and follow the redirect to the app's launch url (what the EHR's browser would do)
set -eu
URI=$1; P=${2:-85}; E=${3:-00c420ae-5ab9-975d-483f-ec15698cb9fb}; U=${4:-618787f5-2588-3dca-b90e-5e8fd27b1a36}
BASE=${EHR_BASE:-https://localhost:8443}
LOC=$(curl -s -o /dev/null -w '%{redirect_url}' --data-urlencode "launch_url=$URI" --data-urlencode "user=Practitioner/$U" \
      --data-urlencode "patient=Patient/$P" --data-urlencode "encounter=Encounter/$E" "$BASE/ehr-launch")
[ -n "$LOC" ] || { echo "the EHR opened no launch" >&2; exit 1; }
curl -s -o /dev/null "$LOC"
echo "launched for Practitioner/$U, Patient/$P, Encounter/$E: ${LOC%%\?*}"
