// SdcReference.cjs — the bridge to CSIRO's Smart Forms libraries for Structured Data Capture
// (github.com/aehrc/smart-forms, Apache-2.0), as published on npm:
//
//   @aehrc/sdc-assemble          Questionnaire/$assemble
//   @aehrc/sdc-template-extract  QuestionnaireResponse/$extract, template-based
//
//   NODE_PATH=<dir>/node_modules node SdcReference.cjs assemble CASES.jsonl ANSWERS.jsonl
//   NODE_PATH=<dir>/node_modules node SdcReference.cjs extract  CASES.jsonl ANSWERS.jsonl
//
// CASES.jsonl holds one JSON object a line: {"name", "root": <Questionnaire>, "library": [<resource>…]}.
// For each, in order, one line is written: {"name", "answer": <what the library's own entry point
// returned: a Questionnaire, an OperationOutcome, or a Parameters of both>} or {"name", "raised":
// "<the exception's message>"}.
//
// The library asks for a sub-questionnaire as a FHIR server is searched (`<url>&version=<v>`
// after `Questionnaire?url=`); it is answered here as a server holding the case's library would
// answer: a searchset Bundle of the Questionnaires with that url (and that version, when one is
// asked for), none when there is none.
//
// For `extract`, CASES.jsonl holds {"name", "questionnaire", "response"}; the library's own
// `inAppExtract(response, questionnaire)` is called and what it returned is written without its
// debugging trace: {"name", "answer": {"success": <its extractSuccess>, "bundle": <the extracted
// Bundle> | null, "issues": <its OperationOutcome> | null}}.
//
// This program calls and prints; it decides nothing.

const fs = require('fs');

function server(library) {
  const held = library.filter(r => r && r.resourceType === 'Questionnaire');
  return async (query) => {
    const [url, version] = String(query).split('&version=');
    const found = held.filter(q => q.url === url && (version === undefined || q.version === version));
    return { resourceType: 'Bundle', type: 'searchset', total: found.length, entry: found.map(resource => ({ resource })) };
  };
}

async function assembleAll(cases, write) {
  const { assemble } = require('@aehrc/sdc-assemble');
  for (const c of cases) {
    try {
      const parameters = { resourceType: 'Parameters', parameter: [{ name: 'questionnaire', resource: c.root }] };
      write({ name: c.name, answer: await assemble(parameters, server(c.library || []), {}) });
    } catch (e) {
      write({ name: c.name, raised: String(e && e.message || e) });
    }
  }
}

async function extractAll(cases, write) {
  const { inAppExtract, extractResultIsOperationOutcome } = require('@aehrc/sdc-template-extract');
  for (const c of cases) {
    try {
      const out = await inAppExtract(structuredClone(c.response), c.questionnaire, null);
      const r = out.extractResult;
      const failed = extractResultIsOperationOutcome(r);
      write({ name: c.name, answer: { success: out.extractSuccess, bundle: failed ? null : r.extractedBundle, issues: failed ? r : r.issues } });
    } catch (e) {
      write({ name: c.name, raised: String(e && e.message || e) });
    }
  }
}

async function main() {
  const [what, input, output] = process.argv.slice(2);
  const cases = fs.readFileSync(input, 'utf8').split('\n').filter(l => l.trim()).map(l => JSON.parse(l));
  const out = fs.openSync(output, 'w');
  const write = o => fs.writeSync(out, JSON.stringify(o) + '\n');
  if (what === 'assemble') await assembleAll(cases, write);
  else if (what === 'extract') await extractAll(cases, write);
  else { console.error('usage: SdcReference.cjs assemble|extract CASES.jsonl ANSWERS.jsonl'); process.exit(2); }
  fs.closeSync(out);
}

main().catch(e => { console.error(e); process.exit(1); });
