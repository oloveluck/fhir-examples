#!/usr/bin/env python3
# ./try [--full] [sample/s01.json ...] : for each scenario (every one of sample/ when none is
# named) starts ./serve on a free port -- a new service with an empty store --, sends the
# scenario's requests in order and prints each answer: its status and the start of its body (all
# of it with --full; a Bundle as its total and the resources in it). It gives no verdict: what
# each answer must be is in REQUIREMENTS.md.
import glob, json, os, shutil, signal, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

os.chdir(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
full = "--full" in args
files = [a for a in args if a != "--full"] or sorted(glob.glob("sample/*.json"))

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    return port

def target(path):
    # the path as the judge sends it: every name and value of the query percent-encoded
    # (everything but letters, digits and - . _ ~)
    path = path if path.startswith("/") else "/" + path
    if "?" not in path:
        return path
    before, query = path.split("?", 1)
    pairs = [p.split("=", 1) if "=" in p else [p, ""] for p in query.split("&") if p]
    return before + "?" + "&".join(urllib.parse.quote(k, safe="") + "=" + urllib.parse.quote(v, safe="") for k, v in pairs)

def call(port, method, path, body):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{target(path)}", data=data, method=method,
                                 headers={"Content-Type": "application/fhir+json", "Accept": "application/fhir+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, f"no answer: {e}"

def shown(text):
    if full:
        return text
    try:
        js = json.loads(text)
    except Exception:
        return text[:400]
    if isinstance(js, dict) and js.get("resourceType") == "Bundle":
        inside = [f"{e['resource'].get('resourceType')}/{e['resource'].get('id')}" for e in js.get("entry", []) if isinstance(e.get("resource"), dict)]
        return f"Bundle {js.get('type')} total={js.get('total')} entries: {', '.join(inside) or 'none'}"
    return text[:400] + (" ..." if len(text) > 400 else "")

os.makedirs(".try", exist_ok=True)
for file in files:
    scenario = json.load(open(file))
    port = free_port()
    log = open(".try/serve.log", "w")
    # the service's temporary files (a generated server's store) go under .try/tmp, emptied each time
    shutil.rmtree(".try/tmp", ignore_errors=True)
    os.makedirs(".try/tmp")
    server = subprocess.Popen(["./serve", str(port)], stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                              env=dict(os.environ, TMPDIR=os.path.abspath(".try/tmp")))
    try:
        ready, waited = False, 0.0
        while waited < 90 and server.poll() is None and not ready:
            ready = call(port, "GET", "metadata", None)[0] == 200
            if not ready:
                time.sleep(0.25); waited += 0.25
        print(f"== {file}")
        if not ready:
            print("./serve did not answer GET /metadata with 200" + (" (it exited)" if server.poll() is not None else " within 90 s") + "; what it printed:")
            print(open(".try/serve.log").read()[-3000:])
            continue
        for n, step in enumerate(scenario["steps"], 1):
            status, text = call(port, step["do"], step["path"], step.get("body"))
            print(f"{n}. {step['do']} {step['path']} -> {status}")
            print(f"   {shown(text)}")
    finally:
        try:
            os.killpg(server.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        server.wait()
        shutil.rmtree(".try/tmp", ignore_errors=True)
