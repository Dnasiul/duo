# Changelog

## 0.12.3 (2026-12-23)

### Changed

- Codex CLI 0.173.x to 0.179.x are in the tested range (now 0.162.1 to 0.179.x).
  The newest patch release of each minor version passed the setup probes, a
  write-denial check, the inspection smoke test and a live review on Linux with
  native reviewers; macOS and Copilot-paired runs were not repeated. 0.180.x
  stays outside the range.

## 0.12.2 (2026-12-22)

### Fixed

- Native Codex reviewers can no longer start subagents. Duo turned off Codex's
  `multi_agent` and `multi_agent_v2` features, and Codex reported them off, but
  newer models (every GPT-6 model tested) were still offered the tools. A
  subagent could run on a model other than the configured one, use extra quota,
  and stay out of Duo's record. It kept the read-only sandbox. Duo now also passes
  `agents.enabled=false`, and stops the run without retrying if Codex's events
  show subagent activity. Affects 0.12.1 and earlier, on every supported Codex
  version.

### Documentation

- `AGENTS.md` in the Codex home directory (`~/.codex/AGENTS.md`) reaches native
  Codex reviewers even though Duo ignores user configuration.

## 0.12.1 (2026-12-22)

### Changed

- Diff review refuses a `--base` that is not an ancestor of the head, and names
  the merge base to use instead. Duo compares the two commits directly, so with
  `--base main` after `main` had moved on, reviewers saw the newer commits on
  `main` as removed by the change.
- Diff review refuses to start when its document already exists and is not
  blank: move or delete it, or pass `--output`. The file does not say which
  change it reviewed, so both reviewers could approve an earlier
  `Assessment: accept` for a new change. `--resume` is unaffected.

### Fixed

- Diff review and `examples/check_verdict.py` no longer miss a submodule change
  when `.gitmodules` or the repository's configuration ignores that submodule
  (`ignore = all`). `git diff-tree` omitted it, so Duo did not refuse the change
  and the gate could pass an `accept` that never mentioned it. Copies of the
  gate need the same update. Hashes of changes without submodules are the same.
- A run started with `nohup` keeps running when its terminal closes: Duo no
  longer replaces an ignored SIGHUP with its own handler.
- A reply containing an unpaired surrogate escape (half an emoji, for example)
  or nested too deeply to parse is retried with feedback like any other
  malformed reply, instead of ending the run.
- `duo-clean` no longer fails when a running Duo replaces a file, or another
  `duo-clean` removes a run, while it scans.
- CI tests macOS when a push renames a code file to `.md`.

## 0.12.0 (2026-12-02)

### Added

- Diff review mode (experimental; `--mode diff-review --base REV [--head REV]`):
  both reviewers review one fixed Git change and co-write `diff-review.md`,
  whose first line must be `Assessment: accept` or
  `Assessment: changes requested`. Duo captures the change once with
  `git diff-tree` (pinned options, user and system Git configuration excluded),
  saves `change.diff` and `change.json`, puts the diff in every prompt as
  untrusted material, and binds its SHA-256 into the run's config and
  checkpoint. The head must be checked out with no changed tracked files, and
  Duo rechecks that before every turn. Empty, binary, submodule, non-UTF-8,
  oversized (over 1 MiB) and credential-bearing changes are refused before any
  call; panels, `--answer` and `--skip-git-repo-check` are refused for now;
  `--resume` rebuilds the diff and refuses if it differs. `verdict.json`
  schema 1.3 adds `change` and `assessment`, and `examples/check_verdict.py`
  gains `--diff-base`, `--diff-head` and `--repo`: it refuses a diff-review
  verdict unless the expected change is named, can recompute both hashes, and
  passes only an agreed `accept`. This is plan §10's read-only first step; no
  code is written or run.

### Changed

- CI skips the macOS jobs for a branch push that changes only Markdown files.
  Hosted macOS runners are scarce, and a job that waits 15 minutes for one is
  cancelled, which failed CI on documentation-only commits. Ubuntu still runs
  the full suite on every push, and tags, pull requests, manual runs, new or
  rewritten branches, and every other change still test macOS.
- New checkpoints use schema version 3 for the default pair and 4 for panels.
  `--resume` still accepts versions 1 and 2 and upgrades them in place, except
  a legacy checkpoint that recorded the same digest for a missing document and
  an empty file, which it refuses as ambiguous, and one whose current turn has
  a reserved attempt with no recorded outcome (neither a logged failure nor an
  interruption), whose failure counts cannot be rebuilt. Duo 0.11.0 and earlier cannot
  resume a version 3 or 4 checkpoint.

### Fixed

- Failure-category retry limits now carry over a resume within the same turn:
  the checkpoint records each category's failures, so a resume no longer resets
  them, and a turn that already used up a one-attempt category (such as
  `model` or `authentication`) ends without a new model call.
