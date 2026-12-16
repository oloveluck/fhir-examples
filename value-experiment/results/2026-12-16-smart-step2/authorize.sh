#!/bin/bash
# authorize.sh URL [patient]: the user's part of a standalone launch against this toolkit's server —
# open the authorization page Inferno sends the browser to, sign in as Patient/<patient>, allow, and
# follow the redirect back to Inferno (what a browser would do; the page is a stand-in for a login)
set -eu
URL=$1; P=${2:-85}
AUTH=${URL%%\?*}
PAGE=$(curl -s "$URL")
ID=$(printf '%s' "$PAGE" | sed -n 's/.*name="pending" value="\([^"]*\)".*/\1/p')
[ -n "$ID" ] || { echo "no authorization page: $PAGE" >&2; exit 1; }
LOC=$(curl -s -o /dev/null -w '%{redirect_url}' --data-urlencode "pending=$ID" --data-urlencode "user=Patient/$P" \
      --data-urlencode "patient=$P" --data-urlencode decision=allow "$AUTH")
[ -n "$LOC" ] || { echo "no redirect after allowing" >&2; exit 1; }
curl -s -o /dev/null "$LOC"
echo "authorized Patient/$P; redirected to ${LOC%%\?*}"
