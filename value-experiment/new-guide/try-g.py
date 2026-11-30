#!/usr/bin/env python3
# ./try [record.json ...] : HL7's FHIR validator over guide/ (FHIR JSON) and the records (those of
# sample/ when none is named): what it says of each resource of the guide, and its verdict on each
# record. It starts anew each time: about a minute and a half.
import json, os, subprocess, sys

JAR = "@JAR@"
os.chdir(os.path.dirname(os.path.abspath(__file__)))
records = sys.argv[1:] or ["sample"]
os.makedirs(".try", exist_ok=True)
out = ".try/out.json"
if os.path.exists(out):
    os.remove(out)
env = dict(os.environ, JAVA_TOOL_OPTIONS="")
run = subprocess.run(["java", "-jar", JAR, *records, "guide", "-version", "4.0.1", "-ig", "guide", "-tx", "n/a",
                      "-allow-example-urls", "true", "-output", out], capture_output=True, text=True, env=env)
log = (run.stdout + run.stderr).splitlines()
for line in log:
    if ("Unable to" in line or "Exception" in line or "Error" in line) and "fetching" not in line:
        print(line.strip()[:500])
if not os.path.exists(out):
    print("the validator gave no verdicts; its last lines:")
    print("\n".join(log[-15:]))
    sys.exit(1)

result = json.load(open(out))
outcomes = [e["resource"] for e in result.get("entry", [])] if result.get("resourceType") == "Bundle" else [result]
def name(oo):
    for e in oo.get("extension", []):
        if "operationoutcome-file" in e.get("url", ""):
            return os.path.relpath(e.get("valueString", "?"))
    return "?"
def text(i):
    where = ", ".join(i.get("expression", []))
    said = i.get("details", {}).get("text") or i.get("diagnostics", "")
    return f"{where}: {said}" if where else said
for oo in sorted(outcomes, key=lambda oo: (not name(oo).startswith("guide"), name(oo))):
    issues = oo.get("issue", [])
    errors = [i for i in issues if i.get("severity") in ("error", "fatal")]
    notes = [i for i in issues if i.get("severity") == "warning" and "has not been checked" in text(i)]
    file = name(oo)
    if file.startswith("guide"):
        print(f"{file}: {'PROBLEMS' if errors else 'ok'}")
    else:
        print(f"{file}: {'INVALID' if errors else 'valid'}")
    for i in errors:
        print(f"   error: {text(i)[:400]}")
    for i in notes:
        print(f"   warning: {text(i)[:400]}")