- A run is finished only after `result.json` (or a setup `error.json`) and
  `verdict.json` are written and synced; the checkpoint records it as
  `finalized`. If Duo stops while writing them, `--resume` completes the
  records from the checkpoint without calling a reviewer, and `duo-clean`
  protects such runs. An existing `result.json` that differs from the terminal
  checkpoint is refused.
- A missing document is no longer recorded with the same digest as an empty
  file: `--resume` refuses when the document was created or removed while the
  run was paused, and can still publish to a document that was missing at the
  start.
- The verdict and the HTML report take reviewer CLI versions from the last
  committed resume segment (`versions-resume-N.json`) instead of the first, and
  resumed runs record their segments in `manifest.json`.

## 0.11.0 (2026-12-02)

### Changed

- Duo no longer depends on LangGraph, or on any package outside the Python
  standard library. The review loop was a one-node LangGraph graph; it is now
  a plain loop (`run_reviews` in `src/duo/workflow.py`) with the same behavior:
  the reviewer runs at least once and then while the run's status is
  `running`, only the documented state fields pass in and out, and the same
  `--max-turns` + 5 step bound stops a reviewer that never finishes. Install
  with a plain `pip install`; the 35 packages LangGraph pulled in are gone.
- `constraints.txt` and `scripts/update_constraints.py` are removed, and so are
  the CI jobs that tested the newest dependency versions and ran `pip-audit`:
  there are no runtime dependencies to pin or audit. Releases ship the wheel,
  the source distribution and `SHA256SUMS`. A test checks that `pyproject.toml`
  declares no dependencies and that `src/duo` imports only the standard
  library, and `scripts/release.py` refuses a wheel that declares any.
- `scripts/run_tests.py` no longer checks for LangGraph.

## 0.10.2 (2026-12-02)

### Fixed

- A Claude refusal for missing usage credits (HTTP 429 with
  `api_error_code: "credits_required"`, recorded with Claude Code 2.1.333 for
  `claude-fable-5-2`) now stops the run after one attempt with "Requested
  model needs usage credits the account does not have", instead of being
  retried as a transient failure (and possibly waiting on a retry hint).
  Other 429 responses are still retried. `docs/PARSING_INVENTORY.md` site 6
  records the case, and its line citations into `src/duo/adapters.py` are
  recomputed.

### Added

- Owner decision (2026-12-02, docs only): models that require usage credits
  are skipped, so Fable is not claimed (plan §5 step 3 closed).

## 0.10.1 (2026-12-02)

### Fixed

- `duo --help` no longer says `--allow-web` gives Copilot fetching only;
  since 0.10.0 Copilot also searches through the read-only GitHub MCP server.

### Added

- macOS Copilot, mixed-pair and zsh verification (2026-12-01, docs only;
  `docs/STATUS.md`): Copilot CLI 1.0.117 on macOS with the inspection smoke and
  confinement checks, Copilot, mixed and native pairs across plan, report,
  description and review modes, Copilot's `web_search` through the read-only
  GitHub MCP server, the two-family Copilot pair of plan §5 step 2, and the
  login-shell control under zsh: `allow_login_shell=false` kept `.zprofile`
  out, while `.zshenv` is sourced in every zsh and can still set variables in
  the reviewer's commands (`docs/SECURITY.md` now says so). The Copilot GPT
  role again made no outside read request, so F3 stays open.
- macOS follow-up (2026-12-01, docs only): Codex 0.168.0 to 0.171.0 paired
  with Claude through Copilot on macOS, native Claude `WebSearch`, and Copilot
  `--allow-web` in description and review modes, all agreed. With
  `gpt-5.3-codex` in the GPT role, Copilot 1.0.117 denied its outside `view`
  reads at tool level; its outside searches were not attempted, so F3 stays
  open for searches and for `gpt-6-luna`.
- Isolation gate, macOS candidate (a) `sandbox-exec` (plan §4 step 1, docs
  only; `docs/ISOLATION_GATE.md`): per-variant policies pass the deterministic
  battery and startup controls. Native Codex is unsupported under it with
  Duo's settings, because Codex's own Seatbelt sandbox cannot start inside
  the outer one. Claude and Copilot are supported for the recorded boundary:
  confined inspection, Copilot's `view` denied with `EACCES`, and a confined
  pair to agreement, with `CLAUDE_CODE_TMPDIR` and Copilot's cache directory
  set inside the boundary. The policy adds about 5 ms per launch. The
  separate-account candidate was skipped by owner decision, so native Codex
  has no supported macOS mechanism.
- Linux plan §8 follow-up (2026-12-02, docs only; `docs/STATUS.md`): Codex
  0.167.0 on Linux (probes identical to the macOS fixtures, `EROFS` write
  denial, smoke and bash login shell, native and Copilot-Claude pairs agreed);
  both mixed pairs in report, description and review modes; `--allow-web` with
  both mixed pairs in plan mode and Copilot pairs in description and review
  modes. 10 of 12 bounded runs agreed; two Copilot Codex + native Claude runs
  reached their turn limits with approvals intact, one after native Claude
  corrected a release number Copilot GPT took from a truncated search snippet.
  With `gpt-5.3-codex`, Copilot denied its outside `view` reads on Linux too;
  GPT search evidence stays open.

