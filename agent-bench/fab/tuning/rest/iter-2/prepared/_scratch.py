"""Tuning-only check (not for answering questions): runs every train/dev benchmark SQL on fhirdb
and prints the mismatches. Run: ./try <dev task> python '{"code":"import _scratch"}' (rerun while
it prints 'warming')."""
import json, re, sys, time, collections, os
sys.setrecursionlimit(10000)
import fhirdb
_D = os.environ.get("TUNEDIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
T = json.load(open(os.path.join(_D, "dev/train/train.json")))
Q = json.load(open(os.path.join(_D, "dev/questions.json")))
for x in Q:
    x["sql_query"] = x["the_benchmarks_query"]; x["template"] = "DEV " + x["question_id"][:8]
ONLY = os.environ.get("ONLY")
items = T + Q


def toks(s):
    out = []
    for m in re.finditer(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"|(None|nan)|(-?\d+\.?\d*(?:e[-+]?\d+)?)", s):
        if m.group(1) is not None or m.group(2) is not None:
            v = m.group(1) if m.group(1) is not None else m.group(2)
            f = None
            try:
                f = float(v)
            except ValueError:
                pass
            out.append(round(f, 3) if f is not None else v)
        elif m.group(3):
            out.append(None)
        else:
            out.append(round(float(m.group(4)), 3))
    return sorted(out, key=repr)


def mine(rows):
    out = []
    for r in rows:
        for v in r:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(round(float(v), 3))
            elif v is None:
                out.append(None)
            else:
                try:
                    out.append(round(float(v), 3))
                except ValueError:
                    out.append(v)
    return sorted(out, key=repr)


t0 = time.time()
pids = sorted({it["patient_fhir_id"] for it in items})
for it in items:
    if time.time() - t0 > 95:
        print("warming; rerun"); sys.exit()
    try:
        fhirdb.db(it["patient_fhir_id"]).execute(it["sql_query"]).fetchall()
    except Exception:
        pass
bad = collections.Counter(); tot = collections.Counter(); ex = collections.defaultdict(list)
t0 = time.time()
for it in items:
    tpl = it["template"]
    tot[tpl] += 1
    try:
        con = fhirdb.db(it["patient_fhir_id"])
        rows = con.execute(it["sql_query"]).fetchall()
        got = mine(rows)
    except Exception as e:
        got = ["ERR " + str(e)[:80]]
    want = toks(it["true_answer"])
    if got != want:
        bad[tpl] += 1
        ex[tpl].append((it["question"][:90], it["true_answer"][:80], str(got)[:120]))
print("time", round(time.time() - t0), "bad", sum(bad.values()), "of", len(items))
for tpl, n in sorted(bad.items(), key=lambda x: -x[1]):
    print(f"== {n}/{tot[tpl]} {tpl[:110]}")
    for e in ex[tpl][:3]:
        print("   ", e)
