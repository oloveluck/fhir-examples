"""Tuning-only: compares estimated-starttime variants on train/dev prescription SQL."""
import os, sys, sqlite3, collections
os.environ.setdefault("ONLY", "")
import _scratch as S  # noqa: runs the full check once (prints), gives helpers
import fhirdb

items = [it for it in S.items if "prescriptions" in it["sql_query"]]


def variant(con, v):
    m = sqlite3.connect(":memory:")
    con.backup(m)
    if v == "B":
        rows = m.execute("""SELECT e.rowid, r.stoptime, e.starttime FROM prescriptions e JOIN prescriptions r
            ON e.hadm_id=r.hadm_id AND e.drug=r.drug AND e.starttime=r.starttime AND r.start_estimated=0
            WHERE e.start_estimated=1""").fetchall()
        for rid, stop, start in rows:
            ns = stop if stop and stop > start else None
            if ns is None:
                ns = m.execute("SELECT datetime(?, '+1 hour')", (start,)).fetchone()[0]
            m.execute("UPDATE prescriptions SET starttime=? WHERE rowid=?", (ns, rid))
    if v == "C":
        m.execute("UPDATE prescriptions SET starttime=datetime(starttime,'+1 hour') WHERE start_estimated=1")
    if v == "D":  # tie with a real row: move the estimated one 1 s later (keeps order, breaks tie)
        m.execute("""UPDATE prescriptions SET starttime=datetime(starttime,'+1 second') WHERE start_estimated=1 AND
            EXISTS (SELECT 1 FROM prescriptions r WHERE r.hadm_id=prescriptions.hadm_id AND r.drug=prescriptions.drug
            AND r.starttime=prescriptions.starttime AND r.start_estimated=0)""")
    return m


for v in "ABCD":
    bad = 0; ex = []
    for it in items:
        con = fhirdb.db(it["patient_fhir_id"])
        m = variant(con, v)
        try:
            got = S.mine(m.execute(it["sql_query"]).fetchall())
        except Exception as e:
            got = ["ERR"]
        if got != S.toks(it["true_answer"]):
            bad += 1; ex.append(it["question"][:70])
    print(v, "bad", bad, "of", len(items))
    if v != "A":
        for e in ex[:30]:
            print("   ", e)
