// run_cqljs.js — cql-execution (cqframework's JavaScript CQL engine) over the eCQM content, timed.
// It only calls the engine and prints: one JSON line per case (each population criterion's value
// summarised: a Boolean as itself, a list as the ids of its resources) and a last line of timings.
//
//   node run_cqljs.js <input dir> <measure> [copies]
//
// The measure's Libraries are the content's published ELM (application/elm+json), the value sets
// the content's expansions, each case a Bundle of its files (its MeasureReport left out), the
// Measurement Period the case's MeasureReport states. With copies N, every case is given N times
// (the engine's patient source holds a bundle a patient) and only the time is printed.
const fs = require('fs');
const path = require('path');
const cql = require('cql-execution');
const cqlfhir = require('cql-exec-fhir');

const [inputDir, measureName, copiesArg] = process.argv.slice(2);
const copies = copiesArg ? parseInt(copiesArg, 10) : 0;
const readJson = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
const jsonFiles = (d) => fs.readdirSync(d).filter((f) => f.endsWith('.json')).sort().map((f) => path.join(d, f));

const t0 = process.hrtime.bigint();
const ms = (a, b) => Number(b - a) / 1e6;

// the ELM of every Library
const elms = {};
for (const f of jsonFiles(path.join(inputDir, 'resources', 'library'))) {
  const lib = readJson(f);
  const c = (lib.content || []).find((x) => x.contentType === 'application/elm+json');
  if (c) { const elm = JSON.parse(Buffer.from(c.data, 'base64').toString('utf8')); elms[elm.library.identifier.id] = elm; }
}
// the value sets
const valueSets = {};
for (const f of jsonFiles(path.join(inputDir, 'vocabulary', 'valueset', 'external'))) {
  const vs = readJson(f);
  const codes = ((vs.expansion && vs.expansion.contains) || []).map((c) => ({ code: c.code, system: c.system, version: c.version }));
  valueSets[vs.url] = valueSets[vs.url] || {};
  valueSets[vs.url][vs.version || ''] = codes;
}
const measure = readJson(path.join(inputDir, 'resources', 'measure', measureName + '.json'));
const mainName = measure.library[0].split('/').pop();
// the population criteria (a measure observation's criteria are functions of a member, not asked)
const observation = (p) => (p.code.coding || []).some((c) => c.code === 'measure-observation');
const criteria = [...new Set(measure.group.flatMap((g) => g.population.filter((p) => !observation(p)).map((p) => p.criteria.expression)))];
const t1 = process.hrtime.bigint();

const repository = new cql.Repository(elms);
const library = repository.resolve(mainName, elms[mainName].library.identifier.version);
const codeService = new cql.CodeService(valueSets);
const t2 = process.hrtime.bigint();

// the cases
const caseRoot = path.join(inputDir, 'tests', 'measure', measureName);
const cases = fs.readdirSync(caseRoot).sort().filter((n) => fs.statSync(path.join(caseRoot, n)).isDirectory()).map((name) => {
  const files = jsonFiles(path.join(caseRoot, name)).map(readJson);
  const report = files.find((r) => r.resourceType === 'MeasureReport');
  const entries = files.filter((r) => r.resourceType !== 'MeasureReport').map((r) => ({ resource: r }));
  return { name, period: report && report.period, bundle: { resourceType: 'Bundle', type: 'collection', entry: entries } };
});

const dt = (s) => cql.DateTime.parse(s.length === 10 ? s + 'T00:00:00.000Z' : s);
const periodOf = (p) => new cql.Interval(dt(p.start), dt(p.end.length === 10 ? p.end + 'T23:59:59.999Z' : p.end), true, true);

const summary = (v) => {
  if (v == null) return null;
  if (typeof v === 'boolean') return v;
  if (Array.isArray(v)) return v.map((x) => (x && x.getId ? x.getId() : (x && x.id && x.id.value) || String(x)));
  if (v.getId) return [v.getId()];
  return String(v);
};

async function evaluate(c) {
  const source = cqlfhir.PatientSource.FHIRv401({ requireProfileTagging: false });
  source.loadBundles([c.bundle]);
  const patient = source.currentPatient();
  const params = { 'Measurement Period': periodOf(c.period) };
  const ctx = new cql.PatientContext(library, patient, codeService, params, cql.DateTime.fromJSDate(new Date(), 0));
  const out = {};
  for (const name of criteria) {
    try { out[name] = summary(await library.expressions[name].execute(ctx)); }
    catch (e) { out[name] = { error: String(e && e.message || e) }; }
  }
  return out;
}

(async () => {
  const caseTimes = [];
  if (copies === 0) {
    for (const c of cases) {
      const a = process.hrtime.bigint();
      const result = await evaluate(c);
      caseTimes.push(ms(a, process.hrtime.bigint()));
      process.stdout.write(JSON.stringify({ case: c.name, criteria: result }) + '\n');
    }
    // again, warm
    const warm = [];
    for (const c of cases) { const a = process.hrtime.bigint(); await evaluate(c); warm.push(ms(a, process.hrtime.bigint())); }
    process.stdout.write(JSON.stringify({ timings: { read: ms(t0, t1), compile: ms(t1, t2), first: caseTimes, warm } }) + '\n');
  } else {
    const a = process.hrtime.bigint();
    let n = 0;
    for (let k = 0; k < copies; k++) for (const c of cases) { await evaluate(c); n++; }
    process.stdout.write(JSON.stringify({ timings: { read: ms(t0, t1), compile: ms(t1, t2), patients: n, scale: ms(a, process.hrtime.bigint()) } }) + '\n');
  }
})();