## 0.10.0 (2026-12-01)

### Changed

- CI tests macOS with Python 3.11 and 3.14 only, the oldest and newest
  supported versions; Ubuntu still tests 3.11 to 3.14. Hosted macOS runners were
  repeatedly not available, so macOS jobs were cancelled before running and
  needed reruns, which also blocked release tags.

### Added

- With `--allow-web`, Copilot reviewers can search the web (plan §7.4 step 2).
  The built-in GitHub MCP server stays on at its default read-only endpoint and
  only its `web_search` tool is offered and allowed
  (`--allow-tool 'github-mcp-server(web_search)'`); Duo selects no GitHub MCP
  tool or toolset, which would move the server to its read-write endpoint, and
  disables the other built-in servers by name. Preflight refuses unless
  `copilot mcp get github-mcp-server` reports the read-only endpoint, recorded
  in `reviewer-policy.json`. Every Copilot reply is refused as a configuration
  failure, without retry, if its stream shows an MCP tool call other than a
  read-only built-in `web_search`, an MCP server other than the search server
  that is not disabled, or, without `--allow-web`, any MCP server or tool or a
  provider-side web search. Without `--allow-web` Copilot's argv is unchanged.
  Verified live on Linux with Copilot 1.0.117 (`docs/STATUS.md`); new 1.0.117
  fixtures record the server probe and two search-enabled streams.
- Copilot search-only GitHub MCP feasibility (plan §7.4 step 1, 2026-12-01,
  Linux, docs only; `docs/STATUS.md`): with Copilot CLI 1.0.117, any GitHub MCP
  tool selection switches the built-in server to its read-write endpoint, so a
  search-only configuration keeps the default read-only endpoint and narrows it
  to `web_search` with `--available-tools` and an explicit allow rule. Seven
  live calls showed successful searches with both model families, no write tool
  on the read-only endpoint, the other read tools hidden, and no web search
  under Duo's current flags. Behavior is unchanged: built-in MCP stays disabled.

## 0.9.0 (2026-12-01)

### Changed

- The drift check (`scripts/check_drift.py`) compares each CLI with its latest
  reviewed baseline at or below the installed version, listed with SHA-256
  digests in `tests/fixtures/drift-baselines.json`, instead of the oldest
  tested fixture (plan §6, sites 11a/11b). A digest mismatch, such as a
  re-recorded but unreviewed fixture, is reported and the file is not used;
  `check_drift.py --review CLI VERSION` records a reviewed fixture after
  checking its layouts and required controls. Help comparison uses the options
  each help text defines, so an option removed but still named in prose is
  reported. Codex feature rows are compared by stage and state, and an
  unrecognized row, such as a two-column layout, is reported instead of
  dropped. A new `needs-review` result covers removals, feature state changes,
  features added enabled, unrecognized layouts, and baseline problems, even for
  a tested version.
- The weekly drift workflow decides the issue with `scripts/drift_report.py`:
  every result other than `compatible`, and missing or unreadable results from
  either platform, open or update the issue; it closes only when every CLI is
  compatible on both platforms. A check job that no hosted runner picked up is
  reported as `not run` instead of missing results: it comments on an open
  issue but neither opens nor closes one. The first scheduled run (2026-11-30)
  opened an issue only because the macOS job waited 15 minutes without a runner
  and was cancelled; all three CLIs were compatible on Ubuntu.

- Retry decisions come from one table of failure categories (plan §6, step
  4), recorded as `category` in `attempt_failed` events, instead of from each
  error's wording. Claude's result `subtype` and `api_error_status` (401/403
  authentication, 404 model, 429 and 5xx transient, other 4xx a rejected
  request) and Codex's usage-error exit (2, before any event) decide before
  the wording does. Output not in a recorded format — a Copilot stream without
  its terminal `result` event, an assistant message with unrecorded fields or
  phase, or a malformed Claude stream — is retried once instead of up to
  `--max-attempts`, then stops the run with a hint that the CLI's format may
  have changed. Retry-after delays apply only to failures that may not recur.

### Added

- `scripts/smoke_inspection.py --login-shell` also plants zsh startup files
  (`.zprofile`, `.zshenv`) beside the bash ones and accepts zsh as the executed
  shell (plan §8): a login-file sentinel (`.bash_profile` or `.zprofile`) in the
  command environment fails the check, `.bashrc` and `.zshenv` are
  informational, and each sentinel is reported with its file and whether its
  shell ran. `ZDOTDIR` is removed from the probe's environment. Previously any
  shell other than bash made the check inconclusive. Sentinel names now carry
  their file (`DUO_SMOKE_BASH_PROFILE_…`, `DUO_SMOKE_ZPROFILE_…`).
