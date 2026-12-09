# Standing agent instructions

## Scope and review

- Work inside `/Users/isabellegerhart/ETI 402 Assignments/Assignment 4` unless
  the student explicitly authorizes another location.
- Inspect the relevant files, folder contents, and Git status before editing.
- Preserve existing work and unrelated student changes.
- Show the proposed or completed diff for student review before making a commit.
- Never commit, push, install software, or change a dependency manifest or
  lockfile without the student's explicit approval.

## Prompts and evidence

- Save each major prompt under `prompts/`, keeping the existing numbering.
- Record each prompt's observed results in `docs/verification.md`, including the
  command, expected result, observed result, and any check still outstanding.
- Keep documentation aligned with the system that exists, not merely the plan.
- Redact credentials, personal information, and private third-party content.

## Credentials and dependency procedure

- Keep API keys, tokens, passwords, and other credentials out of source code,
  prompts, logs, screenshots, databases, and Git. Use ignored local environment
  configuration and commit only a redacted example when needed.
- Before using a new tool or package, first check the operating system, intended
  Python or Node environment, installed version, manifests, and lockfiles.
- Reuse the existing Python environment. Do not create or recreate a virtual
  environment by default.
- For every missing dependency, explain its purpose, compatible version, exact
  command, installation target, and every manifest or lockfile it will change.
  Obtain student approval before installation or dependency-file changes.
- After approval, run the smallest relevant version, import, test, or build check
  and record both expected and observed results in `docs/verification.md`.

## Trading and AI safeguards

- All trading must remain simulated. Do not add brokerage credentials or a path
  that can place a real order.
- Distinguish live, delayed, recorded, mocked, provisional, unavailable, and
  completed data or behavior in both UI and evidence.
- Validate model output before it can change simulated account state. Record the
  context supplied, checked response, action taken or skipped, and outcome.

## SmokeTest

`SmokeTest` is a repeatable check that runs without source edits. Before a UI
exists it may be the smallest backend or build check. Once a UI exists it must:

1. Start the required local services.
2. Open the application in a browser.
3. Perform a representative user operation.
4. Compare the visible result with the expected result.
5. Check stored data when persistence is relevant.

Document one command that runs the test, and record failures as well as passes.

## AutoLoop

`AutoLoop` means inspecting a failed check, making the smallest in-scope
correction, and rerunning the same check. Stop when the check succeeds, after
five correction cycles, or when further permission is required. Record each
cycle's failure, correction, and result.

