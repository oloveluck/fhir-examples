# A school's server, built from its guide by Claude Code

`guide/` is a small implementation guide in FSH (the one `fhir-server/tests/build-test.rkt` builds with
a stand-in agent). Two profiles and an operation say four things in English that the generated
server does not enforce:

- a pupil has a birth date;
- a pupil has no two completed doses of one vaccine;
- a completed dose says when it was given;
- `$dose-count` returns how many doses a pupil has had.

```sh
raco fhir-server build guide -o app \
  --agent 'claude -p --model sonnet --permission-mode bypassPermissions --output-format json'
raco fhir-server serve app --port 0
```

From inside a Claude Code cloud session, put
`env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD -u CLAUDE_ADDITIONAL_DIRECTORIES -u CLAUDE_CODE_REMOTE -u CLAUDE_CODE_REMOTE_SESSION_ID -u CLAUDE_CODE_ENTRYPOINT`
in front of `claude` so the agent does not inherit that session.

## What happened (2026-12-15)

| run | session | code | statements |
|---|---|---|---|
| 1 | 8 turns, 46 s, $0.12 | CQL (two rule Libraries, one operation Library) | 4 implemented, first round |
| 2 | 6 turns, 22 s, $0.11 | Racket (two rule files, one operation) | 4 implemented, first round |

Run 1 could not check its own work: the README said `build <guide> -o <this directory>` with
placeholders, the agent guessed the guide's path wrongly, and it finished without checking. Its
README's CQL example was also this guide's own dose rule, which it copied. Since then the prompt
gives the exact command that runs the check alone, and the README's example is an unrelated rule.
In run 2 the agent ran the check, saw all four implemented, and stopped.

Both servers, asked the same requests, answered alike:

- a Patient with no birth date: 422, "A pupil SHALL have a birth date.";
- a completed dose with no date: 422 (FHIR R4 already requires `occurrence[x]`);
- a second completed dose of one vaccine for the same patient: 422;
- the same vaccine for another patient, or another vaccine: 201;
- `$dose-count`: the patient's completed doses.

Run 2 found one defect of the build. A Racket file implementing two statements had its refusal
reported under the first statement's id. A refusal now names the statement whose words it gives,
else every statement the file implements.