- macOS native verification (2026-11-28, docs only; `docs/STATUS.md`): Codex
  0.164.0–0.166.0 and 0.168.0–0.172.0 with native pairs, the login-shell
  control on 0.172.0 with Homebrew bash, and the 0.5.0–0.8.2 features
  (context files, Claude stream records, verdicts, `--resume`, a native panel,
  `--allow-web` in plan mode). zsh was not exercised: Codex runs the account's
  login shell, which is bash on the test Mac. No Copilot calls.
- `scripts/smoke_inspection.py --evidence-dir DIR` saves sanitized evidence
  before the temporary files are removed, also when a check fails (plan §8):
  each attempt's argv and working directory, its tool events, its exit status
  or error, and an outcome for every outside file. Outcomes now come from the
  recorded evidence: accessed, denied (only when a tool or OS denial of a
  request naming the file is recorded), requested, not attempted, or unknown
  (an incomplete stream, or a broader request that could have reached the
  file). Confinement output previously reported only "READ" or "not read".
  A relative wildcard with no fixed part, such as `**/*`, counts as a search
  of the repository rather than of its parent directory.
- Copilot live verification (2026-12-01, Linux, docs only;
  `docs/STATUS.md`): Copilot CLI 1.0.117 with `gpt-6-luna` and
  `claude-sonnet-5.5` passed the inspection and confinement smoke and agreed in
  a bounded run in 3 turns; both models' final answers were taken from live
  streams under the final-answer contract. Native Codex 0.168.0, 0.169.1,
  0.170.0, 0.171.0 and 0.172.0, each paired with Claude through Copilot
  1.0.117, passed the inspection smoke and agreed in bounded runs in 3 turns.
- Isolation gate, Copilot cell (plan §4 step 1, 2026-12-01, docs only;
  `docs/ISOLATION_GATE.md`): rerun after the quota reset under Linux
  bubblewrap. Confined authenticated calls completed, Copilot's own `view` tool
  could not see the outside canary or the escape symlink that it reads
  unconfined, and a confined Copilot pair agreed. The cell changes from
  unevaluated to supported for the recorded boundary; no isolation profile is
  implemented.
- Copilot 1.0.117 fixtures (`tests/fixtures/copilot-1.0.117`): probes and
  three event streams from the 2026-12-01 live run, replayed offline with the
  final-answer contract's mutation cases, and a reviewed drift baseline. GPT
  tool-calling messages in 1.0.117 carry no `phase` (1.0.95 sent
  `"commentary"`).

### Fixed

- Copilot replies are accepted only under a final-answer contract (plan §6,
  site 9): the answer must be the last assistant message and the stream's only
  final candidate, with an empty `toolRequests` list present; a phased stream
  must mark it `final_answer`; no assistant message, new turn, user message, or
  tool event may follow it; and successful `result` events must follow it, with
  none unsuccessful or earlier. Previously a later message could replace the
  answer, and a Claude-model tool call whose `toolRequests` field was renamed
  could be accepted as a review. Both recorded Copilot 1.0.95 streams still
  yield their recorded answers. Exercised live with Copilot 1.0.117 on
  2026-12-01 (`docs/STATUS.md`).
- Version checks parse each CLI's own version line (plan §6, sites 3a, 3b
  and 12): the first line of `--version` output must be exactly
  `codex-cli X.Y.Z`, `X.Y.Z (Claude Code)`, or `GitHub Copilot CLI X.Y.Z`, and
  no other version may appear in the output. Previously any single `X.Y.Z` was
  accepted, so output naming another program's version could pass the range
  check, and native output was checked only in its first 200 characters.
  Pre-release and build-tagged versions now refuse as unparseable, even with
  `--allow-untested-cli`. The drift check and `scripts/record_fixtures.py` use
  the same parser, so the recorder no longer writes fixtures for a misread
  version.
- The fixture recorder (`scripts/record_fixtures.py`) replaces identifiers by
  key, not only by wording (plan §6, step 5): in Claude and Copilot streams
  every value under a key ending in `Id` or `_id` becomes a per-stream
  placeholder that keeps correlations, and free text is scrubbed for request
  IDs and provider identifier shapes. Previously Copilot streams kept such
  values; the two recorded Copilot 1.0.95 streams still held a GitHub request
  ID and provider message, response and tool-call IDs, and have been
  re-sanitized. Tests now reject unreplaced identifiers in any recording and
  require every committed fixture to be unchanged by the current recorder.
  A new `record_fixtures.py rejection` command records each CLI's
  unknown-option rejection, which is now replayed as a one-attempt failure.
- The README's "Models used in live runs" row still listed Copilot `gpt-5.4`,
  which Copilot has refused for the recorded account since 2026-10-21, and
  omitted `gpt-6-luna` and `gpt-5.3-codex` (plan §5, step 1). It and the
  STATUS model list now separate the models offered at the last probe
  (2026-11-23), earlier successes, and refusals, and the Copilot examples use
  `claude-sonnet-5.5` instead of `claude-opus-5.5`, which that account is not
  offered.

