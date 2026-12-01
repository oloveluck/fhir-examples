#!/usr/bin/env python3
# ./check [sample/<profile> ...] : HL7's FHIR validator (the reference validator) over the records
# of sample/ (or of the profiles' folders named), each held to its folder's profile, run as the
# service is judged: FHIR R4, the guide loaded, no terminology server. Prints, for each record,
# valid or INVALID and the validator's errors. It starts anew for each profile: about a minute
# each, so give the command a timeout of 600 seconds.
import json, os, subprocess, sys

JAR = "@JAR@"
GUIDES = @GUIDES@
PROFILES = @PROFILES@
os.chdir(os.path.dirname(os.path.abspath(__file__)))
folders = [a.rstrip("/") for a in sys.argv[1:]] or sorted(os.path.join("sample", d) for d in os.listdir("sample"))
os.makedirs(".check", exist_ok=True)
for folder in folders:
    profile = PROFILES.get(os.path.basename(folder))
    if profile is None:
        print(f"{folder}: not a folder of sample/"); continue
    out = ".check/out.json"
    if os.path.exists(out):
        os.remove(out)
    command = ["java", "-jar", JAR, folder, "-version", "4.0.1"]
    for g in GUIDES:
        command += ["-ig", g]
    command += ["-profile", profile, "-tx", "n/a", "-allow-example-urls", "true", "-output", out]
    run = subprocess.run(command, capture_output=True, text=True, env=dict(os.environ, JAVA_TOOL_OPTIONS=""))
    if not os.path.exists(out):
        print(f"{folder}: the validator gave no verdicts; its last lines:")
        print("\n".join((run.stdout + run.stderr).splitlines()[-12:])); continue
    result = json.load(open(out))
    outcomes = [e["resource"] for e in result.get("entry", [])] if result.get("resourceType") == "Bundle" else [result]
    def name(oo):
        for e in oo.get("extension", []):
            if "operationoutcome-file" in e.get("url", ""):
                return os.path.join(folder, os.path.basename(e.get("valueString", "?")))
        return "?"
    def text(i):
        where = ", ".join(i.get("expression", []))
        said = i.get("details", {}).get("text") or i.get("diagnostics", "")
        return f"{where}: {said}" if where else said
    for oo in sorted(outcomes, key=name):
        errors = [i for i in oo.get("issue", []) if i.get("severity") in ("error", "fatal")]
        print(f"{name(oo)}: {'INVALID' if errors else 'valid'}")
        for i in errors:
            print(f"   error: {text(i)[:400]}")
