#!/usr/bin/env python3
"""A SQL on FHIR engine asked one view at a time, for compare.rkt.

    python3 view_bridge.py agentfhir [4.0.1|5.0.0|6.0.0-ballot4] | fhir4ds [native]

It decides nothing: each line of standard input is a job {"id", "view", "resources"}; each line
written is {"id", "columns": [...], "rows": [{column: value}, ...]} or {"id", "error": message}.
"""
import datetime
import decimal
import json
import re
import sys

ENGINE = sys.argv[1]
out = sys.stdout
sys.stdout = sys.stderr

if ENGINE == "agentfhir":
    from agentfhir import FhirContext
    fhir = FhirContext(sys.argv[2] if len(sys.argv) > 2 else "4.0.1")

    def run(view, resources):
        table = fhir.view(json.dumps(dict(view, resourceType="ViewDefinition")), resources)
        return list(table.columns), [dict(row) for row in table.rows]

elif ENGINE == "fhir4ds":
    # as fhir4ds's own runner of this suite does it (fhir4ds/viewdef/tests/test_spec_compliance.py):
    # the strict generator, one `resources` table, the view's type filtered inside it
    import duckdb
    from fhir4ds.fhirpath.duckdb import register_fhirpath
    from fhir4ds.viewdef import SQLGenerator, parse_view_definition
    if len(sys.argv) > 2 and sys.argv[2] == "native":
        import fhir4ds                               # the library's own connection: its C++ extension
        con = fhir4ds.create_connection()
    else:
        con = duckdb.connect()                       # as its test does: FHIRPath as Python functions
        register_fhirpath(con)
    generator = SQLGenerator(strict_collection=True)

    def cell(value):
        if isinstance(value, decimal.Decimal):
            return float(value)
        if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
            return value.isoformat()
        if isinstance(value, (list, tuple)):
            return [cell(v) for v in value]
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except (json.JSONDecodeError, TypeError):
                pass
        return value

    def run(view, resources):
        sql = generator.generate(parse_view_definition(json.dumps(view)))
        kind = view.get("resource", "").replace("'", "''")
        sql = re.sub(r"FROM\s+\w+\s+t\b", "FROM resources t", sql)
        sql = re.sub(r"FROM\s+resources\s+t\b",
                     "FROM (SELECT * FROM resources WHERE json_extract_string(resource, '$.resourceType') = '%s') t" % kind, sql)
        con.execute("CREATE OR REPLACE TABLE resources (resource VARCHAR)")
        for r in resources:
            con.execute("INSERT INTO resources VALUES (?)", [json.dumps(r)])
        cursor = con.execute(sql)
        columns = [d[0] for d in cursor.description]
        return columns, [dict(zip(columns, (cell(v) for v in row))) for row in cursor.fetchall()]

else:
    raise SystemExit("unknown engine %s" % ENGINE)

for line in sys.stdin:
    job = json.loads(line)
    try:
        columns, rows = run(job["view"], job["resources"])
        answer = {"id": job["id"], "columns": columns, "rows": rows}
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        answer = {"id": job["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:300])}
    out.write(json.dumps(answer, default=str) + "\n")
    out.flush()