## 0.8.3 (2026-11-26)

### Changed

- Codex CLI 0.168.x to 0.172.x are tested and accepted (0.162.1 to 0.172.x),
  validated on Linux with native pairs. Duo's disabled features stay off and
  the empty-home MCP list stays empty in every version. New `exec` flags
  `--trust` (0.169, persists project trust even with `--ephemeral`) and
  `--remote` (0.171) are never passed by Duo; a test asserts this.

## 0.8.2 (2026-11-25)

### Changed

- Native Codex invocations now pass `allow_login_shell=false`: on Linux/bash,
  the reviewer's command shell no longer runs the login profile (plan §7.2,
  demonstrated with Codex 0.171.0). The non-login shell still sources `.bashrc`
  in that probe, so variables set there can still enter.

## 0.8.1 (2026-11-25)

### Fixed

- Refuse ambiguous CLI version output: `verify_version` now rejects text that
  contains more than one distinct `X.Y.Z` triple, and Copilot preflight now
  validates the full `--version` output while preserving the first line as the
  recorded version string.
- Refuse ambiguous Codex feature listings during control verification: duplicate
  feature rows now fail closed, rows whose state token is not exactly `true` or
  `false` are rejected, and feature rows with unknown middle-column layout are
  rejected instead of being accepted by first/last-token parsing.
- Refuse Copilot reply streams that do not contain a successful terminal
  result: `copilot_reply` now requires at least one
  `{"type":"result","exitCode":0}` event before accepting any assistant JSON
  reply content.

## 0.8.0 (2026-11-25)

### Added

- Optional reviewer rosters (`--reviewer ID:KIND:BACKEND:MODEL[:EFFORT]`) for
  N-reviewer document panels, including roster-order scheduling, per-member
  backend/model dispatch, and unanimous agreement semantics.
- Diversity classification for every roster (including the default pair), with
  factual warnings for identical models, same-family concentration, and unknown
  families. Classification and warnings are recorded in JSON summaries and
  `reviewer-policy.json`.
- Verdict schema **1.2** for panel runs, including roster member kind/effort,
  `unanimous-roster-approve-same-subject`, and agreement hashes
  (`roster_sha256`, `policy_sha256`), plus panel fixtures and gate coverage.
- Checkpoint schema **2** for panel runs, with roster/policy hashes validated
  on load and enforced before any resumed model call.

### Changed

- `--start` now validates against the active roster (default pair or explicit
  panel roster) instead of argparse choices.
- Missing `--codex-model`/`--claude-model` and invalid `--start` values are now
  run errors (exit 1) instead of argparse usage errors (exit 2).
- `examples/check_verdict.py` now validates panel verdicts with
  `--rule unanimous-roster-approve-same-subject` and optional
  `--roster-sha256` pinning while preserving pair fail-closed behavior.

## 0.7.0 (2026-11-24)

### Added

- `duo --resume RUN_PATH` recovers interrupted document reviews from durable,
  validated checkpoints, preserving work and budgets while requiring fresh
  approvals. Earlier audit-only runs and terminal runs cannot be resumed.
- Verdict schema 1.1 records `approval_epoch` in verdict decisions, with a
  matching update to the reference gate in `examples/check_verdict.py`.
- `duo-clean` protects paused recoverable runs and unreadable checkpoints;
  `--include-recoverable` explicitly includes them in abandonment/deletion.

## 0.6.0 (2026-11-23)

### Added

- `--answer TEXT` paired with `--source-run PATH` to answer a completed blocked
  run in a fresh review. Source identity, question, answer, and blocked/current
  document hashes are recorded in the new manifest; task and criteria must match
  exactly, both approvals start fresh, and the source is never modified.
- Versioned `verdict.json` audit artifacts for external gates, with subject and
  fixed-input hashes, reviewer agreement bindings, and persistent structured
  findings with stable IDs, severity, locations, and role-owned dispositions.
  Schema 1.0 and valid/invalid fixtures ship with the implementation; the stdlib
  `examples/check_verdict.py` demonstrates fail-closed CI consumption.
- Model-response contract: reviewers now return required `findings` and
  `finding_updates` arrays (empty when unused). Each reviewer must reconcile its
  own open findings against the inspected subject before approving.

### Fixed

- Correct the `--max-prompt-bytes` help text, which still described the
  524,288-byte default as an interim value pending an owner decision; the
  default was ratified by the owner on 2026-11-23 (see the 0.5.0 entry).

## 0.5.1 (2026-11-23)

### Added

