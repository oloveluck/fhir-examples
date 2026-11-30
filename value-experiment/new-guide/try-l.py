#!/usr/bin/env python3
# ./try [record.json ...] : compile guide/ (FHIR Shorthand) and give this toolkit's validator's
# verdict on each record (those of sample/ when none is named).
import glob, json, os, subprocess, sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
records = sys.argv[1:] or sorted(glob.glob("sample/*.json"))

check = subprocess.run(["raco", "fsh", "check", "guide"], capture_output=True, text=True)
print((check.stdout + check.stderr).strip())

os.makedirs(".try", exist_ok=True)
package = ".try/guide.tgz"
if os.path.exists(package):
    os.remove(package)
pack = subprocess.run(["raco", "fsh", "guide", "--pack", package], capture_output=True, text=True)
if not os.path.exists(package):
    print("the guide does not compile: no verdicts")
    print((pack.stdout + pack.stderr).strip()[-1500:])
    sys.exit(1)

for record in records:
    run = subprocess.run(["raco", "fhir-validate", record, "--package", package], capture_output=True, text=True)
    try:
        issues = json.loads(run.stdout).get("issue", [])
    except Exception:
        print(f"{record}: no verdict: {(run.stdout + run.stderr).strip()[:300]}")
        continue
    def text(i):
        where = ", ".join(i.get("expression", []))
        said = i.get("diagnostics") or i.get("details", {}).get("text", "")
        return f"{where}: {said}" if where else said
    errors = [i for i in issues if i.get("severity") in ("error", "fatal")]
    notes = [i for i in issues if i.get("severity") == "warning" and "profile" in text(i).lower()]
    print(f"{record}: {'INVALID' if errors else 'valid'}")
    for i in errors:
        print(f"   error: {text(i)[:400]}")
    for i in notes:
        print(f"   warning: {text(i)[:400]}")
