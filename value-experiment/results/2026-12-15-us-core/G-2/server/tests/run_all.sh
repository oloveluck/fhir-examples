#!/bin/sh
# Start a fresh server on a free port, load the IG examples, run the tests, stop the server.
HERE="$(cd "$(dirname "$0")" && pwd)"
PORT=$(python3 -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])")
"$HERE/../serve" "$PORT" 2>"$HERE/server-test.log" &
PID=$!
trap 'kill $PID 2>/dev/null' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do
  curl -s -o /dev/null "http://localhost:$PORT/metadata" && break
  sleep 0.3
done
cd "$HERE" || exit 1
python3 -c "
import fhirclient as fc, sys
c = fc.Client($PORT)
st, _, b = c.req('POST', '/', fc.example_transaction(), headers={'Prefer': 'return=minimal'})
print('load examples:', st)
sys.exit(0 if st == 200 else 1)
" || exit 1
python3 test_combos.py "$PORT" | tail -3
python3 test_features.py "$PORT" | grep -v '^ok'