- Offline HTML agreement reports from stored audit records, including Duo 0.5.0
  runs: reviewer roster, outcomes, approval hashes, full review timeline with
  collapsible revision diffs, and context metadata. Render with
  `duo --render-report RUN_DIR [--report-output PATH]`, without task or model
  arguments. Reports are deterministic, escape record text, and use embedded
  CSS with no JavaScript, links, or external assets.
- Best-effort automatic `report.html` on terminal results and CLI error or
  interruption paths when a run manifest exists, even before the first turn
  completes. Report failures warn without changing
  review outcomes or existing artifacts; missing snapshots are noted, and
  unfinished stored states are labeled interrupted. Agreement semantics unchanged.

## 0.5.0 (2026-11-23)

### Changed

- Add repeatable `--context-file`: one-time capture of regular UTF-8 files,
  rejecting document aliases and recognized credentials before saving or calls.
  Enforce a 64 KiB aggregate limit; store exact bytes, labels, source paths,
  order, and hashes in private context audit artifacts. Both reviewers receive
  labeled untrusted captures on every turn/retry; separately inspected files
  remain mutable and are not snapshotted. Detection is best-effort.
- Add `--max-prompt-bytes` with a **512 KiB (524,288-byte) default, ratified
  by the owner on 2026-11-23**. Compatibility change (owner-approved): this
  finite ceiling narrows compatibility versus 0.4.6, which has no combined
  limit, so it can reject inputs that 0.4.6 accepted. The measured basis for
  the ratified value: measurements on 2026-11-23 across seven recorded runs
  found a maximum of 150,232 bytes (`run-1q3qeibv`), followed by 109,987 and
  93,278; fixed inputs peaked around 79 KB. The ratified default accepts all
  measured cases with at least 3.4x margin.
  Check fixed inputs for both backends before startup calls and complete
  prompts before every review call, including diffs, history, context, retry
  feedback, delimiters, and Copilot's schema wrapper. Record overflow without
  truncation or retry, retaining the last accepted document and snapshot.
- Add a bounded saved-diff/test-output code-review example and context/budget
  regression tests (250 tests pass overall). Bytes are not token counts or
  guaranteed model capacity. Bounded synthetic native live attempts captured
  identical context bytes/hashes, but Codex routing failed and Claude timed
  out before a completed review in isolated CLI homes without logins. The
  coordinator subsequently ran the shipped example with the installed package
  and real CLI logins on Linux: `run-qr36s0ac` (2026-11-23) agreed in 3 turns,
  with both context hashes matching their source files. Native reviewers were
  Codex `gpt-6-astra` via codex-cli 0.171.0 and Claude `claude-sonnet-5-5` via
  Claude Code 2.1.330; `--allow-untested-cli` records the out-of-range Codex
  version as untested evidence, not range support. macOS remains unverified.
  See `docs/STATUS.md` for versions, bounds, measurements, and outcomes.

- Native Claude now emits `stream-json --verbose` into each attempt's raw audit
  log, retaining tool requests, inputs, emitted results and denials even on
  failure or interruption. Only an unambiguous successful terminal result at
  exit zero supplies the validated review. Attempt metadata distinguishes
  process outcome, completion, payload validation, and absent versus reported
  usage; existing limits and sanitized failure classification remain enforced.
- Require stream options in preflight/drift checks; update fixture sanitization
  and smoke denial extraction. Add Linux Claude Code 2.1.330 discovery fixtures
  covering Read, Glob, Grep, WebSearch, WebFetch, denials and turn-limit failure,
  plus fresh restricted probes and timed-out adapter captures. Document exact
  provenance and omissions: web counters are not tool evidence, and emitted
  results do not constitute complete file/page archives.
- Retire Python 3.10 (owner decision, 2026-11-23; plan §7.3): `requires-python`
  is now `>=3.11`, the CI matrix covers Python 3.11–3.14, and
  `constraints.txt` was regenerated for 3.11–3.14. Python 3.10 reached end of
  life in October 2026; package metadata now refuses installation on it.

### Fixed

- Bound Claude stream JSON nesting before parsing: each stream line's
  container depth is checked iteratively (string- and escape-aware) against a
  128-level limit and rejected as invalid stream data before `json.loads`
  runs. Python 3.14's parser no longer raises `RecursionError` for the deeply
  nested line that rejection previously relied on, so on 3.14 such a line
  surfaced as a non-terminal event instead of an invalid stream; the explicit
  bound restores the rejection on every supported Python, with the
  `RecursionError` catch retained as a backstop. Three tests added (253 pass
  overall).

## 0.4.6 (2026-11-23)

### Changed

- Correct security documentation and policy records to distinguish supplied
  restrictions, advertised options, selected metadata checks, and historical
  behavior tests, including Codex write denials and probe credential context.
  Correct Copilot GPT confinement coverage and explain model-provider exposure
  without web and incomplete file/web audit evidence. Missing live evidence and
  the Claude audit improvement remain open; restrictions and probes are unchanged.

### Fixed

