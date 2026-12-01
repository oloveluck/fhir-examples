#!/usr/bin/env python3
# ./try [sample/<profile>/case-01.json ...] : starts ./serve on a free port, sends each record
# (every one of sample/ when none is named) as PUT /<resourceType>/<id>, and prints the answer's
# status and the start of its body. It gives no verdict: whether a record is valid is for the
# service to decide.
import glob, json, os, shutil, signal, socket, subprocess, sys, time, urllib.error, urllib.request

os.chdir(os.path.dirname(os.path.abspath(__file__)))
files = sys.argv[1:] or sorted(glob.glob("sample/*/*.json"))

def call(port, method, path, body):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", data=data, method=method,
                                 headers={"Content-Type": "application/fhir+json", "Accept": "application/fhir+json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, f"no answer: {e}"

s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
os.makedirs(".try", exist_ok=True)
shutil.rmtree(".try/tmp", ignore_errors=True); os.makedirs(".try/tmp")
log = open(".try/serve.log", "w")
server = subprocess.Popen(["./serve", str(port)], stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                          env=dict(os.environ, TMPDIR=os.path.abspath(".try/tmp")))
try:
    ready, waited = False, 0.0
    while waited < 120 and server.poll() is None and not ready:
        ready = call(port, "GET", "metadata", None)[0] == 200
        if not ready:
            time.sleep(0.25); waited += 0.25
    if not ready:
        print("./serve did not answer GET /metadata with 200" + (" (it exited)" if server.poll() is not None else " within 120 s") + "; what it printed:")
        print(open(".try/serve.log").read()[-3000:])
        sys.exit(1)
    for f in files:
        r = json.load(open(f))
        status, text = call(port, "PUT", f"{r.get('resourceType')}/{r.get('id')}", r)
        print(f"{f} -> {status}  {' '.join(text.split())[:300]}")
finally:
    try:
        os.killpg(server.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    server.wait()
    shutil.rmtree(".try/tmp", ignore_errors=True)
