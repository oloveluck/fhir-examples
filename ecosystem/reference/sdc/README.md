# The reference for modular forms

`@aehrc/sdc-assemble` 2.0.3 (npm; Apache-2.0; CSIRO's Smart Forms, github.com/aehrc/smart-forms),
asked as a library through `SdcReference.cjs`, which only calls and prints: one case a line in
(`{name, root, library}`), one line out (what the library's own `assemble` returned, or what it
raised). `../../forms-assemble.rkt ask NODE_MODULES` runs it over the cases and keeps the answers
(`../../truth/forms-assemble.jsonl.gz`).

    npm install @aehrc/sdc-assemble@2.0.3      # into a scratch directory; not committed
    racket ecosystem/forms-assemble.rkt ask <that directory>/node_modules

The library asks for a sub-questionnaire as a FHIR server is searched; the bridge answers as a
server holding the case's library would (a searchset of the Questionnaires of that url and, when
one is asked for, that version).

## What to know before trusting an answer (read 2026-12-13)

It is a partial implementation of the guide's "Modular Forms", and is used as one: an answer it
gives is evidence, and each way it differs from the guide is a named class of
`forms-assemble.rkt`'s comparison (`reference-classes`, each with the guide's sentence).

1. It reads ONE layout: the placeholders are the children of the form's FIRST root item. A form
   whose first root item holds none — a placeholder at the root, which the guide allows, or a form
   with nothing to assemble — is refused ("does not have a valid nested item").
2. It puts the i-th sub-questionnaire's items in place of the i-th child of that item, not of its
   display item: with another question before the placeholder, the question is dropped and the
   placeholder kept.
3. It writes the version as `<version>-assembled` (the guide: the same URL and version), and
   lists in `assembledFrom` the direct children only, with that suffix.
4. It applies no `linkIdPrefix`, does not propagate `targetConstraint`, leaves
   `assemble-expectation` as it was, and does not read `item.definition`.
5. It does not check: duplicate linkIds, `assembleContext`, `meta.security`, an adaptive
   sub-questionnaire, an item-level extension at a sub-questionnaire's root.
6. It does check, as the guide asks: a sub-questionnaire that is not found, one that reaches
   itself, a different language, a modifier extension, a duplicated variable.

# The reference for template-based extraction

`@aehrc/sdc-template-extract` 1.0.17 (npm; Apache-2.0; the same project), asked through the same
bridge (`SdcReference.cjs extract`: one case a line in, `{name, questionnaire, response}`, one line
out: what the library's `extract` returned, or what it raised).
`../../forms-extract.rkt ask-templates NODE_MODULES` keeps the answers
(`../../truth/forms-extract-templates.jsonl.gz`).

    npm install @aehrc/sdc-template-extract@1.0.17
    racket ecosystem/forms-extract.rkt ask-templates <that directory>/node_modules

What to know (read 2026-12-13): it does the `templateExtract` extension (a contained template a
resource), with `templateExtractContext`, `templateExtractValue` and `extractAllocateId`; on the
guide's complex example this toolkit states the same facts, all of them. The guide's other form, a
whole Bundle as the template (`templateExtractBundle`), it does not do: it answers that the form
has no template.