- The offline test runner discovers `tests/` relative to its own location from
  any working directory and rejects zero discovered tests, while retaining
  failure on errors, failures, skips, and missing LangGraph. Correct and align
  the documented commands; checks still use the installed package without
  adding `src/`. CI already used the correct `tests/` working directory, so this
  fix does not imply historical CI ran zero tests.
- Native fixture probes now use production preflight's restricted environment,
  including the temporary Codex home, and match Claude managed-configuration
  check ordering. Document permitted authentication and existing fixture provenance.
- Credential checking avoids repeated suffix scans for OpenAI- and JWT-shaped
  near-matches and repeated document searches for known credentials, including
  distinct values.
- The credential-scan growth test tolerates scheduling noise with more timing
  repetitions and a pooled fourfold growth check in place of per-step checks.
  A fitted log-log slope replaces the endpoint ratio to reject quadratic growth,
  retaining all input cases and sizes and the five-second scan limit.
- Reviews that finish validation after the run deadline now stop with a
  time-limit outcome, preserving the previous document and approvals.

## 0.4.5 (2026-11-10)

### Changed

- Codex CLI 0.167.x is tested and accepted (0.162.1 to 0.167.x), validated on
  macOS. `exec --help` is unchanged; its new features are all off by default, and
  `deferred_tool_world_state` became stable and on.

### Fixed

- On macOS 27, Duo refused native Claude Code and Copilot reviewers with
  "preferences policy detected or unreadable": `defaults read` now reports a
  missing domain as `Domain '…' not found.` instead of `Domain … does not
  exist`. Both wordings are accepted; any other result still stops setup.

### Added

- `examples/search_literature.sh`: find the most relevant literature on a
  subject (reviews, foundational and recent papers, books) with `--allow-web`,
  confirmed against DOI, arXiv, or ISBN records, with BibTeX for confirmed
  entries. Native CLIs by default; `BACKEND=copilot` keeps reviewers inside the
  folder. Its companion `search_literature_instructions.txt` replaces report
  mode's repository-evidence checklist with one for web sources, and each subject
  gets its own report, named from the subject and its hash.

## 0.4.4 (2026-11-02)

### Changed

- Codex CLI 0.165.x is tested and accepted (0.162.1 to 0.165.x). `exec --help`
  is unchanged; of its new features only `prediction_preserve_parent_tools` is on
  by default, and `reasoning_effort_override` became stable and on.
- Codex CLI 0.166.x is tested and accepted (0.162.1 to 0.166.x). `exec --help`
  is unchanged; of its new features only `plugin_discovery_prefetch` is on by
  default, and plugins stay disabled.

## 0.4.3 (2026-10-28)

### Added

- `examples/improve_codebase.sh`: plan improvements to a codebase in one run
  with native CLIs, starting from `review_codebase.sh`'s findings when present.
- `scripts/smoke_inspection.py --allow-untested-cli` validates a new CLI before
  extending the supported version range.

### Changed

- Codex CLI 0.164.x is accepted after compatibility validation on Linux. Added
  probe and response fixtures; control checks replay every recorded Codex minor
  version. Live verification on macOS remains pending.

### Fixed

- Copilot CLI 1.0.103 and later work again. They replaced `--no-remote` and
  `--no-remote-export` with `--sync-session`, so Duo refused them as lacking
  required options; it now passes `--sync-session=off` when the installed CLI
  offers it, and the old flags otherwise. `reviewer-policy.json` records which.
- Copilot's required options are matched as whole names in its help, so one
  option can no longer be satisfied by a longer one (`--mode` by `--model`).

## 0.4.2 (2026-10-21)

### Added

- `examples/review_codebase.sh`: review a codebase for bugs in one run with
  native CLIs.
- Release tooling: `scripts/release.py` builds and checks the release files
  from a clean clone, and a tag-triggered workflow attaches them with
  build-provenance attestations to a draft release.

### Changed

- Codex CLI 0.163.x is tested and accepted (0.162.1 to 0.163.x). Its new
  features are all under development and off by default.

### Fixed

- `constraints.txt` pins `certifi` 2026.10.19, which fixes PYSEC-2026-4320, and
  the newest releases of the other dependencies (LangGraph 1.2.16).
- `scripts/record_fixtures.py` lists Codex MCP servers with an empty
  `CODEX_HOME`, as preflight does, so servers in your own Codex configuration no
  longer end up in fixtures.

## 0.4.1 (2026-10-14)

### Fixed

- Copilot runtime cleanup skips symbolic links in attempt and cache directories,
  preventing deletion outside the audit directory.
- Reviewer processes are stopped and reaped when resource monitoring or prompt
  writer startup fails.
- Input files must be regular files and are read with a 1 MiB bound, preventing
  named pipes from hanging startup and oversized files from exhausting memory.
- The Git-root test no longer depends on the host temporary directory having no
  Git ancestors.

## 0.4.0 (2026-10-14)

### Added

- `--allow-web` (experimental, off by default) gives reviewers web search and
  page fetching: Codex's live web search, Claude Code's `WebSearch` and
  `WebFetch`, and Copilot's `web_fetch`. It lets prompt injection send data out;
  see "Web access" in `docs/SECURITY.md`.
- `examples/scientific_research_pipeline.md`: using Duo at each stage of a
  research project, from observations to a paper with confirmed references.

### Fixed

- `reviewer-policy.json` now lists every variable Copilot receives, including
  the settings Duo sets for it (`COPILOT_HOME`, `COPILOT_ALLOW_ALL`, and others),
  not only the ones it inherits.

## 0.3.1 (2026-10-14)

### Fixed

- Copilot again receives `GH_HOST`, which selects a GitHub Enterprise host. The
  restricted reviewer environment in 0.3.0 passed only `COPILOT_GH_HOST`, so with
  `GH_HOST` alone Copilot authenticated against github.com instead.

## 0.3.0 (2026-10-13)

### Changed

- Reviewer CLIs and their setup probes no longer inherit Duo's whole
  environment. They receive only what they need to run and log in (home, path,
  user and locale, temporary and XDG directories, the session bus, proxy and
  certificate settings, and each CLI's own variables); Copilot gets only the
  token it uses. Cloud credentials, other tools' tokens, the SSH agent, and
  `NODE_OPTIONS` are dropped.

### Added

- `--pass-env NAME` passes an additional environment variable to reviewer CLIs.
  Each run's `reviewer-policy.json` records the variable names every CLI
  received, never their values.

## 0.2.1 (2026-10-13)

### Fixed

- `--output` rejected `.git` only by its exact name, so on macOS, whose file
  systems usually ignore case, `--output .GIT/report.md` could write inside the
  repository's Git directory. Names are now compared case-insensitively.
- `--output` naming a directory now fails with a clear message instead of
  `[Errno 21] Is a directory`.
- `duo.__version__` reported 0.1.0; it now reads the installed package version.

## 0.2.0 (2026-10-13)

### Added

- Document modes (experimental): `--mode report`, `description`, or `review`
  makes the reviewers produce that document instead of a plan, each with its own
  review checklist and default file (`report.md`, `description.md`, `review.md`).
  The default `plan` mode sends exactly the prompt it always has.
- `--instructions-file` replaces the mode's review checklist with your own; the
  review protocol (read-only inspection, complete revisions, repository text
  treated as material) stays fixed.
- `--output` saves the document at another path inside the repository. Reviewers
  are told that this file is Duo's output, not material to describe.
- The mode, custom instructions, and document path are recorded in each run's
  `manifest.json`.

## 0.1.0 (2026-10-13)

First release: a single-user command-line tool in which Codex and Claude take
turns reviewing `plan.md` until both approve the same version.

### Workflow

- LangGraph review loop: an absent plan is drafted, every validated revision is
  published atomically and clears both approvals, and a run succeeds only when
  both reviewers approve the same unchanged plan.
- Reviewers can run natively (Codex CLI, Claude Code) or through GitHub Copilot
  CLI, in any combination.
- Exit codes and a `--json` summary distinguish agreement, setup or reviewer
  failure, a reviewer needing a decision, and exhausted turn or time budgets.
- `--show-conversation` prints each accepted review and plan diff.

### Safety controls

- Reviewers run read-only. Preflight verifies each CLI's inspection controls
  (sandbox, disabled hooks, MCP servers, plugins, and web access) before any
  review and stops when one is missing or ineffective.
- Only tested CLI versions run by default; `--allow-untested-cli` runs others as
  experimental, still subject to every control probe.
- Responses that introduce a credential (private keys and common API-token
  formats) are rejected and retried without the value.
- SIGTERM and SIGHUP stop the reviewer and everything it started; a lock per
  repository excludes concurrent runs; external edits to `plan.md` are detected.
- Output, run-storage, and 1 MiB input limits are enforced while reviewers run;
  `duo-clean` removes old audit runs.

### Compatibility and evidence

- Tested CLIs: Codex 0.162.x from 0.162.1, Claude Code 2.1.x from 2.1.296,
  Copilot CLI 1.0.x from 1.0.95; Python 3.10 to 3.14 on macOS and Linux.
- CI on Ubuntu and macOS installs the wheel and sdist with `constraints.txt`;
  a weekly drift check compares installed CLIs with recorded fixtures.
- Live runs on macOS and Linux; all four native/Copilot backend combinations
  verified live on Linux.
- Confinement tested on Linux: Claude Code and Copilot refused file reads and
  searches outside the repository; native Codex does not confine reads.

### Known limitations

- No isolation profile. Use Duo only on trusted repositories; native Codex can
  read any file your user can read, and reviewer CLIs inherit your environment.
  See `docs/SECURITY.md`.
- Mixed native/Copilot reviewer pairs are verified live on Linux only.
- Reviewer agreement is not proof that a plan is correct.
