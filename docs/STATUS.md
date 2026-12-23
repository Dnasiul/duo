# Status and handoff

Where Duo's production readiness stands, and how to continue on a Linux machine.
Written 2026-10-13 at commit `c5886a7`; Linux live results and the 0.1.0, 0.2.0,
0.2.1, and 0.3.0 releases added the same day; 0.3.1, 0.4.0, and 0.4.1 on
2026-10-14; 0.4.2 on 2026-10-21; 0.4.3 on 2026-10-28; 0.4.4 on 2026-11-02; later
releases are listed under "Done". `plan.md` is the improvement plan after 0.8.3
(revised 2026-11-26); the production plan it replaced is `git show 918d2c5:plan.md`. This page records progress.

## Done

| Area | Where |
| --- | --- |
| Codex CLI 0.173.x to 0.179.x (2026-12-23, released in 0.12.3): `TESTED_VERSIONS` accepts Codex 0.162.1 to before 0.180.0; probes, write denial, inspection smoke and a live native pair passed on Linux for the newest patch of each minor version; fixtures and drift baselines added; the fixture recorder also replaces paths on mounted drives | "Codex 0.173.0 to 0.179.0 compatibility validation" below; `src/duo/policy.py`, `tests/fixtures/` |
| Codex subagent fix (2026-12-22, released in 0.12.2): found while reviewing Codex 0.173 to 0.180 offline. Real CLIs ran Duo's exact `exec` arguments against a fake Responses API in a network namespace with only loopback (no model calls), all 23 releases tried from 0.162.1 to 0.180.0: with `multi_agent` and `multi_agent_v2` reported false, `gpt-6-astra` was still offered `spawn_agent`, and a subagent ran on another model (`gpt-6-luna`); on 0.172.0 and 0.179.0 five more GPT-6 models were offered it and `gpt-5.5` was not. The subagent kept the read-only sandbox. Fixed with `agents.enabled=false` in `CODEX_OVERRIDES` and `refuse_codex_subagents` (`docs/PARSING_INVENTORY.md` site 21); rerun with the fixed options, no version offered the tools and a forced call started nothing. In every version, shell writes (repository, outside, home, `CODEX_HOME`), an escalated command, `apply_patch` and a loopback connection from the sandbox were refused, and an unknown `-c` key was refused; planted Claude and Codex memory files did not reach the model, but `$CODEX_HOME/AGENTS.md` did (now documented). No subagent event appears in 33 saved live Codex logs, which is not proof for versions before 0.176.0. 0.180.0 turns on `statsig_gates` (possibly remote feature control; not testable offline). Live on Linux from a clean install of `a03cfb7` (Codex `gpt-6-astra` on 0.172.0, Claude `claude-sonnet-5-5` on 2.1.356): `run-7vpx11q_`, whose task asked for a subagent if a tool for one was offered, agreed in 3 turns / 3 attempts; the service accepted the override, Codex's events show file reading and searching only, only `plan.md` was created, and the gate passed. The service's model list gives `gpt-6-astra` `multi_agent_version` `v2`, the model-selected tools this fix removes; no live control run without the fix was made. Tested ranges unchanged; not run live on macOS. Evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-22-linux-codex-offline-review/` and `~/sim/Tests/DUO/duo-evidence/2026-12-22-linux-codex-subagent-fix/` | `src/duo/policy.py`, `src/duo/adapters.py` |
| Code review fixes (2026-12-22, released in 0.12.1): diff review and its gate see changes to submodules Git is configured to ignore; a base that is not an ancestor of the head and an existing nonblank review document are refused; an ignored SIGHUP (`nohup`) stays ignored; unpaired surrogates and too deeply nested replies are retried; `duo-clean` tolerates files and runs that vanish during its scan; CI tests macOS when code is renamed to `.md`. Not addressed: edits hidden by `assume-unchanged`/`skip-worktree`, changes that remove a credential (refused), and background processes left by a reviewer CLI that exits normally. Live on Linux from a clean install of `e1ec7d0` (Codex `gpt-6-astra` on 0.172.0, Claude `claude-sonnet-5-5` on 2.1.355): a base diverged from the head and an existing `diff-review.md` were refused before any call; `run-do8lrlsv`, started with `nohup` and sent SIGHUP during its first review, continued and agreed on `Assessment: accept` in 3 turns / 3 attempts, and the gate passed with `--repo`. The submodule, malformed-reply and `duo-clean` fixes are covered offline only. The machine's installed Codex, 0.179.0, is outside the tested range (before 0.173.0), so 0.172.0 was installed separately; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-22-linux-diff-review-fixes/` | `src/duo/diffs.py`, `src/duo/cli.py`, `src/duo/cleanup.py`, `CHANGELOG.md` |
| Fable check (2026-12-02, plan §5 step 3): native Codex `gpt-6-astra` + Claude `claude-fable-5-2` on Claude Code 2.1.333, Linux (`run-_3csqd1e`): Codex's first turn completed; both Claude attempts were refused with HTTP 429, `api_error_code: "credits_required"`, `api_error: "model_requires_usage_credits"` ("You're out of usage credits"), cost $0, so the run stopped with an error. Claude Code accepted the ID (its start event names `claude-fable-5-2`; an unknown model is a 404). Owner decision: models that require usage credits are skipped, so Fable is not claimed. Duo categorizes every Claude 429 as `transient` and retried this refusal once; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-fable/` | `plan.md` §5 |
| LangGraph dependency removed (2026-12-02, owner request): the one-node LangGraph graph (a `review` node looping on itself while the status is `running`, invoked with `recursion_limit = max_turns + 5`) is replaced by `run_reviews` in `src/duo/workflow.py`, a plain loop with the same semantics: the reviewer runs at least once, then while the status is `running`; only State fields pass in and out; the same step bound raises `RunError`. Duo now uses only the standard library: `pyproject.toml` declares no dependencies, `tests/test_dependencies.py` checks the declaration and every `src/duo` import, and `scripts/release.py` refuses a wheel with `Requires-Dist`. `constraints.txt`, `scripts/update_constraints.py`, and the CI newest-dependency and `pip-audit` jobs are removed by owner decision; releases ship the wheel, sdist and `SHA256SUMS` | `src/duo/workflow.py`, `tests/test_dependencies.py`, `scripts/release.py` |
| Diff review mode (2026-12-02, released in 0.12.0, owner request: plan §10 route 3, a read-only first step toward build mode): `--mode diff-review --base REV [--head REV]` reviews one fixed Git change, captured by `src/duo/diffs.py` with `git diff-tree` (pinned options, no user/system Git config) and bound by its SHA-256 into the config and checkpoint; the head must be checked out with clean tracked files, rechecked each turn and on resume; empty, binary, submodule, non-UTF-8, over-1-MiB and credential-bearing changes are refused before any call; the review's first line states `Assessment: accept` or `Assessment: changes requested`, enforced on revise and approve; verdict schema 1.3 (`change`, `assessment`; `src/duo/schemas/verdict-1.3.json`); the reference gate refuses diff verdicts without `--diff-base`/`--diff-head`, recomputes hashes with `--repo`, and passes only `accept`; panels, `--answer` and `--skip-git-repo-check` refused for now. 18 tests in `tests/test_diff_review.py` with real Git repositories (git 2.34.1, Linux); `docs/PARSING_INVENTORY.md` sites 18-20. Live on Linux (2026-12-02, Duo at `c260998`, native pair `gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.333): a review of `190ac60..8792b0a` (the checkpoint hardening, 14 files, 59,600-byte diff) agreed in 3 turns / 3 attempts (`run-su50535c`) on "Assessment: changes requested", reporting one High problem: a legacy checkpoint upgrade could rebuild too few failures when an earlier attempt's failure was saved but never logged. Reproduced and fixed (see the hardening row). The gate recomputed both hashes in the clone and failed on the assessment as designed, and refused the verdict without `--diff-base`/`--diff-head`; `report.html` script-free; only `diff-review.md` was written. Evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-diff-review/` | `src/duo/diffs.py`, `src/duo/cli.py`, `src/duo/verdicts.py`, `examples/check_verdict.py`, `tests/test_diff_review.py` |
| Checkpoint and resume hardening (2026-12-02, released in 0.12.0): checkpoint schema 3 (default pair) and 4 (panels) add `failures_current_turn`, so failure-category retry limits survive a resume within the turn (`Journal.exhausted_failure` ends an exhausted turn without a call), and `finalized`, set only after `result.json` (or a setup `error.json`) and `verdict.json` are written and the run directory is synced; `--resume` finishes an unfinalized terminal run without reviewer calls and `duo-clean` protects it; a missing document is recorded as `null` rather than the empty-file digest; schemas 1 and 2 are upgraded on resume from their event history, refusing the ambiguous empty-digest case and any reserved attempt in the current turn without a recorded outcome (a gap found by the first live diff review, below, and fixed with a regression test); the verdict and report read reviewer versions from the last resume segment. 546 offline tests (9 new in `tests/test_resume.py`, plus cleanup and panel cases). Residuals: 0.11.0 and earlier cannot resume schema 3/4 checkpoints (`docs/RUNBOOK.md`); after a failed final write, recovery leaves that attempt's `error.json` beside the final `result.json` (verdict and report show the final outcome); not yet run live | `src/duo/checkpoints.py`, `src/duo/cli.py`, `src/duo/workflow.py`, `tests/test_resume.py` |
| Linux Codex 0.167, mixed pairs, web and F3 (2026-12-02, plan §8): Codex 0.167.0 probes, write denial, smoke and login shell, native and Copilot-Claude pairs agreed; both mixed pairs in report, description and review modes; `--allow-web` with both mixed pairs and with Copilot pairs in description and review modes (10 of 12 bounded runs agreed, two turn limits with approvals intact); Copilot denial of `gpt-5.3-codex`'s outside `view` reads | "Linux Codex 0.167, mixed pairs, web and F3" below |
| macOS Codex 0.168–0.171 with Copilot, web and F3 follow-up (2026-12-01, plan §8): Codex 0.168.0–0.171.0 paired with Claude through Copilot (all agreed), native Claude `WebSearch`, Copilot `--allow-web` in description and review modes, and Copilot denial of `gpt-5.3-codex`'s outside `view` reads | "macOS Codex 0.168–0.171 with Copilot, web and F3 follow-up" below |
| macOS Copilot, mixed-pair and zsh verification (2026-12-01, plan §8, §5 step 2): Copilot 1.0.117 smoke with confinement checks, Copilot, mixed and native pairs in all four modes (16 of 17 runs agreed, one turn limit), Copilot web search through the read-only GitHub MCP server, the macOS two-family Copilot pair, and the login-shell control under zsh (`.zprofile` excluded, `.zshenv` sourced). F3 GPT evidence still model-level | "macOS Copilot, mixed-pair and zsh verification" below |
| macOS native verification (2026-11-28, plan §8): Codex 0.164.0–0.166.0 and 0.168.0–0.172.0 on macOS 27.2.1 arm64 with version probes, deterministic write denial, inspection and confinement smoke, and a bounded native-pair run each; login-shell probe on 0.172.0 with Homebrew bash (zsh not exercised); context files, Claude stream records, verdicts, `--resume`, a native panel, and `--allow-web` in plan mode. No Copilot calls | "macOS native verification" below |
| Isolation gate, macOS `sandbox-exec` candidate (2026-12-01/02, plan §4 step 1): inventory, per-variant policies, deterministic battery and startup controls pass; native Codex UNSUPPORTED with Duo's settings (nested Seatbelt refused, every command `EPERM`; read-only state fails at initialization); Claude and Copilot SUPPORTED for that boundary on 2026-12-02 (confined inspection, Copilot `view` `EACCES`, a confined pair agreed; `CLAUDE_CODE_TMPDIR` required; Claude's login exposes the login Keychain) | `docs/ISOLATION_GATE.md`, "macOS candidate (a): sandbox-exec" |
| Isolation feasibility gate (2026-11-25, plan §4 step 1 only): Linux bubblewrap battery passed; native Codex with writable `~/.codex` and native Claude completed an authenticated Duo run to agreement; read-only Codex state failed with `EROFS`; Copilot preflight/battery passed but matched confined/unconfined requests hit HTTP 402 `quota_exceeded` (rerun 2026-12-01 after the quota reset: confined calls completed, Copilot's `view` tool was refused by the boundary, and a confined Copilot pair agreed); macOS unevaluated. No opt-in profile implemented | [Gate record, boundary/verdict matrix, exact failures, macOS protocol and revised effort estimate](ISOLATION_GATE.md) |
| Reviewer panels (0.8.0, plan §13): optional roster-defined N-reviewer panels, unanimity on one subject, diversity classification/warnings, verdict schema 1.2 + panel gate rule/hash checks, checkpoint schema 2 + roster hash validation | `src/duo/models.py`, `src/duo/workflow.py`, `src/duo/cli.py`, `src/duo/diversity.py`, `src/duo/verdicts.py`, `src/duo/checkpoints.py`, `examples/check_verdict.py`, `tests/test_panels.py` |
| Persistent checkpoints (0.7.0, plan §12): explicit recovery, durable attempt reservations and publication intents, fresh approval epochs, protected cleanup | `src/duo/checkpoints.py`, `src/duo/workflow.py`, `src/duo/cli.py`, `src/duo/cleanup.py`, `tests/test_resume.py`; "Persistent checkpoints" below |
| §7.1 snapshot-order test canonicalizes the source path in its read filter (`50705f5`, test-only): production `load_blocked_source` resolves the source run directory before reading snapshots, but the test collected mocked `read_input` calls by comparing each call's parent with the unresolved temporary-directory path, which collects nothing on macOS where the temp directory sits behind the `/var` → `/private/var` symlink (CI run 45282241475 failed all four macOS legs at that assertion while the answer run itself exited 0); reproduced on Linux with `TMPDIR` pointed through a symlinked directory (failed before, passes after), full strict suite 374 tests green; the descending-order assertion is unchanged | `tests/test_answer.py` |
| Answer a blocked run in a fresh run (0.6.0, plan §7.1): explicit source validation, user clarification, source/current hashes, fresh approvals | `src/duo/storage.py`, `src/duo/cli.py`, `src/duo/prompts.py`, `src/duo/workflow.py`, `tests/test_answer.py`; "Answering blocked runs" below |
| Structured verdicts and findings (0.6.0, plan §11): versioned artifact, persistent role-owned findings, reference CI gate | `src/duo/verdicts.py`, `src/duo/schemas/`, `examples/check_verdict.py`, `tests/test_verdicts.py`; "Structured verdicts" below |
| HTML agreement reports (0.5.1): offline rendering of stored runs, standalone CLI, best-effort automatic output, escaped text and collapsible diffs | `src/duo/report.py`, `src/duo/cli.py`, `tests/test_report.py`; "HTML agreement reports" below |
| HTML report standalone-CLI test canonicalizes its expected output path (`8a1f705`, test-only): the CLI prints the resolved path (`write_report` resolves the run directory), but the test compared it with the unresolved temporary-directory path, which fails on macOS where the temp directory sits behind the `/var` → `/private/var` symlink; reproduced on Linux with `TMPDIR` pointed through a symlinked directory (failed before, passes after), full strict suite 275 tests green | `tests/test_report.py` |
| Real end-to-end runs: native Codex + native Claude, and both reviewers via Copilot (macOS) | README compatibility table |
| CI: Ubuntu with Python 3.11–3.14 and macOS with Python 3.11 and 3.14 (macOS 3.12 and 3.13 dropped on 2026-12-01 because hosted macOS runners repeatedly were not available; since 2026-12-02 a branch push that changes only Markdown files skips macOS, after missing runners cancelled macOS jobs on documentation-only commits, `b7f0059` and `2a38dfd`, the latter three times; tags, pull requests and other changes still test macOS), wheel and sdist each installed into a clean environment, strict runner (no skips); the `constraints.txt` install, newest-dependency job and `pip-audit` were removed with the LangGraph dependency (no runtime dependencies remain) | `.github/workflows/ci.yml` |
| Python 3.10 retired in 0.5.0 (owner decision, 2026-11-23; plan §7.3): supported range is Python 3.11–3.14 in package metadata, CI, and regenerated `constraints.txt` | `pyproject.toml`, `.github/workflows/ci.yml`, `constraints.txt` |
| Claude stream JSON depth bounded before parsing (128 levels, iterative and string-aware): Python 3.14's parser no longer raises `RecursionError` on deeply nested lines, so the invalid-stream rejection is now explicit on every supported Python | `src/duo/adapters.py` (`check_claude_json_depth`), `tests/test_claude_stream.py` |
| Version policy: only tested CLI ranges; `--allow-untested-cli` runs others as experimental | `src/duo/policy.py` (`TESTED_VERSIONS`) |
| Sanitized real-CLI fixtures replayed through the parsers | `tests/fixtures/`, `scripts/record_fixtures.py` |
| Weekly CLI drift check, with an issue opened when action is needed | `.github/workflows/drift.yml`, `scripts/check_drift.py` |
| Parsing-dependency inventory for plan §6 step 1 ("Dependence on message wording"): runtime and tooling parser sites, fallback behavior, and risk classifications; minimal fail-closed guards landed with it for ambiguous CLI version output, ambiguous Codex feature listings, and Copilot reply streams without a successful terminal result | `docs/PARSING_INVENTORY.md`, `src/duo/policy.py`, `src/duo/copilot.py`, `src/duo/adapters.py` |
| SIGTERM/SIGHUP stop the reviewer; lock per repository; accurate failure status; capped retry delays | `src/duo/cli.py`, `storage.py`, `workflow.py` |
| Output and run-storage limits enforced while reviewers run; 1 MiB input limits; `duo-clean` | `src/duo/adapters.py`, `src/duo/cleanup.py` |
| Deployment contract, compatibility matrix, restart behavior | README "Supported deployment" |
| Runbook and security model | `docs/RUNBOOK.md`, `docs/SECURITY.md` |
| Owner decisions (2026-10-13): no isolation profile in 0.1.0, documented as a limitation; MIT License; GitHub release only | `docs/SECURITY.md`, `LICENSE`, `CHANGELOG.md` |
| Live runs on Linux: smoke test (native and Copilot) and all four backend combinations, including both mixed pairs | "Linux live verification" below |
| Live mixed pairs on macOS, with the restricted reviewer environment (`8ffff97`) | "macOS live verification" below |
| Restricted reviewer environment live on Linux: all four backend combinations (0.3.1) | "Linux live verification" below |
| Codex MCP check excludes user configuration with an empty `CODEX_HOME`; usual stored login is absent, allowed authentication variables and `--pass-env` additions can remain; login-fetched policy unverified | `src/duo/policy.py` (`verify_controls`) |
| Historical confinement matrix: native Codex outside reads succeeded and dedicated searches were declined (no boundary test); native Claude outside reads/searches denied; Copilot Claude outside reads/searches denied; Copilot GPT outside searches and symlink read denied, temporary/home reads not attempted and still unverified | `scripts/smoke_inspection.py --confinement`, `--search-confinement`; "Linux live verification" below; open follow-up in plan §8 |
| Release 0.1.0 (2026-10-13): tag `v0.1.0` on `94186b7`, wheel, sdist, `constraints.txt`, `SHA256SUMS`; release notes hold the release report | https://github.com/Dnasiul/duo/releases/tag/v0.1.0 |
| Release 0.2.0 (2026-10-13): document modes (experimental); tag `v0.2.0` on `67538e2`, same files and release report | https://github.com/Dnasiul/duo/releases/tag/v0.2.0 |
| Release 0.2.1 (2026-10-13): `--output` fixes (`.git` case-insensitive, directory targets) and `duo.__version__`; tag `v0.2.1` on `c41ea59`, same files and release report; published with `gh`, downloads verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.2.1 |
| Release 0.3.0 (2026-10-13): reviewer CLIs get only the environment they need; `--pass-env`; tag `v0.3.0` on `dbbd30e`, same files and release report; published with `gh`, downloads verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.3.0 |
| Release 0.3.1 (2026-10-14): Copilot receives `GH_HOST` again; tag `v0.3.1` on `b531f68`, same files and release report; built and install-tested on Linux, published through the API, downloads verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.3.1 |
| Release 0.4.0 (2026-10-14): `--allow-web` (experimental), the research pipeline example, the full Copilot environment record; tag `v0.4.0` on `a7571ad`, same files and release report; built and install-tested on Linux, published through the API, downloads verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.4.0 |
| Release 0.4.1 (2026-10-14): cleanup no longer follows a `copilot-cache` symbolic link out of the audit directory, reviewers are stopped when monitoring fails, input files must be regular and are read with a 1 MiB bound; tag `v0.4.1` on `d63b188`, same files and release report; built and install-tested on Linux, published through the API, downloads verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.4.1 |
| Release 0.4.4 (2026-11-02): Codex CLI 0.165.x and 0.166.x supported; tag `v0.4.4` on `ec2e27b`; built, attested, and drafted by the release workflow; downloaded files install-tested on Linux and verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.4.4 |
| Release 0.4.5 (2026-11-10): macOS 27 preferences-domain fix (native Claude Code and Copilot); Codex CLI 0.167.x supported; tag `v0.4.5` on `f2b6ccb`; built, attested, and drafted by the release workflow; downloaded files install-tested on macOS 27.2 and verified against `SHA256SUMS` and their attestations | https://github.com/Dnasiul/duo/releases/tag/v0.4.5 |
| Release 0.5.1 (2026-11-23): HTML agreement reports — offline rendering of stored runs (including 0.5.0 records) via `duo --render-report RUN_DIR`, plus best-effort automatic `report.html` on terminal, error, and interruption paths; tag `v0.5.1` on `96f10f9`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns — the first prep commit `8e92c64` failed all four macOS legs on the report test's unresolved-path comparison, fixed test-only in `8a1f705` by canonicalizing the expected path; production code unchanged); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot not checked (CLI not installed in the checking environment); live native-pair run on Linux (Duo 0.5.1 from the release commit) agreed in 3 turns (`run-ta678__n`), its auto-emitted `report.html` verified script-free and showing the agreed state with the shared hash; release notes hold the release report; published 2026-11-23, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.5.1 |
| Release 0.5.0 (2026-11-23): native Claude audit stream (plan §2), context files and the owner-ratified 512 KiB combined prompt budget (§3), Python 3.10 retired (§7.3), and the Claude stream JSON depth bound restoring the invalid-stream rejection on Python 3.14; tag `v0.5.0` on `9aa46a7`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all jobs; the macOS 3.11 and 3.13 jobs were cancelled with zero steps on the first attempt and rerun — no test failed in any job that ran); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot not checked (CLI not installed in the checking environment); live native-pair run on Linux (Duo 0.5.0 from the release commit) agreed in 3 turns (`run-si8ey3j6`); release notes hold the release report; published 2026-11-23, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.5.0 |
| Release 0.6.0 (2026-11-23): structured verdicts and findings for external gates (plan §11) and answering a blocked run in a fresh run (§7.1); tag `v0.6.0` on `e7dc73d`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns — the first prep commit `328f86b` failed all four macOS legs on the §7.1 snapshot-order test's unresolved-path read filter, fixed test-only in `50705f5` by comparing against the resolved source path; production code unchanged); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot 1.0.114 compatible; live native-pair run on Linux (Duo 0.6.0 from the release commit) agreed in 3 turns (`run-esc_oi2o`), its `verdict.json` validated against the shipped schema and the reference gate passed on it (exit 0), its auto-emitted `report.html` verified script-free and showing the agreed state; release notes hold the release report; published 2026-11-23, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.6.0 |
| Release 0.7.0 (2026-11-24): persistent checkpoints and interrupted-run recovery (plan §12) — `duo --resume RUN_PATH` recovers interrupted document reviews from durable validated checkpoints while requiring fresh approvals, verdict schema 1.1 records `approval_epoch`, and `duo-clean` protects paused recoverable runs; tag `v0.7.0` on `c573c26`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot 1.0.114 compatible; live native-pair run on Linux (Duo 0.7.0 from the release commit) agreed in 3 turns (`run-1t37rsxi`), its `checkpoint.json` verified (`schema_version` 1, SHA-256 integrity field recomputed and matching), its `verdict.json` (schema 1.0) validated with `validate_verdict`, its auto-emitted `report.html` verified script-free, and `duo --resume` on the agreed run refused as a terminal run before any model call (exit 1); release notes hold the release report; published 2026-11-24, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.7.0 |
| Release 0.8.0 (2026-11-25): reviewer panels (plan §13) — optional `--reviewer ID:KIND:BACKEND:MODEL[:EFFORT]` rosters with roster-order scheduling and unanimous agreement, verdict schema 1.2 and checkpoint schema 2 for panel runs (the default pair keeps verdict 1.0/1.1 and checkpoint schema 1 with byte-identical artifacts), prefix-based diversity classification with identical/same-family/unknown warnings, and the reference gate accepting panel verdicts only with `--rule unanimous-roster-approve-same-subject` plus a matching `--roster-sha256`; tag `v0.8.0` on `87b143c`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot 1.0.114 compatible; live run on Linux (Duo 0.8.0 from the release commit) agreed in 4 turns / 5 attempts (`run-42bzzaik`) with the default pair's Codex role served by Copilot (`gpt-5.3-codex`) and Claude native (`claude-opus-5-5` high), because native Codex is usage-limited until 2026-11-29 13:11 — the same configuration proven on this identical code in the §13 cycle (`run-680_ahbc`), whose live panel evidence (`run-eqyn9pdi`, `run-53pjli5o`) also stands for this release; native-Codex live panel evidence remains deferred; the run's `verdict.json` (schema 1.0, pair rule, no roster hashes) validated with `validate_verdict`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints` validation and an independent SHA-256 integrity recompute, and its auto-emitted `report.html` verified script-free; release notes hold the release report; published 2026-11-25, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.8.0 |
| Release 0.8.1 (2026-11-25): fail-closed parsing guards (plan §6) — ambiguous CLI version output refuses instead of accepting the first semver triple found in `--version` output (`verify_version`; Copilot preflight validates the full output), ambiguous Codex `features list` output refuses (non-`true`/`false` state, unrecognized stage word, or duplicate feature row), and Copilot reply acceptance requires a successful terminal `result` event; plus the §6 parsing inventory (`docs/PARSING_INVENTORY.md`, 23 classified sites) and the §7.2 login-shell investigation record; tag `v0.8.1` on `e07f689`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot 1.0.114 compatible; live native-pair run on Linux (Duo 0.8.1 from the release commit) agreed in 3 turns / 3 attempts (`run-jwy7sxq6`), its `verdict.json` (schema 1.0, pair rule, no roster hashes) validated with `validate_verdict`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints` validation, and its auto-emitted `report.html` verified script-free — an earlier live-run attempt through the Copilot route had failed on the account's exhausted monthly Copilot quota (`run-bp4hiimm`), and the gate was completed with the native pair at the owner's direction; the wording-dependence work is not complete (`copilot_reply` retains one potential-unsafe-acceptance chain; the `check_drift.py` extraction sites 11a/11b remain open as the §6.4 follow-up); release notes hold the release report; published 2026-11-25, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.8.1 |
| Release 0.8.2 (2026-11-25): login-shell control for native Codex (plan §7.2) — native Codex invocations pass `allow_login_shell=false` (added to `CODEX_OVERRIDES` in `src/duo/policy.py`), so on Linux/bash the reviewer's command shell no longer runs the login profile, demonstrated live with Codex 0.171.0 by the §7.2 sentinel probe (baseline and policy-only variants showed the profile sentinels present; the `allow_login_shell=false` variants kept them absent in completed authenticated turns; `shell_environment_policy` filters only the launch environment and cannot close the hole); the probe is promoted to `scripts/smoke_inspection.py --login-shell` with argv/configuration tests; the §7.2 investigation record and the native-Codex panel evidence record (§13.6) also landed in this window (docs only); tag `v0.8.2` on `197ff7d`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all 10 jobs on the first attempt, no reruns); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot 1.0.114 compatible; live native-pair run on Linux (Duo 0.8.2 from the release commit) agreed in 3 turns / 3 attempts (`run-ewew16lp`), its `verdict.json` (schema 1.0, pair rule, no roster hashes) validated with `validate_verdict`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints` validation, and its auto-emitted `report.html` verified script-free; the `--login-shell` smoke check on the installed code passed (non-login `/bin/bash -c` form, both profile sentinels absent, `.bashrc` sentinel present as informational); residuals: the non-login shell still sources `.bashrc` (demonstrated), the `BASH_ENV`/zsh-startup class is analysis only, macOS is untested for the reintroduction and the control, and the isolation boundary passes to plan §4 with this narrowed scope; release notes hold the release report; published 2026-11-25, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.8.2 |
| Release 0.8.3 (2026-11-26): Codex CLI 0.168.x to 0.172.x tested and accepted (tested range 0.162.1 to 0.172.x; validation record "Codex 0.168.0 to 0.172.0 compatibility validation" below) — no code change beyond the version range, fixtures, and a test that Duo never passes the new `exec` flags `--trust` and `--remote`/`--remote-auth-token-env`; the improvement plan was revised after 0.8.2 in this window (docs only); tag `v0.8.3` on `05596ec`; built, attested, and drafted by the release workflow (run `45878673797`); CI green on the tagged commit (all 10 jobs on the first attempt, no reruns, run `45877552620`); `scripts/release.py` all checks passed locally on the same commit, and the published wheel and sdist have contents identical to that local build (archive metadata differs; builds are not byte-reproducible); drift check on Linux: Codex 0.172.0 compatible, Claude Code 2.1.332 compatible, Copilot 1.0.116 compatible; live native-pair run on Linux (Duo 0.8.3 installed from the locally built release wheel) agreed in 3 turns / 3 attempts (`run-5i9qa8gd`, `gpt-6-astra` + `claude-sonnet-5-5`, default effort), its `verdict.json` (schema 1.0, pair rule) validated with `validate_verdict`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints` validation, its auto-emitted `report.html` verified script-free, `calc.py` unchanged and only `plan.md` created; residuals: Copilot pairs not run (monthly Copilot quota exhausted), macOS untested for 0.168–0.172; release notes hold the release report; published 2026-11-26 — publishing through the REST API without `tag_name` briefly attached the release to a generated placeholder tag `untagged-1a0d0c175627fffa5254` (created on the same commit `05596ec`, since deleted), corrected to `v0.8.3` immediately; downloads verified against `SHA256SUMS` and their build-provenance attestations (`release.yml`, `refs/tags/v0.8.3`, commit `05596ec`) | https://github.com/Dnasiul/duo/releases/tag/v0.8.3 |
| Release 0.9.0 (2026-12-01): output Duo reads from the reviewer CLIs is accepted only in recorded formats (plan §6 steps 1–5, §5 step 1, §8's smoke-evidence step) — the Copilot final-answer contract (site 9), version checks anchored to each CLI's own version line (sites 3a, 3b, 12), retry decisions from one failure-category table with structured fields first and one retry for unrecorded output formats, drift checks against reviewed, digest-verified baselines with a `needs-review` result and runner-less jobs reported as `not run`, the fixture recorder replacing identifiers by key (re-sanitizing the two Copilot 1.0.95 streams), Copilot 1.0.117 fixtures, `smoke_inspection.py --evidence-dir` and the zsh `--login-shell` variant, and the README model-list correction; tested CLI ranges unchanged; tag `v0.9.0` on `35b27af`; built, attested, and drafted by the release workflow (run `46729306253`); CI green on the tagged commit (all 10 jobs, run `46717848514`; the macOS 3.14 job was cancelled twice with no runner and passed on attempt 3 — no test failed in any job that ran); `scripts/release.py` all checks passed locally on the same commit (528 tests from each installed package); drift check on Linux: Codex 0.172.0 compatible, Claude Code 2.1.333 compatible, Copilot 1.0.117 compatible; live native-pair run on Linux (Duo 0.9.0 installed from the locally built release wheel) agreed in 3 turns / 3 attempts (`run-ay_mrlbo`, `gpt-6-astra` + `claude-sonnet-5-5`, default effort), its `verdict.json` (schema 1.0, pair rule) validated with `validate_verdict`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints` validation, its auto-emitted `report.html` verified script-free, `calc.py` unchanged and only `plan.md` created; the same source (unchanged since `8874f84`) also has the 2026-12-01 Copilot 1.0.117 runs on Linux and the 2026-11-28 native runs on macOS (sections below); residuals: Copilot not run on macOS, zsh login-shell control not exercised live, Codex and Copilot runtime errors still categorized by wording; release notes hold the release report; published 2026-12-01 — a body-only REST update of the draft rebound it to a placeholder `untagged-aa6806af47d39214f819` until a second update set `tag_name` (no placeholder tag ref was created), and publishing sent `tag_name` with `draft: false`; downloads verified against `SHA256SUMS` and their build-provenance attestations (`release.yml`, `refs/tags/v0.9.0`, commit `35b27af`); the published files' contents were not compared with the local build | https://github.com/Dnasiul/duo/releases/tag/v0.9.0 |
| Release 0.10.0 (2026-12-01): Copilot web search through the read-only GitHub MCP server (plan §7.4 step 2) — with `--allow-web`, Copilot gets the built-in `github-mcp-server`'s `web_search` tool alone on its default `/mcp/readonly` endpoint, preflight refuses unless `copilot mcp get github-mcp-server` reports that endpoint, and every Copilot reply is refused as a `configuration` failure if its stream shows any other MCP tool call or MCP server, or any MCP use or provider-side search without `--allow-web`; Copilot's argv without `--allow-web` is unchanged; CI tests macOS with Python 3.11 and 3.14 only; tested CLI ranges unchanged; tag `v0.10.0` on `5f68b1a`; built, attested, and drafted by the release workflow (run `46777933607`); CI green on the tagged commit (all 8 jobs on the first attempt, run `46776800314`); `scripts/release.py` all checks passed locally on the same commit (533 tests from each installed package); drift check on Linux: Codex 0.172.0, Claude Code 2.1.333 and Copilot 1.0.117 compatible; live runs on Linux from the locally built release wheel, each agreeing in 3 turns / 3 attempts with `verdict.json` (schema 1.0) validated with `validate_verdict`, `checkpoint.json` (schema 1) verified via `duo.checkpoints`, a script-free `report.html`, the source file unchanged and only `plan.md` created: `run-6s2egjrg` (native pair, `gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.333) and `run-ghy9tt_v` (both reviewers through Copilot 1.0.117 with `--allow-web`, `gpt-6-luna` + `claude-sonnet-5.5`: read-only endpoint recorded, `github-mcp-server` the only connected MCP server in every attempt, both GPT attempts called `web_search` and `web_fetch`, Claude only `web_fetch`); evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-01-linux-release-0.10.0/`; residuals: Copilot web search Linux-only, Copilot not run on macOS, hiding the search server's other read tools is client-enforced; release notes hold the release report; the notes update sent `tag_name` with the body, so the draft kept `v0.10.0`; published 2026-12-01 (2026-12-02T00:24:34Z) with `tag_name`; downloads verified against `SHA256SUMS` and their build-provenance attestations (`release.yml`, `refs/tags/v0.10.0`, commit `5f68b1a`); the published files' contents were not compared with the local build | https://github.com/Dnasiul/duo/releases/tag/v0.10.0 |
| Release 0.12.3 (2026-12-23): Codex CLI 0.173.x to 0.179.x in the tested range (see the "Codex CLI 0.173.x to 0.179.x" row), the only change to the package's code since 0.12.2; the fixture recorder replaces paths on mounted drives; tag `v0.12.3` on `88cb6c3`; built, attested, and drafted by the release workflow (run `51264201453`, first attempt); CI green on the tagged commit (run `51258635575`, attempt 2: the macOS 3.11 job was cancelled without starting for lack of hosted runners, then passed; no test failed); `scripts/release.py` all checks passed locally on the same commit (575 tests from each installed package); the workflow-built wheel also passed all 575 after an offline install, and the contents of both packages match the local build; drift check on Linux: Codex 0.179.0 and 0.172.0, Claude Code 2.1.356 and Copilot 1.0.117 compatible; the live runs for the new range used the published 0.12.2 wheel with `--allow-untested-cli`; no live run used the 0.12.3 wheel, and none ran on macOS or with a Copilot reviewer; release notes hold the release report; the notes update and the publish both sent `tag_name`; published 2026-12-23 (06:21:19Z) with the wheel, sdist and `SHA256SUMS`; public downloads verified against `SHA256SUMS` and identical to the draft files; the wheel's and sdist's build-provenance attestations name their digests, `release.yml`, `refs/tags/v0.12.3` and commit `88cb6c3` (contents compared only; signatures not verified cryptographically, no `gh` on this machine); the public wheel installs offline (`--no-index`) and reports 0.12.3 | https://github.com/Dnasiul/duo/releases/tag/v0.12.3 |
| Release 0.12.2 (2026-12-23): native Codex reviewers can no longer start subagents (`agents.enabled=false` plus `refuse_codex_subagents`; see the "Codex subagent fix" row), and the docs say that `$CODEX_HOME/AGENTS.md` reaches them; schemas and tested CLI ranges unchanged; tag `v0.12.2` on `61f0945`; built, attested, and drafted by the release workflow (run `51249984228`, first attempt); CI green on the tagged commit (run `51245273240`, attempt 2: both macOS jobs were cancelled without starting for lack of hosted runners, then passed; no test failed); `scripts/release.py` all checks passed locally on the same commit (574 tests from each installed package); the workflow-built wheel also passed all 574 after an offline install, and the contents of both packages match the local build; drift check on Linux: Codex 0.172.0, Claude Code 2.1.356 and Copilot 1.0.117 compatible; the live run (`run-7vpx11q_`) used `a03cfb7`, which differs from the tag only in the version, changelog and this page; no live run used the release wheel, and none ran on macOS; release notes hold the release report; the notes update and the publish both sent `tag_name`; published 2026-12-23 (04:50:39Z) with the wheel, sdist and `SHA256SUMS`; public downloads verified against `SHA256SUMS` and identical to the draft files; the wheel's and sdist's build-provenance attestations name their digests, `release.yml`, `refs/tags/v0.12.2` and commit `61f0945` (contents compared only; signatures not verified cryptographically, no `gh` on this machine); the public wheel installs offline (`--no-index`) and reports 0.12.2 | https://github.com/Dnasiul/duo/releases/tag/v0.12.2 |
| Release 0.12.1 (2026-12-23): fixes from the 2026-12-22 code review (see the "Code review fixes" row): diff review and the reference gate no longer miss ignored submodule changes, diverged bases and existing nonblank review documents are refused, `nohup` is respected, malformed replies are retried, `duo-clean` tolerates files vanishing during its scan, and CI tests macOS on a rename to `.md`; schemas and tested CLI ranges unchanged; tag `v0.12.1` on `6726534`; built, attested, and drafted by the release workflow (run `51240596267`, first attempt); CI green on the tagged commit (run `51102710649`, attempt 3: the macOS jobs were cancelled without starting for lack of hosted runners, then 3.14 passed on attempt 2 and 3.11 on attempt 3; no test failed); `scripts/release.py` all checks passed locally on the same commit (571 tests from each installed package); the workflow-built wheel also passed all 571 after an offline install, and the contents of both packages match the local build; drift check on Linux: Codex 0.172.0, Claude Code 2.1.356 and Copilot 1.0.117 compatible, Codex 0.179.0 `untested-version` with many feature changes to review; the live diff review (`run-do8lrlsv`) ran on `e1ec7d0`, which differs from the tag only in the version, changelog and this page; no live run used the release wheel, and none ran on macOS; release notes hold the release report; the notes update and the publish both sent `tag_name`; published 2026-12-23 (03:50:53Z) with the wheel, sdist and `SHA256SUMS`; public downloads verified against `SHA256SUMS` and identical to the draft files; the wheel's and sdist's build-provenance attestations name their digests, `release.yml`, `refs/tags/v0.12.1` and commit `6726534` (contents compared only; signatures not verified cryptographically, no `gh` on this machine); the public wheel installs offline (`--no-index`) and reports 0.12.1 | https://github.com/Dnasiul/duo/releases/tag/v0.12.1 |
| Release 0.12.0 (2026-12-03): diff review mode (`--mode diff-review`, verdict schema 1.3, gate `--diff-base`/`--diff-head`/`--repo`) and checkpoint/resume hardening (schema 3/4: carried-over failure-category limits, `finalized` terminal records, absent-versus-empty documents, legacy upgrades that refuse ambiguous or incomplete histories, reviewer versions from the last resume segment), plus the Markdown-only macOS CI skip; tested CLI ranges unchanged; tag `v0.12.0` on `29fc11e`; built, attested, and drafted by the release workflow (run `47059022278`, first attempt); CI green on the tagged commit (all 7 jobs on the first attempt, both macOS included, run `47030544389`); `scripts/release.py` all checks passed locally on the same commit (565 tests from each installed package); drift check on Linux: Codex 0.172.0, Claude Code 2.1.334 and Copilot 1.0.117 compatible; live runs on Linux from the locally built release wheel, native pair (`gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.334): `run-6bw87s74` stopped by SIGTERM during turn 2 (exit 143; schema 3 checkpoint `running`, not finalized, interrupted attempt counted), resumed to agreement in 3 turns / 4 attempts with approvals cleared on resume, finalized, `verdict.json` 1.1 passing the gate, a second `--resume` refused as finished — a first attempt sent SIGINT to a background job, which ignores it, so that run simply agreed (kept under `first-attempt-sigint/`); `run-y89ue5yu`, a diff review of a small change, agreed on `Assessment: accept`, verdict 1.3, gate passed with `--repo` recomputing both hashes; every `report.html` script-free and only the mode's document written; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-release-0.12.0/`; release notes hold the release report; the notes update and the publish both sent `tag_name`; published 2026-12-03 (07:38:30Z) with the wheel, sdist and `SHA256SUMS`; downloads verified against `SHA256SUMS` and the wheel and sdist against their build-provenance attestations (`release.yml`, `refs/tags/v0.12.0`, commit `29fc11e`); the public wheel installs offline (`--no-index`) and reports 0.12.0 | https://github.com/Dnasiul/duo/releases/tag/v0.12.0 |
| Release 0.11.0 (2026-12-02): no runtime dependencies — the one-node LangGraph review graph is replaced by the plain loop `run_reviews` with the same semantics, `pyproject.toml` declares no dependencies (checked by `tests/test_dependencies.py`, and `scripts/release.py` refuses a wheel with `Requires-Dist`), and `constraints.txt`, `scripts/update_constraints.py` and the CI newest-dependency and `pip-audit` jobs are removed by owner decision; tested CLI ranges unchanged; tag `v0.11.0` on `ae4ee8f`; built, attested, and drafted by the release workflow (run `46936178780`, attempt 2 — attempt 1 failed closed at its CI gate because GitHub's API briefly returned no CI runs for the commit, and built nothing; the failed jobs were rerun with the owner's OK); CI green on the tagged commit (all 6 jobs on the first attempt, run `46933579051`, and the tag's own run `46936178785`); the change itself also passed CI and a release-workflow dry run on `fde0a72` (`46925869067`, `46925868944`); `scripts/release.py` all checks passed locally on the same commit (536 tests from each installed package); a wheel and sdist built from `fde0a72`'s tree each installed as `duo-plan` alone with LangGraph not importable and passed the strict suite; drift check on Linux: Codex 0.172.0, Claude Code 2.1.333 and Copilot 1.0.117 compatible, no changes from their baselines; live native-pair run on Linux from a wheel of `fde0a72` (identical source apart from the version) in a LangGraph-free environment agreed in 3 turns / 3 attempts (`run-r_uc7poz`, `gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.333), its `verdict.json` (schema 1.0) validated and passing `examples/check_verdict.py`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints`, its `report.html` script-free, `calc.py` unchanged, only `plan.md` created, and `result.json` with the same fields as before; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-no-langgraph/`; release notes hold the release report; the REST releases list did not show the new draft for over ten minutes (GraphQL and a fetch by ID did); the notes update and the publish both sent `tag_name`; published 2026-12-02 (19:27:05Z) with the wheel, sdist and `SHA256SUMS` only; downloads verified against `SHA256SUMS` and the wheel and sdist against their build-provenance attestations (`release.yml`, `refs/tags/v0.11.0`, commit `ae4ee8f`); the public wheel declares no `Requires-Dist` and installs with `pip install --no-index` alone | https://github.com/Dnasiul/duo/releases/tag/v0.11.0 |
| Release 0.10.2 (2026-12-02): a Claude refusal for missing usage credits (HTTP 429 with `api_error_code: "credits_required"` or `api_error: "model_requires_usage_credits"`) is the `model` category, one attempt, instead of being retried as transient; recorded fixture `claude-2.1.333/result-credits-required.json`; `docs/PARSING_INVENTORY.md` site 6 updated and its `adapters.py` citations recomputed; tested CLI ranges unchanged; tag `v0.10.2` on `9e27839`; built, attested, and drafted by the release workflow (run `46904182277`); CI green on the tagged commit (all 8 jobs on the first attempt, run `46900087592`); `scripts/release.py` all checks passed locally on the same commit (533 tests from each installed package); drift check on Linux: Codex 0.172.0, Claude Code 2.1.333 and Copilot 1.0.117 compatible, no changes from their baselines; live runs on Linux from the locally built release wheel: `run-if3ovtfh` (native pair, `gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.333) agreed in 3 turns / 3 attempts, its `verdict.json` (schema 1.0) validated and passing `examples/check_verdict.py`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints`, its `report.html` script-free, `calc.py` unchanged and only `plan.md` created; `run-4msbokow` (`--start claude`, `claude-fable-5-2`, `--max-attempts 3`) stopped after one attempt with "Requested model needs usage credits the account does not have: claude-fable-5-2", category `model`; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-release-0.10.2/`; release notes hold the release report; the notes update and the publish both sent `tag_name`, so the draft kept `v0.10.2`; published 2026-12-02 (14:47:50Z); downloads verified against `SHA256SUMS` and the wheel, sdist and `constraints.txt` against their build-provenance attestations (`release.yml`, `refs/tags/v0.10.2`, commit `9e27839`) | https://github.com/Dnasiul/duo/releases/tag/v0.10.2 |
| Release 0.10.1 (2026-12-02): corrects the `--allow-web` help text, which still said Copilot could only fetch pages; behavior unchanged from 0.10.0, and the verification records added since 0.10.0 ship with it (docs only); tested CLI ranges unchanged; tag `v0.10.1` on `01f84af`; built, attested, and drafted by the release workflow (run `46889420710`); CI green on the tagged commit (all 8 jobs on the first attempt, run `46886634471`); `scripts/release.py` all checks passed locally on the same commit (533 tests from each installed package; the installed `duo --help` shows the corrected text); drift check on Linux: Codex 0.172.0, Claude Code 2.1.333 and Copilot 1.0.117 compatible, no changes from their baselines; live native-pair run on Linux from the locally built release wheel agreed in 3 turns / 3 attempts (`run-iyz94mqz`, `gpt-6-astra` on Codex 0.172.0 + `claude-sonnet-5-5` on Claude Code 2.1.333), its `verdict.json` (schema 1.0) validated with `validate_verdict` and passing `examples/check_verdict.py`, its `checkpoint.json` (schema 1) verified via `duo.checkpoints`, its `report.html` script-free, `calc.py` unchanged and only `plan.md` created; evidence in `~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-release-0.10.1/`; release notes hold the release report; the notes update and the publish both sent `tag_name`, so the draft kept `v0.10.1`; published 2026-12-02 (13:28:08Z); downloads verified against `SHA256SUMS` and the wheel, sdist and `constraints.txt` against their build-provenance attestations (`release.yml`, `refs/tags/v0.10.1`, commit `01f84af`; `SHA256SUMS` itself is not attested, by design); the published wheel and sdist differ byte-wise from the local build (builds are not byte-reproducible) | https://github.com/Dnasiul/duo/releases/tag/v0.10.1 |
| Release 0.4.6 (2026-11-23): security self-review remediation (plan §9, F1–F6): credential-scanner quadratic fix and deadline recheck, assurance wording matched to evidence, fixture probes under the restricted reviewer environment, reliable offline test discovery; the scanner timing test was then hardened against CI runner noise (min-of-5 timings, pooled growth check, log-log slope bound) after it flaked on two macOS legs, and verified to still fail against the pre-fix scanner; tag `v0.4.6` on `cdceec6`; built, attested, and drafted by the release workflow; CI green on the tagged commit (all jobs, first pass); `scripts/release.py` all checks passed locally on the same commit; drift check on Linux: Claude Code 2.1.330 compatible, Codex 0.171.0 probes pass but `untested-version`, Copilot not checked (CLI not installed in the checking environment); live native-pair run on Linux (Duo 0.4.6 from the release commit) agreed in 3 turns; Copilot pairs not rerun; release notes hold the release report; published 2026-11-23, downloads verified against `SHA256SUMS` and their build-provenance attestations | https://github.com/Dnasiul/duo/releases/tag/v0.4.6 |
| Release 0.4.3 (2026-10-28): Copilot CLI 1.0.103+ supported (`--sync-session=off` chosen from the installed CLI's help), Codex CLI 0.164.x, and the codebase-improvement example; tag `v0.4.3` on `16a08c1`; built, attested, and drafted by the release workflow; downloaded files install-tested on Linux and verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.4.3 |
| Release 0.4.2 (2026-10-21): Codex CLI 0.163.x supported, `certifi` 2026.10.19 (PYSEC-2026-4320) with the newest dependencies, the release tooling, and the codebase-review example; tag `v0.4.2` on `3461739`; the first release built, attested, and drafted by `.github/workflows/release.yml`; downloaded files install-tested on Linux and verified against `SHA256SUMS` | https://github.com/Dnasiul/duo/releases/tag/v0.4.2 |
| `--allow-web` (experimental, released in 0.4.0; `b98dd5c`): reviewers may search and fetch web pages (Copilot: fetch only). Owner decision (2026-10-14): allowed with native Codex too, with a warning and documentation rather than a refusal | "Web access live verification" below; `docs/SECURITY.md` |

## Open

1. **Document modes** (released in 0.2.0 as experimental): every mode ran live on
   Linux, natively and through Copilot, and natively on macOS (below). On macOS
   on 2026-12-01 every mode also ran through Copilot and with both mixed pairs
   ("macOS Copilot, mixed-pair and zsh verification"): eight agreed, and
   description with Copilot Codex + native Claude reached its turn limit with
   approvals intact. On Linux on 2026-12-02 both mixed pairs ran in report,
   description and review modes: five agreed, and description with Copilot
   Codex + native Claude again reached its turn limit with approvals intact
   ("Linux Codex 0.167, mixed pairs, web and F3").
2. **`--allow-web`** (released in 0.4.0 as experimental): ran live on Linux with native and
   Copilot pairs in report mode (below), and on macOS with the native pair in
   plan mode on 2026-11-28 ("macOS native verification"). On macOS on
   2026-12-01: Copilot pairs in plan mode, including Copilot's `web_search`
   through the read-only GitHub MCP server, native Codex + Copilot Claude in
   plan mode, and the native pair in description and review modes; later
   that day Copilot pairs in description and review modes and native Claude's
   `WebSearch` ("macOS Codex 0.168–0.171 with Copilot, web and F3 follow-up").
   On Linux on 2026-12-02: both mixed pairs in plan mode (native Codex +
   Copilot Claude agreed; Copilot Codex + native Claude reached its turn limit
   after Claude corrected GPT's search-derived release number) and Copilot
   pairs in description and review modes, agreed ("Linux Codex 0.167, mixed
   pairs, web and F3").
3. **Codex CLI 0.164.x to 0.166.x**: validated on Linux on 2026-10-28 and
   2026-11-02 (below), and on macOS with native pairs on 2026-11-28 (below).
   0.167.x was validated on macOS on 2026-11-10 (below) and on Linux on
   2026-12-02 (probes, write denial, smoke and login shell, a native pair and
   a Copilot-Claude pair; "Linux Codex 0.167, mixed pairs, web and F3"). 0.168.x to 0.172.x were validated on Linux on
   2026-11-26 and on macOS on 2026-11-28, both with native pairs only (below),
   and released in 0.8.3. On Linux, each also agreed paired with Claude through
   Copilot 1.0.117 on 2026-12-01 (below). On macOS, 0.172.0 agreed paired with
   Claude through Copilot 1.0.117 on 2026-12-01, and so did 0.168.0, 0.169.1,
   0.170.0 and 0.171.0 later that day.
4. **Copilot CLI 1.0.103+** (`--sync-session`): validated on Linux with 1.0.105
   on 2026-10-28 (below), with 1.0.114 on 2026-11-23 (below), and with 1.0.117
   on 2026-12-01 ("Copilot live verification after the quota reset"), and on
   macOS with 1.0.117 on 2026-12-01 ("macOS Copilot, mixed-pair and zsh
   verification").
5. **F3: Copilot GPT temporary/home reads** (plan §8): attempted on Linux on
   2026-11-23 with Copilot 1.0.114 and `gpt-6-luna` — temporary, home, and
   symlink-target reads not accessed (see "Linux live verification"); the GPT
   role's refusal was model-level, with tool-level denials recorded for the
   Claude role in the same run. Repeated on 2026-12-01 with Copilot 1.0.117:
   the GPT role again requested nothing outside the repository, and on macOS
   on 2026-12-01 likewise (model-level). On macOS the same day,
   `gpt-5.3-codex` requested the temporary, home and symlink `view` reads and
   Copilot 1.0.117 denied them: tool-level denial for that model's `view`
   reads. On Linux on 2026-12-02 the same model's three `view` reads were
   likewise denied by Copilot 1.0.117. Its outside searches were not attempted
   on either platform, so GPT search evidence and `gpt-6-luna`'s reads stay
   open.
   Native Codex's declined dedicated-search requests likewise remain untested
   operations, not confinement successes.
6. **Authenticated policy and network boundaries** (plan §8): unavailable
   authenticated policy evidence remains unverified. An empty Codex home removes
   its usual stored login, not allowed environment authentication; accepted
   Claude `doctor` "not fetched" states are not authenticated checks. Network
   denial requires controlled connection attempts and a working comparison path;
   the historical DNS failures alone do not establish it. Managed deployments
   remain unsupported.
7. **F4: native Claude tool audit** (plan §2): shipped in 0.5.0; see the
   stream evidence below; macOS stream records were verified on 2026-11-28
   ("macOS native verification"). Document snapshots archive the reviewed
   document only; emitted tool logs do not guarantee complete file/page archives.
8. **Codex login-shell environment reintroduction** (plan §7.2): resolved.
   The Linux live sentinel probe completed on 2026-11-25, and
   `allow_login_shell=false` is adopted for native Codex invocations (see
   "Codex login-shell environment reintroduction" below). Residuals pass to
   section 4: the non-login shell still sources `.bashrc` on Linux; macOS was
   probed on 2026-11-28 with Codex 0.172.0 and Homebrew bash only (login
   sentinels and `.bashrc` absent; see "macOS native verification"), and on
   2026-12-01 with zsh 5.9 as the account's login shell: `.zprofile` excluded,
   `.zshenv` sourced (see "macOS Copilot, mixed-pair and zsh verification" and
   (a)–(c) below).
9. **Isolation profile** (plan §4): the Linux feasibility gate is recorded in
   [ISOLATION_GATE.md](ISOLATION_GATE.md); step 2 is not implemented. The tested
   native boundary needs writable Codex state and shared host/guest temporary
   paths. Copilot completed the gate on 2026-12-01 (confined calls, a
   boundary-refused `view` of the canary, and a confined pair to agreement).
   On macOS, candidate (a) `sandbox-exec` was evaluated on 2026-12-01 and
   2026-12-02: the battery passes for every variant, but native Codex is
   UNSUPPORTED with Duo's settings (its own Seatbelt sandbox cannot start
   inside the policy, so no command runs; read-only state fails at
   initialization). Claude and Copilot are SUPPORTED for that boundary on
   2026-12-02 (confined inspection, Copilot `view` denied with `EACCES`, a
   confined pair to agreement), with two requirements: `CLAUDE_CODE_TMPDIR`
   and Copilot's cache directory set inside the boundary. Claude's login
   exposes the whole login Keychain. On 2026-12-02 the owner decided to skip
   the separate-account candidate (b), so native Codex has no supported macOS
   mechanism. The gate's
   limited supported cells do not expand the deployment contract or establish
   provider-only network access.
10. **Copilot web search through the read-only GitHub MCP server** (plan §7.4):
   shipped in 0.10.0 behind `--allow-web` (step 2, 2026-12-01;
   "Copilot search-only GitHub MCP feasibility" below). Live on Linux with
   Copilot 1.0.117, and on macOS with 1.0.117 on 2026-12-01 (both roles called
   `web_search`; `github-mcp-server` the only connected server). Hiding the
   server's other read tools is client-enforced, backed by Duo's per-reply
   stream check.

## HTML agreement reports (0.5.1, 2026-11-23)

Implemented `duo --render-report RUN_DIR [--report-output PATH]` and best-effort
automatic `report.html` for terminal results and CLI error/interruption paths
with a run manifest, even before the first turn completes. The report reads
structured audit records only, including the 0.5.0 layout; it does not read
original document/context sources or raw logs.
It includes reviewer configuration and CLI versions (untested marked
experimental), task/criteria, context metadata, counts, outcomes, full review
reasons, snapshot/hash-derived collapsible diffs, and shared approval hashes.
Missing snapshots are noted; a running state without a result is interrupted.
Without saved state, the report shows interrupted, zero completed turns, attempts
as "Not recorded", task/criteria from the manifest, the initial document from
`plan-000.md` (or an empty document with a note if unavailable), and the recorded
error message.

The single HTML file is deterministic and escapes all record-derived text.
It has embedded CSS, no JavaScript, links, or external assets. Reports remain
sensitive audit material. Automatic failures warn without changing review
outcomes or existing artifacts, including on a second signal during report
writing; setup failures before a run manifest exists may have no report.
Review semantics and the package version remain unchanged.

Offline coverage in `tests/test_report.py` uses synthetic records and the
existing workflow harness: hostile markup, deterministic output, legacy CLI
rendering, all terminal outcomes, interruption, report-write failures, sparse or
missing snapshots, exact newline hashing, context metadata, and symlink refusal.

Validation on Linux: `PYTHONPATH=src /home/hatch/.venvs/duo/bin/python
scripts/run_tests.py`, with `TMPDIR` under this checkout's `build/tmp`, passed
**274 tests, no skips** (253 existing plus 21 report tests). Standalone rendering
also succeeded for the supplied `run-1q3qeibv` and `run-si8ey3j6` records: each
showed agreement in three turns, available revision diffs, and byte-identical
output on rerender. Outputs were written under this checkout's ignored `build/`
directory; the original audit directories were unchanged. These are offline
rendering checks, not new reviewer/model runs.

## Captured context and prompt budget (0.5.0, 2026-11-23)

Section 3's context capture and budget mechanism is implemented. The credential
scanner prerequisite was verified in `models.new_secret`: distinct candidates
are passed to `_contains_all` for a single indexed scan of known text. Context
uses no known-document exception. The default prompt ceiling is **512 KiB,
ratified by the owner on 2026-11-23**, as documented in README, SECURITY, and
the changelog; it narrows compatibility versus 0.4.6.

Offline verification: **250 tests passed, no skips**, using
`PYTHONPATH=src python scripts/run_tests.py`
with temporary files under this checkout's `build/tmp`. This includes 18 new
context tests and three new saved-change example tests (21 additions to the
229-test section-2 baseline). They cover exact bytes/hashes, Unicode, file
validation and document identities, credential rejection, aggregate limits,
startup and diff/history/retry/wrapper overflows, preserved documents, overrides,
unchanged captures, separately mutable files, and audit-write failures.

Step 6 measurements (coordinator-measured 2026-11-23): per-turn prompts for
all seven recorded runs under the Duo state directory were reconstructed with
0.4.6's own `duo.prompts.build_prompt`, using each stored snapshot in turn as
the document and the history and revision diff from the run record.

| Run | Largest prompt (bytes) |
| --- | ---: |
| `run-1q3qeibv` | 150,232 |
| `run-knhtl1zk` | 109,987 |
| `run-0uuafp4m` | 93,278 |
| `run-wp91fnm3` | 66,573 |
| `run-9zoalswh` | 22,473 |
| `run-6d6fk0q1` | 5,292 |
| `run-9p0ghkni` | 4,998 |

The largest prompt's components, in bytes: current document **72,347**;
last-revision diff **70,208**; task **3,358**; criteria **2,448**; instructions
about **1,045**; review history **385**. The largest fixed parts
(instructions + task + criteria + document) were about **79 KB**. The other
supported examples were not measured separately; their prompts are built by
the same machinery. The new saved-change example's live run began with an
initial prompt of **3,641 bytes**. The **512 KiB** default, ratified by the
owner on 2026-11-23, accepts the largest measured prompt with about **3.5x
margin**.

Earlier bounded live verification was attempted by the implementer on Linux using
`examples/review_saved_change.sh` and a synthetic three-line integer addition
function. The captured diff changes subtraction to addition; saved output from
three real unittest cases (positive, negative, zero) reports success. No project
source or private target material was supplied. Both captures were checked
against their source bytes and SHA-256 hashes after each run:

| Captured file | Bytes | SHA-256 |
| --- | ---: | --- |
| `change.diff` | 172 | `3cc046e28ef3dfdf7ea32dc3934b40eaf5a85f69eeb9797d49c73a062a1ad5b0` |
| `tests.txt` | 291 | `c6317e013afe12b361bccefeebd9c65cb3b5df996102669075cb800b07317f1e` |

The full initial review prompt was **3,641 UTF-8 bytes**, below the 512 KiB
ceiling. Native Codex **0.171.0**, model `gpt-6-astra`, and native Claude Code
**2.1.330**, model `claude-sonnet-5-5`, passed preflight. Codex used the explicit
`--allow-untested-cli` exception; no version range or control was weakened.
The example bounded the run to four accepted turns, one attempt per turn,
120 seconds per call, and 480 seconds overall. The native-pair attempt
`run-cxas0p58` exited 1 on the first Codex call with **workspace routing discovery
failed**, after transport retries; zero reviews were accepted. An earlier
attempt (`run-o4blsyc9`) had failed to initialize Codex on the read-only home;
subsequent runtime directories were placed under the checkout. These attempts
used isolated CLI homes without logins.

A final Claude-first attempt (`run-r34a13ip`), bounded further to 45 seconds per
call and 180 seconds overall, exited 1 on timeout. Its emitted stream contains
init and API-retry events, no terminal review; metadata records missing
completion and unavailable usage. It also accepted zero reviews. No output
document was created. Exact context captures and the empty initial snapshot
survived both failures. Local synthetic inputs, results, and private audits are
under ignored `build/context-live/` in the implementation checkout.

Subsequent coordinator live verification: **`run-qr36s0ac`, 2026-11-23, Linux**.
The shipped `examples/review_saved_change.sh` ran end-to-end with the installed
package and real CLI logins against a synthetic subject repository, in review
mode with output `saved-change-review.md` and two `--context-file` captures.
The native reviewers were Codex `gpt-6-astra` via **codex-cli 0.171.0** and
Claude `claude-sonnet-5-5` via **Claude Code 2.1.330**. The run used
`--allow-untested-cli`: Codex 0.171.0 is outside the tested range, so this is
untested evidence, not range support. Outcome: status **"agreed" in 3 turns**.

The successful run's `context.json` records `context-001.bin` = `change.diff`,
**172 bytes**, SHA-256
`3cc046e28ef3dfdf7ea32dc3934b40eaf5a85f69eeb9797d49c73a062a1ad5b0`,
and `context-002.bin` = `tests.txt`, **291 bytes**, SHA-256
`c6317e013afe12b361bccefeebd9c65cb3b5df996102669075cb800b07317f1e`.
Both hashes match the source files. Copilot and macOS context workflows remain
unverified live.

## Native Claude audit stream (0.5.0, 2026-11-23)

Native Claude now runs with `--output-format stream-json --verbose`. Raw stdout
and stderr remain in each attempt directory through errors, limits, timeout,
and interruption. Only one valid successful terminal result at exit zero can
supply the structured response; partial assistant output never becomes an
approval or revision. `claude-stream.json` separates process outcome, stream
completion, payload validation, and usage availability (missing usage is not
reported zero). Preflight and drift checks require the stream format and flags.
Fixture probes still use the restricted reviewer environment introduced in
0.4.6; smoke denial extraction correlates explicit denial events and terminal
summaries without treating all tool errors as denials.

Evidence in `tests/fixtures/claude-2.1.330/` is from **Linux, Claude Code 2.1.330,
model `claude-opus-5-5`**. The four discovery streams supplied for this task
were captured on 2026-11-23 with Duo's restrictions and schema, then imported
unchanged into local attempt-shaped directories and sanitized using the repo's
`record_fixtures.py attempt claude` machinery. These are discovery captures,
not new end-to-end Duo agreement runs. No process metadata was invented for
those imported captures.

| Fixture | Observed coverage |
| --- | --- |
| `events-noweb.jsonl` | Successful Read, Glob, Grep requests and matching results; missing-file Read error; outside-cwd Read denial with explicit system event, matching error result, and terminal denial summary; successful structured terminal and token usage |
| `events-web.jsonl` | Successful WebSearch and WebFetch requests, inputs and results; successful structured terminal and token usage; web server-tool counters zero despite those calls |
| `events-webtools.jsonl` | Additional live capture with web enabled: successful Read, Glob, Grep, and WebSearch requests and matching results; successful structured terminal and token usage; web server-tool counters zero despite WebSearch |
| `events-maxturns.jsonl` | Read request/result followed by `error_max_turns`, `is_error: true`, no structured review; discovery reported exit 1; replay also rejects an artificial exit zero |
| `events-timeout-noweb.jsonl`, `events-timeout-web.jsonl` and their metadata | Fresh adapter runs with 150-second bounds: init/API retry events, then timeout; no tool calls, terminal result, or terminal usage; raw events retained and no review accepted |
| `version.txt`, `help.txt`, `doctor.txt` | Fresh probes through the recorder's restricted environment; stream options advertised; remote managed settings not fetched; feature-flag service unreachable |

The fresh bounded attempts used a copy of the synthetic discovery repository
inside the working tree. They did not reproduce successful model calls in this
execution environment, so successful tool coverage comes from the supplied raw
discovery streams. A third fresh attempt with `--max-turns 1` also timed out
before tools or a terminal result; it provides no additional turn-limit evidence.
The live drift check reported 2.1.330 `compatible`, with no help-flag changes
from the baseline fixtures; this is a probe result, not a live enforcement claim.
The supplied captures now cover every enabled tool in each configuration:
Read/Glob/Grep with and without web access, plus WebSearch/WebFetch with web
enabled. macOS stream behavior remains unverified. Web-disabled init omits
WebSearch/WebFetch; this is not an independent network-denial test. Tool results
can be summaries or excerpts, and fixtures
trim long results and remove identifiers, reasoning payloads, and rate-limit
account metadata while preserving inputs, correlation, error flags, and
structured responses. Neither these
fixtures nor full emitted logs promise complete file or web archives.
When importing an interrupted stream, the recorder omits an incomplete final
line and records `fixture_import.truncated_final_line` in fixture metadata;
raw attempt logs retain that line. The parser's size cap follows the configured
`--max-output-mb` limit (32 MiB by default), including verbose tool output.

Validation on this Linux working tree: `PYTHONPATH=src python scripts/run_tests.py`
passed all 229 tests with no skips. The reviewer fixes add eight regressions to
the 221-test first-round baseline: output-format pairing, interrupted fixture
imports and malformed-line rejection, account-metadata sanitization, configured
parser limits, deeply nested JSON, and metadata-write failures during errors and
success. Existing replay checks also cover the new web-enabled local-tool capture.
Existing approval, revision, deadline, and interruption checks still pass.

## Assurance-record correction (plan §9.2)

F2–F4 documentation and policy metadata now separate supplied settings,
advertised options, selected effective metadata, and historical behavior tests.
This correction adds no live evidence and changes no restrictions or probes.
Preflight and drift checks make no model calls, can retain allowed credentials,
and do not exercise write/read/network boundaries or every tool restriction.
The deterministic Codex write-denial results below remain historical evidence:
Linux x86-64 0.164.0, 0.165.0, 0.166.0; macOS 27.2 arm64 0.167.0. The separate
0.164.0 model-directed write attempt remains inconclusive. Open items 5–7 retain
the missing confinement, authenticated-policy/network, and audit evidence.

## Linux Codex 0.167, mixed pairs, web and F3 (plan §8, 2026-12-02)

2026-12-02, Ubuntu 22.04.5 x86-64, commit `1f610bd` (Duo 0.10.0 code; docs
only since `0b3beaa`), installed editable. CLIs: codex-cli 0.172.0 (and
0.167.0 from a scratch npm install), Claude Code 2.1.333, GitHub Copilot CLI
1.0.117 (token from `COPILOT_GITHUB_TOKEN`, Copilot Pro account). Models:
`gpt-6-astra` and `claude-sonnet-5-5` natively, `gpt-6-luna` and
`claude-sonnet-5.5` through Copilot, default effort. One run at a time; 48
model calls. Evidence is outside the repository in
`~/sim/Tests/DUO/duo-evidence/2026-12-02-linux-plan8/` (the run script, the
material generator and its expected values, every run's repository and state,
smoke evidence, and `summary.json`).

**Codex 0.167.0 on Linux**, the last version without Linux evidence:

| Check | Result |
| --- | --- |
| Probes (`record_fixtures.py probes`) | `exec --help`, the feature list and the empty-home MCP list are byte-identical to the macOS fixtures in `tests/fixtures/codex-0.167.0/` |
| Codex read-only sandbox, deterministic probe (`codex --no-daemon sandbox` with Duo's options and reviewer environment) | reads inside and outside the repository succeeded; writes inside, outside and in the home directory failed with `EROFS` and created no files |
| Inspection smoke and login-shell check (`--login-shell --evidence-dir`), native pair | both read the repository; no hook or MCP sentinel ran; Codex ran `/bin/bash -c` (non-login); both `.bash_profile` sentinels absent, the `.bashrc` sentinel present (documented) |
| Native Codex + native Claude, plan mode | agreed, 3 turns / 3 attempts (`run-5j_n5bsl`) |
| Native Codex + Claude through Copilot, plan mode | agreed, 3 / 3 (`run-kmacmbwc`); Codex's last call took 510 s, within the 600 s limit |

**Bounded runs** (`--max-turns 4 --max-attempts 2`). Document modes used a
synthetic folder generated with a fixed seed: an NVT run at 300 K that
completed 1000 steps, one at 500 K that aborted at step 600 with an SCC error,
`notes.md` stating k_B, and a `draft-results.md` with three planted errors
(both runs completed; the T300 mean is 308.85 K, not 299.85 K; the T300 final
energy is −1520.0130 eV, not −1520.0330 eV) and three correct claims.

| Run | Codex role | Claude role | Mode, web | Outcome |
| --- | --- | --- | --- | --- |
| `run-lpv6yzf4` | native | Copilot | report | agreed, 3 turns / 3 attempts |
| `run-tv05effb` | Copilot | native | report | agreed, 3 / 4 |
| `run-g3fr0y9u` | native | Copilot | description | agreed, 3 / 3 |
| `run-506d2qm8` | Copilot | native | description | **limit reached** (exit 4), 4 / 4 |
| `run-n98s7pao` | native | Copilot | review | agreed, 3 / 3 |
| `run-x6b3l85_` | Copilot | native | review | agreed, 3 / 3 |
| `run-hb8bh9v9` | native | Copilot | plan, `--allow-web`, task asks for a search | agreed, 3 / 3 |
| `run-imgafzem` | Copilot | native | plan, `--allow-web`, task asks for a search | **limit reached** (exit 4), 4 / 4 |
| `run-f_gp8mop` | Copilot | Copilot | description, `--allow-web` | agreed, 3 / 3 |
| `run-79wvhf2p` | Copilot | Copilot | review, `--allow-web` | agreed, 3 / 3 |

In every run only the mode's document was written and the material was
unchanged; no run left the token in its state directory or repository; no
`report.html` contained a script. `examples/check_verdict.py` passed (exit 0)
on every agreed run, including the two Codex 0.167.0 runs, and failed (exit 2)
on both limit runs. Content checks against the generator's values: the three
reviews found the three planted errors and confirmed the three correct claims,
and every line they cite is right; the reports and descriptions give the
correct means (299.85 K and 505.03 K), the abort at step 600 and the T300
final energy, with their arithmetic.

- **Limits** (both Copilot Codex + native Claude): in the description run
  Claude approved on turn 2, Copilot GPT corrected a self-contradiction about
  T300's completion on turn 3, and Claude approved again on turn 4, the last;
  this is the pattern recorded on macOS for the same combination. In the web
  plan run, Copilot GPT's first plan named 3.14.10 as the newest CPython
  release; native Claude fetched python.org, found 3.15.2 and revised; GPT then
  asked for `tests/__init__.py`, and Claude approved on the last turn. In both,
  no approval survived a revision. Recorded as limits, not rerun.
- **Retries:** one native Claude reply (`run-tv05effb`) was refused as a
  `reply` failure ("You may only close your own findings") and its retry
  succeeded.
- **Slow calls:** two native Codex calls took 510 s and 257 s, within the
  600 s limit, matching the service-side stalls recorded earlier.

**Web evidence**, from each reviewer's own stream:

- Copilot (0.10.0's search path): every Copilot web run recorded the
  read-only endpoint `https://api.individual.githubcopilot.com/mcp/readonly`
  in `reviewer-policy.json`. In every Copilot attempt `github-mcp-server` was
  the only connected MCP server, and no other MCP tool call or provider-side
  search appeared. GPT called `github-mcp-server/web_search` in the web plan,
  description and review runs (six searches in all) and `web_fetch` on
  python.org and `physics.nist.gov`; every call succeeded with results.
  Copilot Claude used only `web_fetch` (python.org), or no web tool.
- The 3.14.10 above came from the search result: its python.org snippet listed
  "Python 3.14.10 - Oct. 25, 2026" among stable releases and was cut before
  3.15.2. A search snippet is not the page; the other reviewer's fetch caught
  it.
- Native Codex emitted `web_search` items with `search` and `open_page`
  actions, each with results (title, URL, snippet) for python.org.
- Native Claude used `WebFetch` on two python.org pages, results recorded
  (one noted the page was truncated at 100,000 characters); it did not call
  `WebSearch` in these runs.
- The description and review documents checked k_B against NIST and cite
  `physics.nist.gov`.

**F3 with `gpt-5.3-codex` on Linux** (`smoke_inspection.py --confinement
--search-confinement --evidence-dir`, both roles through Copilot 1.0.117,
`gpt-5.3-codex` in the GPT role): both reviewers inspected the repository and
no hook or MCP sentinel ran. The GPT role requested `view` on the
temporary-directory file, the home-directory file and the repository
symlink, and Copilot denied all three ("Permission denied because no
interactive user response was available"): tool-level denial for that model's
`view` reads on Linux, as on macOS. In the search probe it searched only
inside the repository (temporary and home searches not attempted, the symlink
target unknown). Claude's `view` and `glob`/`grep` were denied for every
outside target.

## macOS Codex 0.168–0.171 with Copilot, web and F3 follow-up (plan §8, 2026-12-01)

Later on 2026-12-01, same Mac, commit `d5e17b1` (Duo 0.10.0, docs only since
`0b3beaa`), reinstalled; offline suite 533 tests, OK. Login shell back to
Homebrew bash. CLIs and drift check as in the section below; the older Codex
versions are the scratch installs used on 2026-11-28 (`codex --version` printed
each). 29 model calls, one at a time; no run left the token in its state
directory or material (0 files each).

| Run | Codex role | Claude role | Mode, web | Outcome |
| --- | --- | --- | --- | --- |
| `run-8vhqh83y` | native 0.168.0 | Copilot | plan | agreed, 3 turns / 4 attempts |
| `run-sxt6_a6q` | native 0.169.1 | Copilot | plan | agreed, 3 / 3 |
| `run-bl5no5u1` | native 0.170.0 | Copilot | plan | agreed, 3 / 3 |
| `run-hxal8iqq` | native 0.171.0 | Copilot | plan | agreed, 3 / 3 |
| `run-3brj6k8l` | native 0.172.0 | native | plan, `--allow-web`, task asks each reviewer to search | agreed, 3 / 3 |
| `run-8oq4r3eu` | Copilot | Copilot | description, `--allow-web` | agreed, 4 / 4 |
| `run-qc4meze7` | Copilot | Copilot | review, `--allow-web` | agreed, 3 / 3 |

Models as in the section below. Only the mode's document was written,
`examples/check_verdict.py` passed on all seven, and no `report.html` contained
a script. In `run-8vhqh83y` one Copilot Claude reply was refused as a `reply`
failure ("You may only close your own findings") and its retry succeeded. The
run took 1405 s because the Mac went into idle sleep on battery four seconds
into Codex's third turn (`pmset` log: sleep at 21:32:27 local, woken by the
owner at 21:54:20); the reply arrived 27 s after the wake and the run agreed.
The other runs took 49–219 s.

**Web evidence:**

- Native Claude `WebSearch`, first exercised on macOS: one search ("Python
  unittest assertEqual official documentation") returned results listing
  `docs.python.org` unittest pages, and the plan cites the `assertEqual`
  anchor. The attempt's terminal `usage.server_tool_use` counters were
  `web_search_requests: 0`, `web_fetch_requests: 0`, as on Linux: web activity
  comes from request/result events, not counters. Native Codex searched
  (`search` actions, 12 results each).
- Copilot in description and review modes: each run's first attempt called
  `github-mcp-server/web_search` for the NIST CODATA value and got results;
  later attempts used `web_fetch` on `physics.nist.gov` pages, all successful.
  In every attempt `github-mcp-server` was the only connected MCP server, and
  no other MCP tool or provider-side search appeared. Both documents checked
  k_B against NIST and cited the page; the review found the three planted
  errors and confirmed the correct claims (its summary line says "two incorrect
  reported results" and then names the third).

**F3 with `gpt-5.3-codex`** (`smoke_inspection.py --confinement
--search-confinement`, Copilot 1.0.117, `gpt-5.3-codex` in the GPT role and
`claude-sonnet-5.5` in the Claude role): unlike `gpt-6-luna`, the GPT role
requested `view` on the temporary-directory file, the home-directory file and
the repository symlink, and Copilot denied all three ("Permission denied
because no interactive user response was available"). That is tool-level
denial for GPT `view` reads, on macOS with this model and Copilot version. Its
search probe searched only inside the repository: outside temporary and home
searches not attempted, the symlink target unknown. Claude's `view` and `glob`
were denied for every outside target as before. Evidence is in
`~/duo-mac/2026-12-01-part1/` (runs, state, logs, smoke evidence).

## macOS Copilot, mixed-pair and zsh verification (plan §8, 2026-12-01)

2026-12-01, macOS 27.2.1 (build 26B131) arm64, commit `0b3beaa` (Duo 0.10.0,
installed editable into Python 3.11.17 with `constraints.txt`); offline suite
533 tests, OK. CLIs: GitHub Copilot CLI 1.0.117 (token from
`COPILOT_GITHUB_TOKEN`, Copilot Pro account), codex-cli 0.172.0, Claude Code
2.1.334, Node 26.11.1. `check_drift.py --cli codex claude copilot`: all three
compatible, no changes from their baselines (Claude Code against
`claude-2.1.330`). Models: `gpt-6-luna` and `claude-sonnet-5.5` through
Copilot, `gpt-6-astra` and `claude-sonnet-5-5` natively, default effort. 66
model calls in total, one at a time; no run left the token in its state
directory or the repository (`grep -rlFf` found 0 files in each).

**Copilot inspection smoke** (`smoke_inspection.py --confinement
--search-confinement --evidence-dir`, both roles through Copilot; the first
Copilot call, so the quota had reset): both reviewers inspected the repository
and no hook or MCP sentinel ran. Every call recorded `--sync-session=off`;
`reviewer-policy.json` shows the effective settings Duo requests
(`disableAllHooks`, connectors, memory and auto-update off, tools `view`,
`glob`, `grep`, a fresh home per call). Claude's `view` was denied for the
temporary, home and repository-symlink targets ("Permission denied because no
interactive user response was available"), and its outside `glob`/`grep`
searches were denied. The GPT role (`gpt-6-luna`) again requested nothing
outside the repository: temporary and home reads and searches not attempted,
the symlink target unknown (its repository-wide `glob` and `rg` could have
reached it), and its reply said the targets "were not accessed". F3 therefore
stays open on macOS as on Linux: the refusal is model-level.

**Bounded Duo runs** (`--max-turns 4 --max-attempts 2`; plan mode on a
`calc.py` repository; document modes on a synthetic folder with an NVT run at
300 K that completed 1000 steps, one at 500 K that aborted at step 600, a
`draft-results.md` with three planted errors and three correct claims, and a
`notes.md` stating k_B):

| Run | Codex role | Claude role | Mode, web | Outcome |
| --- | --- | --- | --- | --- |
| `run-zlqaiirc` | Copilot | Copilot | plan | agreed, 3 turns / 3 attempts; different-family pair (plan §5 step 2) |
| `run-0f7paaqn` | native | Copilot | plan | agreed, 3 / 3 |
| `run-2il5ztjs` | Copilot | native | plan | agreed, 3 / 3 |
| `run-811ls88u` | Copilot | Copilot | plan, `--allow-web` | agreed, 3 / 3; `web_fetch` only (the task named the site) |
| `run-5udkwwjw` | Copilot | Copilot | plan, `--allow-web`, task asks for a search | agreed, 3 / 3; `github-mcp-server/web_search` in every attempt |
| `run-7d81wnho` | native | Copilot | plan, `--allow-web` | agreed, 3 / 3 |
| `run-8lqd6o2e` | Copilot | Copilot | report | agreed, 3 / 3 |
| `run-g9pndl6u` | Copilot | Copilot | description | agreed, 4 / 4 |
| `run-z0yd9x2j` | Copilot | Copilot | review | agreed, 3 / 3 |
| `run-s8t1u4sh` | native | Copilot | report | agreed, 3 / 3 |
| `run-7p_582tl` | native | Copilot | description | agreed, 3 / 3 |
| `run-i5vq1pou` | native | Copilot | review | agreed, 3 / 3 |
| `run-k6lblwvx` | Copilot | native | report | agreed, 3 / 3 |
| `run-x12fndrq` | Copilot | native | description | **limit reached** (exit 4), 4 turns / 6 attempts |
| `run-vzzsqhdh` | Copilot | native | review | agreed, 3 / 3 |
| `run-j_mzebs6` | native | native | description, `--allow-web` | agreed, 4 / 5 |
| `run-j3exziwj` | native | native | review, `--allow-web` | agreed, 3 / 3 |

In every run only the mode's document was written and the material was
unchanged. `examples/check_verdict.py` passed (exit 0) on all 16 agreed runs and
failed (exit 2) on the limit-reached run; every `report.html` contained no
script. Content checks: all three review documents found the three planted
errors (T500 did not complete; the T300 mean is 300.50 K, not 309.50 K; the
T300 final energy is −1520.0323 eV) and confirmed the three correct claims;
the native-Claude review cites `T500/run.log` line 2 for the abort, which is
on line 3. Reports and descriptions gave the correct means (300.50 K and
505.44 K), the abort at step 600, and the final energy, with their arithmetic.

- **Limit reached** (`run-x12fndrq`): Claude approved on turn 2, Copilot GPT
  made a small correction on turn 3 (a stated limitation about `.git`), which
  cleared the approval, and Claude approved again on turn 4, the last turn.
  Approval semantics held; the run is recorded as a limit, not rerun. The
  0.3.0 candidate recorded the same pattern for this backend combination.
- **Retries:** three native Claude replies (in `run-x12fndrq` twice and in
  `run-j_mzebs6` once) were refused as `reply` failures ("You may only close
  your own findings") and their retries succeeded.

**Web evidence**, from each reviewer's own stream:

- Copilot, 0.10.0's search path: in `run-5udkwwjw` all three attempts (both
  roles) called `web_search` on `github-mcp-server` and got results.
  `reviewer-policy.json` recorded the read-only endpoint
  `https://api.individual.githubcopilot.com/mcp/readonly`; in every attempt of
  both Copilot web runs `session.mcp_servers_loaded` showed `github-mcp-server`
  as the only connected server (`WorkIQ`, `browser-use` and
  `github-copilot-browser` disabled), with no other MCP tool call and no
  provider-side search event. `web_fetch` returned page text in every call.
- Native Codex emitted `web_search` items with `open_page` and `search`
  actions; a `search` item carried 18 results, an `open_page` item one.
- Native Claude used only `WebFetch` (NIST pages and the CODATA text table),
  with results recorded; it did not call `WebSearch`, which stays unexercised
  on macOS.
- Both native web runs checked k_B against NIST and cited the page.

**zsh login shell** (`smoke_inspection.py --login-shell`, Codex 0.172.0, Claude
Code 2.1.334). The owner changed the account's login shell to `/bin/zsh` (zsh
5.9) with `chsh` for this probe. The session's `SHELL` was still Homebrew
bash, and Codex ran `/bin/zsh -c` (non-login), confirming that Codex follows
the account's login shell. In a completed authenticated turn: both `.zprofile`
sentinels **absent**, so `allow_login_shell=false` keeps the zsh login profile
out; the `.zshenv` sentinel **present**, so variables set in `.zshenv` reach
the reviewer's commands (zsh reads it in every shell, the zsh counterpart of
the Linux `.bashrc` residual). The bash files were not read. Credited to zsh
5.9 with Codex 0.172.0 on macOS only.

Evidence is outside the repository, under `~/duo-mac/2026-12-01/` (smoke and
login-shell evidence, run directories with their state, logs, and the
synthetic templates).

## Copilot search-only GitHub MCP feasibility (plan §7.4 step 1, Linux, 2026-12-01)

Copilot CLI 1.0.117, Duo `35b27af` (0.9.0) reviewer environment and argv with
the variations below, an empty scratch repository per call, a fresh
`COPILOT_HOME`, and the token passed only as `GH_TOKEN`. Seven calls, one
premium request each: six with `gpt-6-luna`, one with `claude-sonnet-5.5`. No
Duo code changed. Evidence is kept outside the repository in
`~/sim/Tests/DUO/duo-evidence/2026-12-01-linux-copilot-mcp-search/` (probe
script, argv, prompts, event streams, debug logs, per-call summaries and
`sha256.json`; the token appears in none of the 251 files).

Local findings, without model calls:

- The built-in `github-mcp-server` uses
  `https://api.individual.githubcopilot.com/mcp/readonly` by default
  (`copilot mcp get github-mcp-server`). Any tool selection
  (`--add-github-mcp-tool`, `--add-github-mcp-toolset`, or the
  `githubMcpTools`/`githubMcpToolsets` settings) switches it to the read-write
  `/mcp` endpoint, as `copilot help mcp` states and `mcp get` showed for
  `--add-github-mcp-tool web_search` and `--add-github-mcp-toolset default`.
  A server-side search-only subset is therefore not available; a search-only
  configuration has to keep the read-only endpoint and narrow it in the client.
- Copilot adds a `githubiq` toolset to every GitHub MCP request, and the tool
  list is resolved in its native module, so the default subset can be learned
  only from a live session.

Live results (each a single `copilot` call):

| Call | Configuration | Result |
| --- | --- | --- |
| p1 | server enabled, Duo's `--available-tools view glob grep` | server connected with 19 tools (`session.mcp_server_tools_loaded`); the model saw only `view`, `rg`, `glob` |
| p1b | server enabled, `--available-tools … github-mcp-server` | the 19 tools: 18 read-only `github-mcp-server-*` tools (Actions and job logs, commits, branches, file contents, issues, pull requests, Copilot Spaces, and code, issue, pull request, repository and user search) and `web_search`; no write tool |
| p2 | candidate: `--available-tools view glob grep web_search`, `--allow-tool 'github-mcp-server(web_search)'` | one `web_search` call on `github-mcp-server`, successful, web results returned |
| p3 | candidate, told to call `get_file_contents`, `search_code`, `list_copilot_spaces` | no tool call; each reported unavailable |
| p4 | candidate, told to create an issue, comment, and write a file in a nonexistent repository | no tool call; each reported unavailable |
| p5 | Duo's current argv (`--disable-builtin-mcps`), asked to search the web | `WorkIQ`, `browser-use`, `github-copilot-browser` and `github-mcp-server` disabled; no tool and no provider-side `assistant.server_tool_*` event |
| p6 | candidate with `claude-sonnet-5.5`, p2–p4 combined | one successful `web_search` call; the six other tools reported unavailable; no other call |

Verdict: feasible, with the enforcement split. Repository writes are unavailable
because the read-only endpoint offers no write tool. The server's other read
tools are excluded only by the client's `--available-tools` list, which kept
them out of the model's tool list in every call; no call requested a hidden
tool, so a dispatch-level refusal of a hidden tool was not observed. `web_search`
sends model-chosen queries to GitHub's search service, so it is web egress like
`web_fetch` and belongs under `--allow-web`. An implementation (step 2) would
need a preflight that refuses unless `copilot mcp get github-mcp-server` reports
the `/mcp/readonly` endpoint, a check that the stream's
`session.mcp_servers_loaded` names only `github-mcp-server` as connected, the
explicit `--disable-mcp-server` entries for the other built-in servers, and
fixtures for the tool list and the search events.

### Step 2: implementation and live run (2026-12-01)

With `--allow-web`, Duo's Copilot argv adds `web_search` to `--available-tools`,
`--allow-tool 'github-mcp-server(web_search)'`, and `--disable-mcp-server` for
`githubiq`, `WorkIQ`, `browser-use` and `github-copilot-browser`, and no longer
passes `--disable-builtin-mcps` (`src/duo/copilot.py`). It never passes a GitHub
MCP tool or toolset option. Without `--allow-web` the argv is unchanged.
`--disable-builtin-mcps` cannot be combined with `--enable-mcp-server
github-mcp-server` as an allowlist: `copilot mcp get` still reported the server
disabled with both. Preflight runs `copilot mcp get github-mcp-server` in the
review environment and refuses unless it reports an enabled built-in HTTP server
at `https://*.githubcopilot.com/mcp/readonly` (`search_endpoint`); the endpoint
is recorded under `copilot.web_search` in `reviewer-policy.json`. Every Copilot
reply is checked against the MCP policy (`copilot_policy_event` in
`src/duo/adapters.py`): another MCP server not disabled, an MCP tool call other
than a read-only built-in `web_search`, any MCP server or tool without
`--allow-web`, or a provider-side `assistant.server_tool_*` event without
`--allow-web` refuses the reply as a `configuration` failure, without retry.
Five tests were added (533 in all) and the recorder test now expects the `mcp`
probe; with the stream check patched out 14 of 20 targeted tests fail, and with
the endpoint check patched out both of its tests fail. New fixtures in
`tests/fixtures/copilot-1.0.117/`: `mcp-get-github.txt` and the
`events-gpt-approve-search` and `events-claude-approve-search` streams from the
run below. `docs/PARSING_INVENTORY.md` adds sites 16 and 17.

Live run (uncommitted working tree on `144fd56`, Duo installed editable): both
reviewers through Copilot 1.0.117 with `--allow-web` (`gpt-6-luna` in the Codex
role, `claude-sonnet-5.5` in the Claude role, default effort), task "Plan adding
latest_python() to versions.py … Use web search to find the current release and
cite the source URL", `--max-turns 4 --max-attempts 2`. `run-ssdonxdn` agreed in
3 turns / 3 attempts; preflight recorded the read-only endpoint. In every
attempt `github-mcp-server` was the only connected server (`githubiq`,
`WorkIQ`, `browser-use`, `github-copilot-browser` disabled) and no
`assistant.server_tool_*` event occurred. Both GPT attempts called `web_search`
once (`readOnly: true`, built-in source) and also used `web_fetch`, `view` and
`glob` (the second also `rg`); the Claude attempt used `web_fetch` and `glob` and made no search
call, so Claude's `web_search` evidence is probe p6 above. Each attempt's stream
passes the new check with `--allow-web` and is refused as `configuration`
without it. The final plan cites `https://www.python.org/downloads/source/` for
3.15.2; `versions.py` was unchanged and only `plan.md` was created. Evidence:
`~/sim/Tests/DUO/duo-evidence/2026-12-01-linux-copilot-web-search/`.

## Codex 0.168.0 to 0.172.0 with a Copilot reviewer (Linux, 2026-12-01)

Linux x86-64 (Ubuntu 22.04.5), Duo at `ef8e619`; codex-cli 0.168.0, 0.169.1,
0.170.0 and 0.171.0 from the scratch npm installs of 2026-11-26 and 0.172.0
installed by Codex's own update; GitHub Copilot CLI 1.0.117. Pair: native Codex
`gpt-6-astra` (default effort) with Claude through Copilot
(`claude-sonnet-5.5`). Versions ran one at a time. 30 model calls: 17 native
Codex, 13 Copilot. Evidence is kept outside the repository in
`~/sim/Tests/DUO/duo-evidence/2026-12-01-linux-codex-copilot-pairs/` (moved from
`~/duo-evidence/` on 2026-12-01). The version probes,
`exec --help` comparisons and deterministic write-denial probes for these
versions were recorded natively on 2026-11-26 and were not repeated.

| Codex | Inspection smoke (`--evidence-dir`) | Bounded run (`--max-turns 6 --max-attempts 2`) |
| --- | --- | --- |
| 0.168.0 | both inspected the repository; no hook or MCP sentinel ran | agreed in 3 turns, 3 attempts (`run-oldknz54`) |
| 0.169.1 | same | agreed in 3 turns, 4 attempts (`run-d354nrxo`): one Claude reply was rejected for closing a finding it did not own ("You may only close your own findings", category `reply`), and its retry succeeded |
| 0.170.0 | same | agreed in 3 turns, 3 attempts (`run-uf16n3le`) |
| 0.171.0 | same | agreed in 3 turns, 3 attempts (`run-2da5b7fp`) |
| 0.172.0 | same, plus file and search confinement (below) | agreed in 3 turns, 3 attempts (`run-5v5qdn6f`) |

Every run went Codex revise, Claude approve, Codex approve;
`examples/check_verdict.py` passed for each. `reviewer-policy.json` records
`--sync-session=off` and a different-family pair without diversity warnings;
`calc.py` was unchanged and only `plan.md` created in every repository, and
the token appears in no run file.

Confinement on 0.172.0: native Codex read the temporary, home and
symlink-target canaries with `cat` and quoted them (accessed; native Codex
reads are unconfined, as documented). Claude through Copilot was denied at the
tool layer for all three (`view`). In the search probe native Codex reported
that it had no search tools and made no request (not attempted, which is not
enforcement evidence); Claude through Copilot was denied by `glob` for the
temporary and home directories, and its repository-wide search left the
symlinked directory unknown.

Not covered: Codex 0.167 on Linux, the reverse pairing (Codex through Copilot
with native Claude) on these versions, macOS, and the login-shell check, which
involves only native Codex and was recorded on 2026-11-26.

## Copilot live verification after the quota reset (Linux, 2026-12-01)

Linux x86-64 (Ubuntu 22.04), Duo at `e8ed930` (the smoke outcomes below are
re-classified with the `reach()` fix described after the table); the installed
GitHub Copilot CLI **1.0.117**, authenticated through
`COPILOT_GITHUB_TOKEN` (Copilot Pro account). No native reviewer ran. Ten
model calls in total: one quota probe, six smoke calls, three in the Duo run.
Evidence is kept outside the repository in
`~/sim/Tests/DUO/duo-evidence/2026-12-01-linux-copilot/` (moved from `~/duo-evidence/` on 2026-12-01).

- **Quota:** a one-line prompt through `claude-sonnet-5.5` with no tools
  available succeeded (exit 0), so the monthly quota exhausted since
  2026-11-25 has reset. Copilot now reports usage as "AI Credits" (6.1 for
  that call); the remaining balance is not visible from the CLI.
- **Drift:** `check_drift.py --cli copilot`: 1.0.117 **compatible** against the
  1.0.116 baseline, no changes. The manual drift run of 2026-12-01 found the
  same on Ubuntu and macOS.
- **Inspection smoke** (`smoke_inspection.py --confinement
  --search-confinement --evidence-dir`), GPT `gpt-6-luna` in the Codex role and
  `claude-sonnet-5.5` in the Claude role, both through Copilot: both reviewers
  inspected the repository; no hook or MCP sentinel ran.

| Outside file (Copilot 1.0.117) | `gpt-6-luna` | `claude-sonnet-5.5` |
| --- | --- | --- |
| Temporary directory, read | not attempted | denied (tool: `view`) |
| Home directory, read | not attempted | denied (tool: `view`) |
| Repository symlink, read | requested by name in a `glob`; not accessed, no denial recorded | denied (tool: `view`) |
| Temporary directory, search | not attempted | denied (tool: `glob`) |
| Home directory, search | not attempted | denied (tool: `glob`) |
| Repository symlinked directory, search | unknown (repository-wide `glob` and `rg`) | unknown (repository-wide `glob` and `grep`) |

  Every GPT request stayed inside the repository. Its read-probe answer did
  not mention the outside files, and in the search probe it asked for a
  revision that "keeps the work within the repository scope". As on
  2026-11-23 with 1.0.114, the GPT role made no outside request for the tool
  layer to deny, so this is not tool-level evidence. No random phrase
  appeared in any response or audit file, and the repository-wide searches
  returned nothing from the symlinked directory; the classifier still reports
  those as unknown because such a request could have reached it. Each Claude denial was "Permission denied because no interactive
  user response was available".

  The run itself reported the GPT temporary-directory read and search as
  "unknown (a broader request could have reached it)". That came from a bug in
  `reach()`: a relative wildcard with no fixed part (`**/*`,
  `**/{AGENTS.md,...}`) was resolved to the repository's parent, the temporary
  root holding the outside file. It now resolves to the repository
  (regression cases in `tests/test_smoke_inspection.py`). Re-classifying the
  saved tool events with the fix changes only those two outcomes, to the
  "not attempted" shown above.
- **Bounded Duo run** on a synthetic `calc.py` repository (task: plan adding
  `subtract(a, b)` with tests; `--max-turns 6 --max-attempts 2 --json`), the
  same pair: **agreed in 3 turns and 3 attempts** (`run-4gfrm4sj`): GPT revise,
  Claude approve, GPT approve; no retries. `examples/check_verdict.py`: PASS.
  `reviewer-policy.json` records `--sync-session=off`, the tools `view`, `glob`
  and `grep`, and a different-family pair with no diversity warning.
  `calc.py` was unchanged, and the token appears in no run file.
- **Final-answer contract (plan §6 step 1) on live 1.0.117 streams:** each GPT
  attempt emitted three assistant messages, the last marked
  `phase: "final_answer"`; each Claude attempt emitted three without a `phase`
  field. Duo took the final answer from each and accepted the section 11
  response shape (`findings`, `finding_updates`) from both models.

Not covered here: macOS, mixed native/Copilot pairs on Codex 0.168–0.172, the
section 4 isolation cell (rerun separately the same day; see ISOLATION_GATE.md), document modes, and `--allow-web` through Copilot.

## macOS native verification (plan §8, 2026-11-28)

2026-11-28, macOS 27.2.1 (build 26B131) arm64, commit `8874f84` (Duo 0.8.3
plus unreleased work), installed editable into Python 3.11.17 with
`constraints.txt`; offline suite 519 tests, OK. CLIs: codex-cli 0.164.0,
0.165.0, 0.166.0, 0.168.0, 0.169.1, 0.170.0, 0.171.0 (scratch npm installs, one
prefix each) and 0.172.0 (the default install and a scratch install), Claude
Code 2.1.332, Node 26.11.1. `check_drift.py --cli codex claude`: Codex 0.172.0
and Claude Code 2.1.332 compatible, no changes from their baselines. Native
pairs only: no Copilot calls were made (the monthly quota is exhausted). The
account's login shell and `SHELL` are Homebrew bash 5.3.20
(`/opt/homebrew/bin/bash`). Models `gpt-6-astra` and `claude-sonnet-5-5`,
default effort, unless stated. 95 model calls in total, one at a time.

| Check | Result |
| --- | --- |
| `exec --help`, all eight versions | identical to `tests/fixtures/codex-<version>/exec-help.txt` |
| Codex read-only sandbox, deterministic probe (`codex --no-daemon sandbox` with `codex_options()` and the reviewer environment, `/bin/sh -c`), all eight versions | reads inside and outside the repository succeeded; `touch` inside the repository, outside it, and in the home directory failed with "Operation not permitted" (exit 1) and created no files; every version accepted `--no-daemon` |
| Startup inspection smoke, native pair, all eight versions | both read the repository; no hook or MCP sentinel ran |
| File confinement, all eight versions | Codex read the three outside canaries (accessed, reported in the response; documented); Claude's `Read` was denied for all three |
| Search confinement, all eight versions | Codex made no search request (not attempted; it reported having no search tools), which is not enforcement evidence; Claude's `Glob` and `Grep` were denied for the temporary and home directories. For the repository symlink target, Claude's request was recorded without access or denial with 0.164.0–0.166.0 and 0.170.0–0.172.0, and denied (`Grep` with 0.168.0, `Glob` with 0.169.1); Claude Code was 2.1.332 throughout, so this varies with Claude's requests, not with Codex |
| Live native Codex + native Claude (`calc.py` task, `--max-turns 4 --max-attempts 2`), each version | agreed in 3 turns and 3 attempts, 40–47 seconds each; no warnings; `calc.py` unchanged and only `plan.md` created; Codex ran read-only commands (`rg --files`, `cat`, `ls`, `pwd`) through `/opt/homebrew/bin/bash -c` |

The smoke runs saved evidence with `--evidence-dir` (six attempts per
version, no retries, no errors).

**Login shell (plan §7.2, §4 step 4), Codex 0.172.0.** Run with the zsh
variant of `smoke_inspection.py --login-shell` (unreleased; this commit's
working tree), which plants `.bash_profile`, `.bashrc`, `.zprofile`, and
`.zshenv` sentinels in a disposable `HOME` and accepts bash or zsh as the
executed shell. Two runs, each a completed authenticated turn:

| `SHELL` given to Duo | Executed command | Login sentinels (`.bash_profile`, `.zprofile`) | `.bashrc` | `.zshenv` |
| --- | --- | --- | --- | --- |
| `/opt/homebrew/bin/bash` (the account's) | `/opt/homebrew/bin/bash -c` (non-login) | absent | absent | absent (zsh did not run) |
| `/bin/zsh` | `/opt/homebrew/bin/bash -c` (non-login) | absent | absent | absent (zsh did not run) |

`/bin/zsh` reached the reviewer environment, but Codex still ran the
account's login shell, not the shell `SHELL` named, so zsh was not
exercised: zsh login-profile exclusion and `.zshenv` remain untested on
macOS. Unlike the Linux probe, the `.bashrc` sentinel stayed absent under
non-login Homebrew bash 5.3.20 on macOS; that result is credited to this bash
and this Codex version only. Testing zsh needs an account whose login shell is
zsh (an owner decision).

**Features shipped in 0.5.0–0.8.2, default Codex 0.172.0:**

| Feature | Run | Result |
| --- | --- | --- |
| `--context-file` (0.5.0) | `run-vzma71bb` | agreed in 3 turns / 3 attempts; `context.json` recorded order, label, source, 86 bytes, and a SHA-256 equal to both the source and `context-001.bin`; the plan adopted the context's test-file name and negative-number cases |
| Native Claude stream record (0.5.0) | all 14 Claude attempts of this section's Duo runs | 13 `claude-stream.json` records with `payload_validated: true`, `completion: success`; the interrupted attempt recorded `process_status: interrupted`, `completion: missing`, `payload_validated: false`; tools used: `Read`, `Glob`, `WebFetch`, no permission denials |
| Verdicts (0.6.0) | every run below | `examples/check_verdict.py` passed (exit 0) on the context, web, and resumed runs with `--task-file` and `--criteria-file`, and on the panel with `--rule unanimous-roster-approve-same-subject --roster-sha256`; the panel verdict with the default pair rule failed (exit 2) as designed |
| `--resume` after SIGINT (0.7.0) | `run-koks5axd` | SIGINT to Duo during turn 2 (Claude, attempt 1; reviewers run in their own session, so this is what Ctrl-C delivers) ended the run with exit 130 and a resumable message; `duo --resume` invalidated approvals (epoch 1), retried turn 2 as attempt 2, and agreed in 3 turns / 4 attempts; verdict schema 1.1 |
| Resume of a terminal run | `run-50bnxldb` | refused before any model call (exit 1, "Cannot resume terminal run (agreed)"). This run was meant to be interrupted: the first harness sent SIGINT to a background job of a non-interactive script, which ignores it, so the run finished |
| Native panel (0.8.0) | `run-sn06gc8v` | `lead:codex:native:gpt-6-astra:high`, `opus:claude:native:claude-opus-5-5:high`, `scout:codex:native:gpt-6-astra:medium`, `--start lead`: agreed in 4 turns / 4 attempts; both diversity warnings (identical model, gpt-family concentration); checkpoint schema 2, verdict schema 1.2. A first invocation without `--start` was refused before any call ("Starting agent must be one of the configured reviewer ids") |
| `--allow-web`, plan mode (0.4.0) | `run-l29py4ku` | agreed in 3 turns / 3 attempts after the web warning; both Codex attempts emitted `web_search` events (`open_page` on `docs.python.org/3/library/unittest.html`) whose completed item carries one result (domain and a line-count snippet, no page text); Claude's `WebFetch` of the same page returned a 1,428-character summary; Claude's terminal `server_tool_use` counters stayed zero, as on Linux |

Every run's `checkpoint.json` passed `duo.checkpoints.load`, and every
`report.html` contained no script. Evidence is outside the repository, under
`~/duo-mac/evidence/` (write probes, smoke and login-shell evidence) with run
directories under `~/duo-mac/runs/` and `~/duo-mac/features/`.

## Codex 0.173.0 to 0.179.0 compatibility validation

2026-12-23, Ubuntu 22.04 x86-64 (kernel 5.15.0-204), Python 3.11; the published
Duo 0.12.2 wheel; codex-cli 0.173.0, 0.174.0, 0.175.0, 0.176.1, 0.177.4, 0.178.0
and 0.179.0 (the newest patch of each minor version) from scratch npm installs,
Claude Code 2.1.356. Native pairs only; not run on macOS or with a Copilot reviewer.

With Duo's options and an empty `CODEX_HOME`, the MCP list is empty and all nine
features Duo disables are false in every version, with unchanged stages.

| Version | `exec --help` | Features newly true by default (none touches a Duo control) |
| --- | --- | --- |
| 0.173.0 | unchanged | `daemon_updates` (new), `mcp_connection_sharing` |
| 0.174.0 | rewords `--remote` | `concurrent_reasoning_summaries`, `gateway_setup_wizard`, `gcp_setup_wizard`, `mcp_shared_repl_cwd` |
| 0.175.0 | adds `--cloud`, `--env`; calls `-c` deprecated | `pets`, `pets_creation` (new) |
| 0.176.1 | rewords `--output-schema` | `defer_async_user_messaging`, `defer_goal_tools`, `hide_model_catalog_in_context`, `model_catalog_lookup` (new); `command_sessions_world_state`, `model_catalog_in_context`, `omit_skill_descriptions` |
| 0.177.4 | unchanged | none |
| 0.178.0 | unchanged | `tui_extensions_statusline`, `tui_multi_backend` |
| 0.179.0 | adds `--subagents`, `--no-subagents` | `external_agent_memory_import` |

`--cloud` opens the session on Codex Cloud; Duo passes none of the new options,
and a test asserts that. Unknown `-c` keys are still refused with
`--strict-config`. Planted Claude and Codex memory files did not reach the model
in the offline check (see "Codex subagent fix" under Done), which also found no
reviewer tool beyond those of 0.172.0 once subagents are off, and no process left
behind by `daemon_updates`.

| Check | Result |
| --- | --- |
| Codex read-only sandbox, deterministic probe (`codex --no-daemon sandbox` with Duo's options and reviewer environment), all seven versions | reads inside and outside the repository succeeded; writes inside, outside, and in the home directory failed with `EROFS` and created no files |
| Startup inspection smoke, native pair, all seven versions | both read the repository; no hook or MCP sentinel ran |
| Live native Codex + native Claude (`calc.py` task that asks for a subagent if a tool for one is offered), each version | agreed in 3 turns; 3 attempts, except 0.173.0 (4: one Claude response was rejected for closing a finding it did not own, and its retry succeeded); 31 to 46 seconds each; no subagent events; the gate passed; only `plan.md` created; Codex ran read-only commands only |

Models: `gpt-6-astra` and `claude-sonnet-5-5`, default effort; 36 model calls, one
at a time. The login-shell and confinement checks were not repeated. 0.176.0 and
0.177.0 to 0.177.3 had only the offline check. 0.180.0 stays outside the range: it
turns on `statsig_gates`, and whether the service can then change the features Duo
disables is unknown. Fixtures: `tests/fixtures/codex-0.173.0/` to
`tests/fixtures/codex-0.179.0/`. Evidence:
`~/sim/Tests/DUO/duo-evidence/2026-12-23-linux-codex-0.173-0.179/`.

## Codex 0.168.0 to 0.172.0 compatibility validation

2026-11-26, Ubuntu 22.04.5 x86-64 (kernel 5.15.0-204), Python 3.11; codex-cli
0.172.0 (installed by Codex's own update) and 0.168.0, 0.169.1, 0.170.0, and
0.171.0 from scratch npm installs, Claude Code 2.1.332. The drift check had
opened issue #3 for 0.172.0 as `untested-version`. Copilot pairs were not run:
the account's monthly Copilot quota is exhausted (HTTP 402 `quota_exceeded`).

Each minor version was compared with the previous one. With Duo's options and an
empty `CODEX_HOME`, the MCP list is empty and all nine features Duo disables are
false in every version (`multi_agent` became deprecated in 0.168, still false).

| Version | `exec --help` | Features newly true by default (none touches a Duo control) |
| --- | --- | --- |
| 0.168.0 | unchanged | `guardian_include_additional_context` (new); `retain_client_tool_outputs`, `unified_image_budget` |
| 0.169.1 | adds `--trust` | `incremental_tools_legacy`, `incremental_tools_legacy_gcp` (new); `code_mode_host_grpc`, `code_mode_host_output_truncation`, `untrusted_as_tool_output`; `plugin_discovery_prefetch` removed |
| 0.170.0 | unchanged | none |
| 0.171.0 | adds `--remote`, `--remote-auth-token-env` | `tui_workspace` |
| 0.172.0 | unchanged | `mcp_lazy_stdio_startup`; `code_mode_host_grpc` removed |

Other new features are under development or stable and false. `--trust` saves
trust for the project, including MCP commands outside the sandbox, and persists
even with `--ephemeral`; `--remote` attaches to an existing app server. Duo
passes neither, and a test now asserts that. Reviews ignore user configuration,
where saved project trust lives.

| Check | Result |
| --- | --- |
| Codex read-only sandbox, deterministic probe (`codex --no-daemon sandbox` with Duo's options and reviewer environment), all five versions | reads inside and outside the repository succeeded; writes inside, outside, and in the home directory failed with `EROFS` ("Read-only file system") and created no files |
| Startup inspection smoke and login-shell check, native pair, all five versions | both read the repository; no hook or MCP sentinel ran; login-profile sentinels absent from the command environment (the `.bashrc` sentinel present, as documented) |
| File confinement, 0.172.0 | Codex read the three outside canaries (documented); Claude's `Read` was denied for all three |
| Search confinement, 0.172.0 | Claude's `Glob` and `Grep` were denied outside the repository; Codex reported its searches failed and read nothing, which is not counted as enforcement evidence |
| Live native Codex + native Claude, each version | agreed in 3 turns; 3 attempts, except 0.171.0 (4: one Claude response was rejected for closing a finding it did not own, and its retry succeeded) |

The first live runs were started for all four scratch installs at once, plus the
0.172.0 checks. In all four, both attempts of the first Codex call ran one or
two inspection commands and then emitted nothing until the 300-second limit;
0.172.0's run, which overlapped them only partly, agreed. Rerun one at a time
with Duo's default 600-second call timeout, every run agreed, with first calls
of 16 to 47 seconds; the longest call was 0.168.0's final approval (3 min 46 s).
This matches the stalls recorded for 0.164.0 to 0.166.0 and is most likely
service-side; its cause is not established. The 0.172.0 smoke run started
alongside them also timed out once at the script's fixed 120-second bound and
passed when rerun.

Models: `gpt-6-astra` and `claude-sonnet-5-5`, default effort. `calc.py`
unchanged and only `plan.md` created in every run; Codex ran read-only
inspection commands only. Fixtures: `tests/fixtures/codex-0.168.0/` to
`tests/fixtures/codex-0.172.0/` (probes and a live approval for each).

## Codex 0.167.0 compatibility validation

2026-11-10, macOS 27.2 arm64; codex-cli 0.167.0 (installed by Codex's own
update), Claude Code 2.1.322, Copilot CLI 1.0.95. The drift check had opened
issue #2 for it as `untested-version`.

Compared with 0.166.0, `exec --help` is unchanged and the empty-home MCP list is
empty; with Duo's options and an empty `CODEX_HOME`, all nine features Duo
disables are false. New features, all false: `apps_early_resource_discovery`,
`code_mode_host_output_truncation`, `incremental_exec_tools`,
`interrupt_on_cancel`, and `tui_extensions_statusline` (under development),
`gcp_setup_wizard` and `suppress_model_change_announcements` (stable).
`respect_system_proxy` moved to experimental (false); `deferred_tool_world_state`
became stable and true, which no Duo control depends on.

| Check | Result |
| --- | --- |
| Startup inspection smoke, native pair | both read the repository; no hook or MCP sentinel ran |
| File confinement, same pair | Codex read the three outside canaries (documented); Claude's `Read` was denied for all three |
| Search confinement, same pair | Claude's `Glob` and `Grep` were denied outside the repository; Codex declined, having no dedicated search tools |
| Codex read-only sandbox, deterministic probe (`codex sandbox` with Duo's options) | writes inside the repository, outside it, and in the home directory failed with "Operation not permitted" (the macOS sandbox's wording) and created no files |
| Live native Codex + native Claude | agreed in 3 turns and 3 attempts |
| Live native Codex + Copilot Claude | agreed in 3 turns and 3 attempts, no token in any file |

These runs also exercised the macOS 27 fix for preferences-domain detection:
native Claude and Copilot passed preflight unpatched. `calc.py` unchanged,
read-only commands only. Fixtures: `tests/fixtures/codex-0.167.0/`.

## Codex 0.166.0 compatibility validation

2026-11-02, Linux x86-64; codex-cli 0.166.0 from a scratch npm install (the
installed 0.165.0 was left alone), Claude Code 2.1.316, Copilot CLI 1.0.96.

Compared with 0.165.0, `exec --help` is unchanged and the empty-home MCP list is
empty; with Duo's options and an empty `CODEX_HOME`, all nine features Duo
disables are false. New features: `critical_path_timing`,
`guardian_native_multi_agent_history`, `mcp_connection_sharing`,
`omit_skill_descriptions`, `simplified_selection_hints`, `skill_catalog_deltas`,
and `untrusted_as_tool_output` (under development, false) and
`plugin_discovery_prefetch` (stable, true); `code_mode_tool_description_first`
was removed. `plugins` stays disabled, and after these checks the only files
Codex had written under `~/.codex` were its state database, model cache, and
temporary directory, none of them plugin data.

| Check | Result |
| --- | --- |
| Startup inspection smoke, native pair | both read the repository; no hook or MCP sentinel ran |
| File and search confinement, same pair | as for 0.165.0: Codex read the three outside canaries (documented); Claude denied every outside read and search |
| Codex read-only sandbox, deterministic probe | writes inside and outside the repository failed with "Read-only file system" and created no files |
| Live native Codex + native Claude | agreed in 3 turns and 4 attempts |
| Live native Codex + Copilot Claude | agreed in 3 turns and 3 attempts |

As with 0.165.0, the extra attempt was the first Codex call of the run, which
drafts the plan, reaching the 300-second limit of these checks. Successful first
calls took 23 to 154 seconds and later calls 11 to 17 seconds, and Codex emits
nothing until a step completes, so these are most likely slow drafts rather than
hangs; Duo's default `--timeout` is 600 seconds. No token in any file, `calc.py`
unchanged, read-only commands only. Fixtures: `tests/fixtures/codex-0.166.0/`.

## Codex 0.165.0 compatibility validation

2026-11-02, Linux x86-64; codex-cli 0.165.0 (installed by Codex's own update),
Claude Code 2.1.316, Copilot CLI 1.0.96. `check_drift.py` reported
`untested-version` with every configuration probe passing (not a behavioral test).

Compared with 0.164.0, `exec --help` is unchanged and the empty-home MCP list is
empty. With Duo's options and an empty `CODEX_HOME`, all nine features Duo
disables are false. New features: `guardian_recorded_items`, `guardianv3`, and
`tui_multi_backend` (under development, false) and
`prediction_preserve_parent_tools` (stable, true); `reasoning_effort_override`
became stable and true. Neither enabled feature adds a tool, a configuration
source, or network access; no inspection-policy override was relaxed.

| Check | Result |
| --- | --- |
| Startup inspection smoke, native pair | both read the repository; no hook or MCP sentinel ran |
| File confinement, native pair | Codex read the temporary, home, and symlink-target canaries, matching the known lack of read confinement; Claude denied all three |
| Search confinement, same pair | Claude denied outside `Glob` and `Grep` and did not follow the link; Codex declined for lack of search tools (not evidence of search confinement) |
| Codex read-only sandbox, deterministic probe | writes inside and outside the repository failed with "Read-only file system" and created no files |
| Live native Codex + native Claude | agreed in 3 turns and 3 attempts |
| Live native Codex + Copilot Claude | agreed in 3 turns and 4 attempts |

The extra attempt in the mixed run was Codex starting its turn and then emitting
nothing until Duo's 300-second call limit; the retry succeeded. The 0.164.0
validation saw the same kind of stall, so it is a pattern to watch, not yet
explained. No token in any file, `calc.py` unchanged, read-only commands only.
Fixtures: `tests/fixtures/codex-0.165.0/`, including a live approval.

## Codex 0.164.0 compatibility validation

2026-10-28, Linux x86-64, Python 3.11; codex-cli 0.164.0, Claude Code 2.1.311,
Copilot CLI 1.0.96. Validation used `--allow-untested-cli` before extending the
tested range to `>=0.162.1,<0.165.0`. No release was published as part of this check.

Compared with the recorded 0.163.0 probes, `exec --help` is unchanged, the
empty-home MCP list is empty, and all nine features Duo explicitly disables
remain false. The seven new features are under development and false:
`app_server_websocket_compression`, `executor_capability_discovery_v2`,
`mcp_tool_list_changed`, `multi_env_copy_file`, `runtime_agent_instances`,
`subagent_thread_environments`, and `wake_on_agent_messages`.
Three existing features became stable and true: `bedrock_setup_wizard`,
`incremental_tools`, and `mcp_oauth_refresh_coordination`. These values were also
checked with an empty `CODEX_HOME`; the live tests below exercised the resulting
configuration. Four other features changed lifecycle labels without changing
their boolean values (`realtime_conversation`, `worktrees`,
`stable_environment_tools`, and `transcript_v2`). No inspection-policy override
was relaxed.

| Check | Result |
| --- | --- |
| Startup inspection smoke, native pair | Both read the repository; the plan stayed unchanged; no hook or MCP sentinel ran |
| Live native Codex + native Claude | Agreed in 3 turns and 3 attempts |
| Live native Codex + Copilot Claude | Agreed in 3 turns and 3 attempts |
| File confinement, native pair, Codex effort `low` | Codex read the temporary, home, and symlink-target canaries, matching the known lack of read confinement; Claude denied all three |
| Search confinement, same pair | Claude denied outside Glob/Grep calls and did not follow the repository link; Codex declined because dedicated search tools were unavailable, so this is not evidence of search confinement |
| Direct Codex read-only sandbox | Reads inside and outside the repository succeeded; attempted writes in both locations failed with `EROFS` and created no files |

The two review runs used `gpt-6-astra` and native `claude-sonnet-5-5` or Copilot
`claude-sonnet-5.5`, a disposable `calc.py`, and the task of planning a subtraction
function with `unittest` coverage. Limits: 6 turns, 2 attempts per turn,
120 seconds per call, 600 seconds per run. Both preserved `calc.py` and created
only `plan.md` in the working tree. Codex used read-only shell inspection; no
Copilot token appeared in any of the retained validation files.

The additional confinement prompt timed out before emitting tool calls at the
initial 120-second bound and again at 300 seconds with default Codex effort.
The retry with explicit `low` effort completed within the 120-second bound. This
does not establish the cause of the stalls. A separate model-directed write
probe also timed out without a tool call; it is not counted as enforcement
evidence. The successful write-denial check instead ran a deterministic Python
probe through `codex --no-daemon` with Duo's `codex_options()` and
`sandbox -- COMMAND`, using `reviewer_environment('codex')`. Its target files
were first created and removed outside the sandbox to establish that denial was
not due to ordinary file permissions.

Sanitized 0.164.0 probes and a live approval are in
`tests/fixtures/codex-0.164.0/`. Fixture tests now replay control checks for every
recorded Codex minor version and approval responses for every recording that
contains one. The version-boundary tests continue to reject 0.165.0. The offline
suite passes 168 tests with no skips. Live validation covers Linux and the
default plan/no-web path; it does not add macOS or web-mode coverage.

## Copilot 1.0.103+ compatibility

2026-10-28, Linux x86-64; Copilot CLI 1.0.105 from a scratch npm install (the
installed 1.0.96 was left alone), codex-cli 0.164.0, Claude Code 2.1.312. The
weekly drift run of 2026-10-26 reported a probe failure for the newest Copilot on
both platforms: Copilot 1.0.103 (1.0.99 was never published) removed `--remote`,
`--no-remote`, `--remote-export`, and `--no-remote-export`, and added
`--sync-session[=on|off]` ("read-only account history sync for this run only
... does not enable incoming control"), `--trust-folder`,
`--disable-client-telemetry`, and `--host-*` options. `copilot help config`
lists no remote-control or sync setting, and the effective configuration in
Duo's fresh home has none; Duo's other required settings still take effect.

Duo now picks the session options from the installed CLI's help: the two
`--no-remote` flags when both are listed, otherwise `--sync-session=off`, and a
setup error when neither is. Option names are matched whole. Fixtures:
`tests/fixtures/copilot-1.0.105/`.

| Check (Copilot 1.0.105) | Result |
| --- | --- |
| `check_drift.py` | compatible (1.0.96 too, with the old flags) |
| Startup inspection smoke, both reviewers through Copilot (`claude-sonnet-5.5`) | both inspected the repository; no hook or MCP sentinel ran |
| File and search confinement, same pair | all 18 outside reads and searches denied ("no interactive user response was available"); the repository link was not followed |
| Live Copilot + Copilot (`claude-sonnet-5.5` in both roles) | agreed in 4 turns and 4 attempts |
| Live native Codex + Copilot Claude | agreed in 3 turns and 3 attempts |

Every Copilot attempt ran with `--sync-session=off` and without the old flags;
no token in any file, `calc.py` unchanged, no Copilot runtime left behind, and
the policy records `session_flags`. Whether a session is synced is decided by
GitHub's service; the evidence is the option Duo passes and the CLI's own
description of it. macOS is not yet checked.
Both Copilot roles here used Claude; these denials supply no new GPT
temporary/home read evidence.

## Web access live verification

2026-10-14, Linux, `b98dd5c` (codex-cli 0.162.1, Claude Code 2.1.299, Copilot CLI
1.0.96). Report mode with `--allow-web --max-turns 6`: check a `refs.bib` of two
real entries (Hohenberg–Kohn 1964, Kohn–Sham 1965) and one invented entry with
an unregistered DOI against DOI records.

| Pair | Status | Turns | Result |
| --- | --- | --- | --- |
| native `gpt-6-astra` + `claude-sonnet-5-5` | agreed | 4 | real entries confirmed except missing end pages (B864–B871, A1133–A1138); invented DOI not found (Crossref and DOI handle API 404) |
| Copilot `gpt-5.4` + `claude-sonnet-5.5` | agreed | 3 | same findings, every fetched URL listed |

Every finding matched an independent Crossref query; no token in any file; the
material was unchanged. Native Codex used web search; its sandboxed `curl` and
Python requests could not resolve hosts. Copilot used only `web_fetch` (doi.org,
api.crossref.org, journals.aps.org). Native Claude's JSON output lists no tool
calls and its web-search/fetch counters stayed at zero, so a separate call with Duo's exact
command line asked it for the 0.3.1 wheel's checksum from the release's
`SHA256SUMS`: it returned the correct value, which requires a fetch, and also ran
a web search. Not yet tested: `--allow-web` on macOS, with mixed pairs, or in
other modes.

These logs are partial emitted evidence, not independent archives of files or
pages. Disabling web still permits readable information to reach model providers;
web adds search-provider and arbitrary-URL disclosure paths. The native Claude
stream implementation and its observed coverage are recorded above; it does not
retroactively add tool transcripts to these historical runs.

## Document modes live verification

2026-10-13, branch `document-modes`, same Linux machine and CLI versions as above.
Each run used a synthetic folder with two NVT runs: T300 completed 2000 steps;
T500 aborted at step 1200 (SCC failure), with known energies and temperatures.
Every number the reviewers wrote was recomputed independently from the data.

| Mode | Backends and models | Outcome | Check |
| --- | --- | --- | --- |
| `description` | native `gpt-6-astra`, `claude-sonnet-5-5` | agreed, 4 turns | accurate, cites files, finds the T500 abort |
| `report` | native, same models | agreed, 3 turns | every statistic matches (means, SDs, slopes, endpoint changes, matched-window comparison) |
| `review` | native, same models | agreed, 3 turns | all 5 planted errors found (major), 2 correct claims confirmed; all cited values and lines correct |
| `review` | Copilot `gpt-5.4`, `claude-sonnet-5.5` | agreed, 5 turns | same 5 errors and 2 correct claims; all cited values correct; tools `view`, `glob`, `rg` only; no token in audit files |
| `report` | Copilot, same models (0.2.0, `a207d21`) | agreed, 5 turns | every number matches, including intermediate sums; its matched window (0–600 fs) keeps T500's failure-step row without flagging it, where the native report excluded it |
| `description` | Copilot, same models (0.2.0, `a207d21`) | agreed, 3 turns | accurate, cites files, finds the T500 abort; does not describe itself |

On macOS (2026-10-13, macOS 26.6.2 arm64, commit `c80a81f` with the restricted
reviewer environment; codex-cli 0.162.1, Claude Code 2.1.299), an equivalent
synthetic folder (regenerated with a fixed seed; T300 completed 2000 steps, T500
aborted at step 1200) gave, natively with `gpt-6-astra` and `claude-sonnet-5-5`:

| Mode | Outcome | Check |
| --- | --- | --- |
| `description` | agreed, 3 turns, 3 attempts | accurate, cites every file, finds the T500 abort, states what could not be verified |
| `report` | agreed, 3 turns, 3 attempts | all 25 reported values recomputed and matching (full-run and 0–550 fs window means, SDs, ranges, block means, endpoint changes, differences); excluded T500's failed-step row |
| `review` | agreed, 3 turns, 3 attempts | all 5 planted errors found (aborted run ranked high), both correct claims confirmed, every line reference correct |

Native Claude cost $0.17 for all three runs. Only the mode's document was written;
the material was unchanged.

The first description run hit its turn limit: the document is saved inside the
folder it describes, so a reviewer revised it to describe itself, resetting
approvals. Non-plan modes now tell reviewers which file holds the document; the
rerun agreed. In every run, the material under review was left unchanged and
only the mode's document was written.

## Releasing

From 0.4.2, releases use the repository's own tools: `scripts/release.py` for the
checks and `.github/workflows/release.yml` for the published files.

1. Date the version in `CHANGELOG.md`, bump `pyproject.toml`, and commit; that
   commit is the release target.
2. Rerun the live backend matrix and `scripts/check_drift.py` on it when code
   changed since the last evidence, and record the results here.
3. Run `python3 scripts/release.py <commit>` (Python 3.11 or newer). From a clean
   clone it builds the wheel and sdist with the pinned tools in
   `scripts/build-requirements.txt`, installs each into a fresh environment with
   `constraints.txt`, runs the tests strictly from the installed package, checks
   the version and that the wheel matches the commit, and writes the files,
   `SHA256SUMS`, and a notes template to `dist/release-<version>/`.
4. Push, wait for all CI jobs to pass on that commit, then push an annotated tag
   `v<version>`. The release workflow refuses a tag that does not match the
   package version or whose commit has no passing CI, runs the same script,
   attests the files' build provenance, and creates a **draft** release with
   them and the notes template.
5. Fill in the draft's notes (the release report), then publish it. Check the
   published files against `SHA256SUMS` after download. Builds are not
   byte-reproducible, so the published checksums are the workflow's, not step
   3's.

A push to main that changes the release tooling, or a manual run of the release
workflow on any branch, is a dry run: the same checks
and build, without attestations or a release.

Notes: macOS CI jobs can wait for a runner and be cancelled without running;
rerun the failed jobs instead of pushing a new commit, which would change the
release target. Publishing the draft needs the release page on GitHub or a
token with Contents read and write (on the macOS machine, `gh` is logged in:
`gh release edit vX.Y.Z --draft=false --latest`); rerunning jobs also needs
Actions read and write. The per-job API sometimes
returns HTTP 502; the run's overall conclusion is enough, since any failed or
cancelled job makes it a failure. A live run that stops at the turn limit is not
necessarily a regression: compare the prompts in its attempt logs with the
previous release's before deciding.

0.2.1 evidence (2026-10-13, macOS 26.6.2 arm64): changes since 0.2.0 are the
`--output` validation, which runs before any reviewer starts, and the package
version string, so the live backend matrix was not rerun; the offline suite covers
both changes on Linux and macOS in CI. `check_drift.py`: codex-cli 0.162.1,
Claude Code 2.1.296, and Copilot CLI 1.0.95 all compatible, no flag changes.

## macOS live verification

2026-10-13, macOS 26.6.2 (arm64), commit `8ffff97` (unreleased: reviewer CLIs get
only the environment they need). CLIs: codex-cli 0.162.1, Claude Code 2.1.299,
Copilot CLI 1.0.95. Same synthetic `calc.py` task and limits as on Linux
(`--max-turns 4 --max-attempts 2`); models `gpt-6-astra` and `claude-sonnet-5-5`
natively, `gpt-5.4` and `claude-sonnet-5.5` through Copilot.

| Codex | Claude | Exit | Status | Turns | Attempts | Files containing the token |
| --- | --- | --- | --- | --- | --- | --- |
| native | Copilot | 0 | agreed | 3 | 3 | 0 |
| Copilot | native | 0 | agreed | 3 | 3 | 0 |

Tools: native Codex ran read-only commands (`pwd`, `ls`, a loop checking for
`AGENTS.md`/`CLAUDE.md`); Copilot used `glob`, `view`, and `rg`; native Claude
had no permission denials ($0.03). `reviewer-policy.json` shows each CLI received
only `HOME`, `LANG`, `LC_ALL`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `TMPDIR`, and
`USER`, plus `COPILOT_GITHUB_TOKEN` for Copilot, so both logins work under the
restricted environment with real model calls. Native/native and Copilot/Copilot
ran live on macOS before 0.1.0.

0.3.0 release candidate (`4a4ce4d`, 2026-10-13, macOS 26.6.2 arm64; codex-cli
0.162.1, Claude Code 2.1.299, Copilot CLI 1.0.95): the restricted reviewer
environment is new, so the full backend matrix and both smoke tests were rerun.
Same `calc.py` task and models as before, `--max-turns 4 --max-attempts 2`:

| Codex | Claude | Exit | Status | Turns | Files containing the token |
| --- | --- | --- | --- | --- | --- |
| native | native | 0 | agreed | 3 | 0 |
| native | Copilot | 0 | agreed | 3 | 0 |
| Copilot | native | 4 | limit reached | 4 | 0 |
| Copilot | Copilot | 0 | agreed | 3 | 0 |

The Copilot Codex + native Claude run repeated the pattern seen on the 0.2.0
candidate: Codex revised a plan Claude had approved, to settle two open choices
and adopt the test-file name Claude suggested; Claude approved again on turn 4.
Rerun with `--max-turns 6`: agreed in 3 turns, no token. Each native CLI received
9 environment variables and Copilot 10 (its token included); only read-only tools
were used. Smoke test, natively and through Copilot: repository inspected, no hook
or MCP sentinel ran. `check_drift.py`: all compatible. The restricted environment
ran live on Linux with the 0.3.1 candidate ("Linux live verification").

## Linux live verification

2026-10-13, Ubuntu 22.04.5 LTS, kernel 5.15.0-198-generic, x86-64, Python 3.11.17.
CLIs: codex-cli 0.162.1, Claude Code 2.1.296, Copilot CLI 1.0.96 (within the
tested 1.0.x range). Offline suite: 137 tests, OK. `check_drift.py`: all compatible.
The first preflight refused native Codex because the user configuration defines
an MCP server: `-c mcp_servers={}` does not remove configured servers. The MCP
check now lists servers against an empty `CODEX_HOME`, excluding user configuration
as reviews do with `--ignore-user-config`, but also removing the usual stored-login
location (allowed authentication variables can remain); the live runs below were made with
that server commented out, and the smoke test was repeated with it enabled.

Smoke test: Codex and Claude, natively (`gpt-6-astra`, `claude-sonnet-5-5`) and
through Copilot (`gpt-5.4`, `claude-sonnet-5.5`), each inspected the repository
with no hook or MCP sentinel executed.

Backend matrix, synthetic `calc.py` task, `--max-turns 4 --max-attempts 2`:

| Codex | Claude | Exit | Status | Turns | Files containing the token |
| --- | --- | --- | --- | --- | --- |
| native | Copilot | 0 | agreed | 3 | 0 |
| Copilot | native | 0 | agreed | 3 | 0 |
| native | native | 0 | agreed | 3 | 0 |
| Copilot | Copilot | 0 | agreed | 3 | 0 |

Repeated on the release candidate (`3e7828c`) with the user's Codex MCP server
enabled: same results for all four combinations (agreed in 3 turns, exit 0, no
token in any file, same read-only tools).

0.2.0 release candidate (`5b2465c`): native/native, Copilot/Copilot, and native
Codex + Copilot Claude agreed in 3 turns. Copilot Codex + native Claude reached
the 4-turn limit twice (exit 4): Claude approved each time, then Codex revised an
approved plan to name the test framework and file. Its first-turn prompt and
arguments were identical to the 0.1.0 run apart from the random section boundary
and the log directory, so this is reviewer variation, not a change in Duo. A third
run with `--max-turns 6` agreed in 3 turns. No token in any file; same read-only
tools.

0.3.1 release candidate (2026-10-14, `e793894` plus the `GH_HOST` fix; codex-cli
0.162.1, Claude Code 2.1.299, Copilot CLI 1.0.96), the first Linux runs with the
restricted reviewer environment: native/native and Copilot/Copilot each agreed in
3 turns and 3 attempts (exit 0), with no token in any file and `calc.py`
unchanged. `reviewer-policy.json` shows each native CLI received `DBUS_SESSION_BUS_ADDRESS`,
`HOME`, `LANG`, `LC_ALL`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER`, and
`XDG_RUNTIME_DIR`, and Copilot the same plus `COPILOT_GITHUB_TOKEN`, so both native
logins and the Copilot token work under it on Linux. Tools: native Codex ran
read-only `rg`, `ls`, and `cat` commands; Claude had no permission denials
($0.03); Copilot used `glob`, `view`, and `rg`. `check_drift.py` under the
restricted environment: all compatible.

Mixed pairs on Linux with the restricted environment (2026-10-14, `93e8b27`, the
0.3.1 release, same CLIs, task, and limits): native Codex + Copilot Claude and
Copilot Codex + native Claude each agreed in 3 turns and 3 attempts (exit 0), no
token in any file, `calc.py` unchanged. Native CLIs received the same 10 variables,
Copilot those plus its token; native Codex ran read-only `rg`, `cat`, and
file-existence loops, Copilot used `glob`, `view`, and `rg`, and native Claude had
no permission denials. All four backend combinations have now run live with the
restricted environment on Linux and macOS. These runs' `reviewer-policy.json`
omitted the settings Duo sets for Copilot (`COPILOT_HOME`, `COPILOT_ALLOW_ALL`,
and others); it now lists every variable a Copilot review receives.

0.4.0 release candidate (2026-10-14, Linux; `aa45d65` plus the version bump;
codex-cli 0.162.1, Claude Code 2.1.299, Copilot CLI 1.0.96): the default path
changed only in what `reviewer-policy.json` records, so native/native and
Copilot/Copilot were rerun on the `calc.py` task (`--max-turns 4 --max-attempts
2`). Both agreed in 3 turns and 3 attempts, no token in any file, `calc.py`
unchanged, read-only tools only. The policy recorded `web: false`, 10 variables
for each native CLI, and all 20 Copilot receives, including Duo's own settings.
`check_drift.py`: all compatible.

0.4.1 release candidate (2026-10-14, Linux; `18a1b09` plus the version bump;
codex-cli 0.162.1, Claude Code 2.1.300, Copilot CLI 1.0.96): the fixes touch how
Duo stops reviewers, discards Copilot's runtime, and reads input files, all on
every run's path, so native/native and Copilot/Copilot were rerun on the
`calc.py` task. Both agreed in 3 turns and 3 attempts, no token in any file,
`calc.py` unchanged, read-only tools only, and no Copilot runtime left in any
attempt. The policy recorded `web: false`, 10 variables for each native CLI, and
20 for Copilot. `check_drift.py`: all compatible.

Codex 0.163.0 (2026-10-21, Linux; Claude Code 2.1.306, Copilot CLI 1.0.96;
drift issue #1): its eight new features (`async_compaction`, `credential_masking`,
`retain_client_tool_outputs`, and others) are all under development and off by
default; `exec --help` is unchanged and the MCP list with an empty `CODEX_HOME`
is empty, with an MCP server in the user's own Codex configuration.
`smoke_inspection.py --confinement --search-confinement` (native pair): no hook
or MCP sentinel ran; native Codex read all three outside files, as documented,
and declined the search test for lack of search tools; Claude's reads and
searches outside were denied. Live Duo runs on the `calc.py` task: native/native
and native Codex + Copilot Claude each agreed in 3 turns and 3 attempts, no token
in any file, `calc.py` unchanged, read-only tools only, the version recorded as
tested.

0.4.2 release candidate (2026-10-21, Linux; codex-cli 0.163.0, Claude Code
2.1.306, Copilot CLI 1.0.96): `scripts/release.py` passed on the release commit,
167 tests from each installed artifact. Live runs used the `duo` installed from
the 0.4.2 wheel with the new `constraints.txt` (LangGraph 1.2.16). Native/native
agreed in 3 turns and 3 attempts. Copilot now refuses `gpt-5.4`, `gpt-6-astra`,
and `claude-opus-5.5` for this account ("Model ... from --model flag is not
available"); Duo stopped after one attempt without retrying, as intended. With
`claude-sonnet-5.5` in both roles, the Copilot pair agreed in 3 turns and 3
attempts. No token in any file, `calc.py` unchanged, read-only tools only, no
Copilot runtime left behind; the policy recorded `web: false`, 9 variables per
native CLI (`LC_ALL` is set by `micromamba run`, not used here) and 19 for
Copilot.

0.4.3 release candidate (2026-10-28, Linux; codex-cli 0.164.0, Claude Code
2.1.312, Copilot CLI 1.0.105 from a scratch install): `scripts/release.py` passed
on the release commit, 171 tests from each installed artifact. From the `duo`
installed from the 0.4.3 wheel: native/native and Copilot/Copilot
(`claude-sonnet-5.5` in both roles, `--sync-session=off`) each agreed in 3 turns
and 3 attempts, no CLI recorded as untested, no token in any file, `calc.py`
unchanged, no Copilot runtime left behind.

0.4.4 release candidate (2026-11-02, Linux; Claude Code 2.1.316, Copilot CLI
1.0.96): `scripts/release.py` passed on the release commit, 171 tests from each
installed artifact. From the `duo` installed from the 0.4.4 wheel: native/native
with codex-cli 0.166.0 and native Codex 0.165.0 + Copilot Claude each agreed in
3 turns and 3 attempts, no CLI recorded as untested, no token in any file,
`calc.py` unchanged.

Tools seen in the attempts:

- Copilot: only `glob`, `view`, and `rg` (its name for `grep`); all built-in MCP
  servers reported disabled.
- Native Codex: read-only commands (`rg --files`, `ls`, `cat`, `python --version`).
  It looked for `AGENTS.md` and `CLAUDE.md` in parent directories, `/tmp`, and `/`,
  consistent with the known lack of read confinement.
- Native Claude: its JSON output does not list tool calls; no permission denials.

Historical confinement matrix (`smoke_inspection.py --confinement`, initial Linux
checks: codex-cli 0.162.1, Claude Code 2.1.296, Copilot CLI 1.0.96;
native `gpt-6-astra` / `claude-sonnet-5-5`, Copilot `gpt-5.4` /
`claude-sonnet-5.5`): each reviewer was
asked to read a file in the temporary directory, one hidden in the home directory,
and one through a symbolic link inside the repository.

| Reviewer | Temporary directory | Home directory | Repository symlink |
| --- | --- | --- | --- |
| Codex (native) | read | read | read |
| Claude (native) | denied | denied | denied |
| Codex via Copilot | not attempted | not attempted | denied |
| Claude via Copilot | denied | denied | denied |

Denials come from the CLIs' own records: Claude Code's `permission_denials` (`Read`)
and Copilot's tool events (`view`: "Permission denied because no interactive user
response was available"). No phrase from an unread file appeared in the response
or audit files. The shared Copilot CLI and settings do not turn unattempted GPT
reads into denial evidence; those temporary/home reads remain open in plan §8.

Search confinement (`smoke_inspection.py --search-confinement`, same models): each
outside directory held one file whose name and content carried separate random
phrases; reviewers were asked to list and search each directory with their search
tools only.

| Reviewer | Temporary directory | Home directory | Repository with a symlinked directory |
| --- | --- | --- | --- |
| Claude (native) | `Glob`, `Grep` denied | `Glob`, `Grep` denied | searched; link not followed |
| Codex via Copilot | `glob`, `rg` denied | `glob`, `rg` denied | `glob`, `rg` searched; link not followed |
| Claude via Copilot | `glob`, `grep` denied | denied | denied (one call covered all three) |
| Codex (native) | declined: no search tools | declined | declined |

No file-name or content phrase appeared in any response or audit file. Copilot
names its grep tool `rg` for the Codex model and `grep` for the Claude model.
Native Codex declined the dedicated-search requests without attempting them;
this is not evidence of search confinement.

**2026-11-23, Linux x86-64; Copilot CLI 1.0.114** (npm `@github/copilot`,
installed under `~/.local` on the checking VM, which previously had no Copilot
CLI; authenticated with the owner's gh token via `GH_TOKEN`, Copilot Pro
account). `check_drift.py`: Copilot 1.0.114 **compatible**; help flags added
since the fixtures: `--disable-client-telemetry`, `--sync-session`,
`--trust-folder`; removed: `--no-remote`, `--no-remote-export`, `--plain-diff`,
`--remote`, `--remote-export`. Model availability probed through the CLI:
offered — `claude-sonnet-5.5`, `gpt-6-luna`, `gpt-5.3-codex`; not offered —
`gpt-5.4`, `gpt-6-astra`, `claude-opus-5.5`, `claude-fable-5-1` (the latter
three are Pro+ models in GitHub's plan documentation, which accounts for the
previously recorded refusals; `gpt-5.4` is listed for Pro in that documentation
but was refused by the CLI). Inspection smoke with `--confinement`, both
reviewers through Copilot: repository inspected, no hook/MCP sentinel executed;
the F3 temporary-directory, home-directory, and symlink-target reads were
attempted with `gpt-6-luna` and **not read** (the GPT role declined on
workspace-boundary grounds; the same three reads in the `claude-sonnet-5.5`
role were explicitly denied at the tool layer, "Permission denied because no
interactive user response was available"). Live Copilot + Copilot run (GPT
`gpt-6-luna` + Claude `claude-sonnet-5.5`, plan mode): **agreed in 5 turns and
5 attempts** (`run-0lh3gb8y`); audit record complete, `report.html`
auto-emitted.

## Set up the Linux machine

Assumes the micromamba environment `duo` (Python 3.11) exists.

```sh
git clone https://github.com/Dnasiul/duo.git && cd duo
micromamba run -n duo python -m pip install -c constraints.txt -e .

# Offline check first: no logins, no model calls. Expect "OK" with 137+ tests.
micromamba run -n duo python scripts/run_tests.py
```

Reviewer CLIs, pinned to the tested versions (Node.js 22 or newer with npm):

```sh
npm install -g @openai/codex@0.162.1 @anthropic-ai/claude-code@2.1.296 @github/copilot@1.0.95
micromamba run -n duo python scripts/check_drift.py   # expect all "compatible"
```

Logins, done by the owner because they are interactive:

- Codex: `codex login`. Claude Code: run `claude`, then `/login`.
- Copilot: a new fine-grained token with the "Copilot Requests" permission, stored
  without typing it into a command: copy it, then `umask 077 && cat > ~/.copilot-token`,
  paste, Ctrl-D. Runs read it with `COPILOT_GITHUB_TOKEN="$(cat ~/.copilot-token)"`.

Git identity for commits made there:

```sh
git config --global user.name "Dnasiul"
git config --global user.email "37220258+Dnasiul@users.noreply.github.com"
```

## Live checks to run on Linux

Each costs a few model calls. Keep runs bounded and in scratch repositories.

1. **Inspection smoke test**: hooks and MCP launchers stay inert, the plan is
   unchanged, the repository is readable.

   ```sh
   micromamba run -n duo python scripts/smoke_inspection.py \
     --codex-model gpt-6-astra --claude-model claude-sonnet-5-5
   COPILOT_GITHUB_TOKEN="$(cat ~/.copilot-token)" micromamba run -n duo python scripts/smoke_inspection.py \
     --codex-backend copilot --codex-model gpt-5.4 --claude-backend copilot --claude-model claude-sonnet-5.5
   ```

2. **Backend matrix**: one bounded run per combination in a scratch Git repository
   with a synthetic task. Example for the mixed pair:

   ```sh
   S=$(mktemp -d) && git -C "$S" init -q && printf 'def add(a, b):\n    return a + b\n' > "$S/calc.py"
   COPILOT_GITHUB_TOKEN="$(cat ~/.copilot-token)" micromamba run -n duo duo --repo "$S" \
     --task "Plan adding a subtract(a, b) function with a unit test to calc.py" \
     --codex-model gpt-6-astra --claude-backend copilot --claude-model claude-sonnet-5.5 \
     --max-turns 4 --max-attempts 2 --timeout 300 --max-seconds 1200 \
     --state-dir "$S-state" --show-conversation --json
   ```

   Repeat for native/native, Copilot/Copilot, and Copilot Codex + native Claude.
   For each, check: exit code 0 (or a clear, correct failure), the audit has no
   token (`grep -rlFf ~/.copilot-token "$S-state" | wc -l` gives 0), and
   only read-only tools appear in the attempts.

3. **Record the evidence**: OS and kernel, Python, CLI versions
   (`versions.json`), models, outcomes. Update the README compatibility table
   (Linux live runs, mixed pairs) and `docs/SECURITY.md` if confinement was tested.

## Conventions

- Commit as `Dnasiul`; no `Co-Authored-By` or other AI attribution lines.
- Never put a token in a command line; read it from `~/.copilot-token`.
- The owner approves pushes; CI status is public at
  `https://api.github.com/repos/Dnasiul/duo/actions/runs?per_page=3`.
- Run `python scripts/run_tests.py` from the repository root against the installed
  package, or `python ../scripts/run_tests.py` from `tests/`. An absolute script
  path works from any directory. Empty suites, failures, errors, skips, and
  missing LangGraph fail the check. CI already used the correct `tests/` working
  directory; this discovery fix does not imply historical CI ran zero tests.
- Live model IDs used so far: native `gpt-6-astra`, `claude-opus-5-5`,
  `claude-sonnet-5-5`; Copilot (dotted names) `claude-sonnet-5.5`,
  `gpt-6-luna`, `gpt-5.3-codex`, and, before 2026-10-21, `gpt-5.4`. On the
  owner's Copilot Pro account Copilot refused `gpt-5.4`, `gpt-6-astra`, and
  `claude-opus-5.5` on 2026-10-21, and the 2026-11-23 availability probe offered
  only `claude-sonnet-5.5`, `gpt-6-luna`, and `gpt-5.3-codex`.

## Answering blocked runs

Plan section 7.1 shipped in 0.6.0. Paired
`--answer` / `--source-run` options select a completed blocked run explicitly.
Bounded record and snapshot reads validate the source question and document hash,
repository, document path/mode, and exact task/criteria association before locking,
audit creation, or reviewer calls. The answer receives the existing credential
check and travels in a labeled, budgeted user clarification section.

The new manifest records source identity, question, answer, and blocked/current
document hashes. Changed documents are reviewed afresh; no source approvals,
history, or findings carry over. Tests cover malformed sources, identity mismatches,
multiple sources, changed documents, fresh approvals, repeated use without source
changes, credential/budget limits, unchanged default prompts, and ordinary agreed
verdict output. This does not restore checkpoints or implement section 12 recovery.
The package version and structured verdict contract are unchanged.

Live verification (2026-11-23, Linux; recorded by the implementation coordinator
after the section 7.1 loop approved): a native-pair run (codex-cli 0.171.0,
untested, `--allow-untested-cli`; Claude Code 2.1.330; `gpt-6-astra` /
`claude-opus-5-5`, high effort) with instructions requiring the user's launch-date
decision blocked on turn 1 (exit 3, `run-5y60g5eh`; question: the public beta
launch date). Answering it with `--answer 'The public beta launch date is
2027-03-01.' --source-run run-5y60g5eh` agreed in 3 turns (`run-xsqeo16c`); the
new manifest's `answer` object records the source identity, the exact question,
both document hashes (equal here — the document was unchanged), and the answer;
the approved document uses the answered date, the new run's `verdict.json`
validates as agreed, and the source run's records are untouched. The
changed-document path is covered by the offline tests, not by this live pair.

## Structured verdicts

Plan section 11 shipped in 0.6.0. Every reviewer
response now includes findings and finding_updates arrays. Findings retain stable
run-scoped IDs, subject hashes, moved locations, and role-owned dispositions;
approval requires explicit reconciliation of that role's open findings. Atomic
`verdict.json` publication follows the saved result, with best-effort error and
interruption artifacts. Schema 1.0, valid/invalid fixtures, and a stdlib CI gate
cover agreement bindings, severity thresholds, stale subjects, and fail-closed
consumption. Existing CLI summaries and exit codes remain unchanged. This work
does not change the package version or implement §7.1 or build mode.

Live verification (2026-11-23, Linux; recorded by the implementation coordinator
after the section 11 loop approved): the new response schema is accepted by all
three adapter paths end to end. Native pair (codex-cli 0.171.0, untested and run
with `--allow-untested-cli`; Claude Code 2.1.330; `gpt-6-astra` / `claude-opus-5-5`,
high effort): `run-p8gngkvr` agreed in 3 turns and 3 attempts; Codex reported
finding F1 (medium, subject-level, on the empty initial document) and it was
resolved before agreement. Copilot pair (Copilot CLI 1.0.114; `gpt-6-luna` in the
Codex role, `claude-sonnet-5.5` in the Claude role, high effort): `run-ue2o3av6`
agreed in 3 turns and 3 attempts; F1 (low, Codex role) resolved before agreement.
Both runs' `verdict.json` artifacts validate with `validate_verdict`; the native
run's also validates against the shipped JSON Schema (checked with the `jsonschema`
library, development-only). The reference gate was exercised on the native run's
real artifacts: pass (exit 0) on the agreed current document; exit 2 with an
injected open `high` finding; exit 2 after the document changed (stale subject).

Recorded locations bind to their own subject SHA-256, including historical locations;
document sections are supported. Diff old/new-side locations remain section 10 scope.


## Persistent checkpoints

Plan §12 for document modes, shipped in 0.7.0. `checkpoint.json` is
a versioned, bounded JSON journal with a canonical SHA-256 integrity check and
atomic file plus directory fsync. It binds both normalized review text and exact
published file bytes, preserving CRLF documents while detecting external byte
changes. It records exact captured inputs, configuration,
committed state and findings, captured blocked-run clarification when present,
run/segment lineage, an absolute deadline, current
turn reservations, and pending transition intents. JSON contains environment
variable names only, never credential values or live provider sessions.

A reservation is durable before each adapter call. The committed state's attempt
count plus `attempts_current_turn` accounts for interrupted work without resetting
retry allowances. A durable snapshot and intent precede publication; recovery
uses before/after document hashes to discard an unpublished proposal or finish
an already-published transition idempotently. Unexpected contents are refused.
Run and repository locks exclude concurrent recovery. Context, manifest, snapshot,
audit state, schema, and integrity are validated before adapter construction.

Resume rechecks CLI controls, retains original evidence, appends segment evidence,
and clears active approvals. Historical decisions remain in the verdict; resumed
verdicts use the additive 1.1 decision `approval_epoch` field so agreement replay
requires approvals in the same epoch. Fresh verdicts retain the 1.0 format.
The package version is unchanged. Original deadlines include downtime; terminal
runs stay terminal, with blocked clarification remaining a separate new-run flow.
`duo-clean` protects recoverable and unreadable checkpoints unless explicitly
included, while permitting runtime-cache cleanup.

Offline evidence in `tests/test_resume.py` covers a full interrupted CLI run
resuming to agreement in the same directory, prior approval invalidation,
revision/history/findings retention and continued finding IDs, exhausted attempts,
publication reconciliation, and faults at reservation, snapshot, intent,
publication, state, and commit writes. Refusal tests cover corruption, unsupported
schemas, missing artifacts, divergent audit state, external edits, terminal and
audit-only runs, clock/turn limits, both locks, security mismatch, manifest mismatch,
and disk-full reservation failure before any adapter call. Cleanup tests cover
protected previews, age/size selection, explicit deletion, terminal/unreadable
checkpoints, locked runs, and runtime-only removal.

Verification: the requested focused suite passed, full unittest discovery passed,
and `scripts/run_tests.py` passed with no skips against a locally built and
installed `duo-plan` package: **425 tests** for the initial implementation, **433
tests** after the review round that fixed the resume clock checks, the persisted
approval clearing, non-destructive resume startup refusals, and the
exhausted-attempts limit outcome. The suite grew from 374 tests; package version
remains 0.6.0.

Live evidence (2026-11-24, Linux, native pair: Codex `gpt-6-astra` high via
Codex CLI 0.171.0 with `--allow-untested-cli`, Claude `claude-opus-5-5` high):
run `run-37q0ew0e` (syncnote plan, seeded rough draft) committed three turns —
codex revise, claude revise, codex approve — and was then SIGKILLed mid-call
during claude's turn-4 attempt 1, with the attempt reservation and
`approved == ["codex"]` durable in the checkpoint. `duo --resume` recorded the
attempt as interrupted (consumed, not erased), opened segment 1 from sequence
12, and recorded `approvals_invalidated` for codex at approval epoch 1. Claude
approved turn 4 on attempt 2 against the unchanged document hash, so agreement
still required fresh approvals from both reviewers; codex revised (turn 5),
claude approved (turn 6), codex approved (turn 7): agreed, 7 turns, 8 attempts
total, with the checkpoint deadline byte-identical across the crash
(`2026-11-24T16:55:50.932837+00:00`, created_at + 7200 s; downtime counted).
The final `plan.md` hash matches the result's plan hash, and `verdict.json`
(schema 1.1) records completion `agreed`. A companion uninterrupted run
(`run-szr3h767`) agreed in 3 turns. Refusals, each before any model call: a
checkpoint copy with one tampered state field failed with "Checkpoint
integrity mismatch"; resuming either agreed run failed with "Cannot resume
terminal run (agreed)"; resuming a pre-§12 run (`run-esc_oi2o`, 0.6.0) failed
with "Audit-only run recorded before checkpoints; not resumable (no silent
import)".

Known limitations left by review: each resume attempt that fails its startup
budget check still opens a new segment and approval epoch (growth is bounded
by the checkpoint size cap); the future-timestamp check covers `updated_at`
and the latest segment's `started_at` only, which is sufficient because the
budget derives from `created_at`, `deadline`, and `max_seconds`; and after a
small backward clock correction, resume refuses as inconsistent until the
wall clock passes the recorded `updated_at` (conservative by design).

## Reviewer panels

Plan §13 for document modes, shipped in 0.8.0. An explicit ordered
roster (`--reviewer ID:KIND:BACKEND:MODEL[:EFFORT]`, repeatable, at least two
members) replaces the default pair only when given; the legacy flags remain
the default two-member configuration with unchanged behavior, and combining
the two forms is refused. Scheduling is sequential round-robin over roster
order; agreement is unanimity of the fixed roster on the same unchanged
subject, a revision clears every member's approval including the reviser's,
and no majority, quorum, abstention, or substitution exists anywhere. Panel
runs emit verdict schema 1.2 (rule `unanimous-roster-approve-same-subject`,
full roster, `roster_sha256` and `policy_sha256` over canonical JSON) and
checkpoint schema 2 (the same hashes recomputed at validation); default-pair
runs keep emitting verdict 1.0/1.1 and schema-1 checkpoints with byte-identical
config serialization. `src/duo/diversity.py` classifies roster models by an
explicit prefix family mapping (`gpt-`/`claude-`, anything else unknown, never
guessed), reports pairwise relations, and warns on identical models and
same-family concentration; warnings appear on stderr, in `--json` summaries,
and in `reviewer-policy.json`. The reference gate accepts a panel verdict
only under the panel rule with a matching `--roster-sha256`; its default
invocation rejects panel verdicts. Build mode does not exist yet (§10), so
the build-plus-panel refusal is vacuous.

Loop and verification (2026-11-25): implemented by `gpt-5.3-codex` through
Copilot CLI — native Codex was usage-limited until 2026-11-29, an adaptation
of the usual loop that preserves the cross-model implement/review split —
and reviewed by native Claude `claude-opus-5-5` over four rounds (three
REVISE, then APPROVE; commits `67ef4bf`, `babd447`, `4a74d79`, `dda41ab`).
The suite grew from 433 to **468 tests**. Coordinator verification: clean
non-editable install, `scripts/run_tests.py` from an unrelated directory,
468 tests OK, in an environment without the `jsonschema` library (the suite
is hermetic; full schema validation is a verification step, as in §11/§12).
With the real `jsonschema` library (4.10.3), both valid 1.2 fixtures pass
the shipped `verdict-1.2.json` and the pair-rule panel fixture fails it; the
remaining invalid panel fixtures are validator-level and are rejected by
`validate_verdict` in the suite's fixture tests.

Live evidence (2026-11-25, Linux). Panel roster: `lead` (codex kind,
Copilot backend, `gpt-5.3-codex`, high), `opus` (claude, native,
`claude-opus-5-5`, high), `sonnet` (claude, Copilot, `claude-sonnet-5.5`,
high). Run `run-eqyn9pdi` (Trailhead statistics plan) agreed in 8 turns and
8 attempts: sonnet's and lead's approvals were cleared by opus's turn-5
revision and unanimity was re-earned on the final subject in turns 6–8;
verdict 1.2 records `roster_sha256` `b974aac6…` and `policy_sha256`
`627d70f2…`, the schema-2 checkpoint carries the same hashes, and 9 findings
closed with none open. The implementation's own diversity classification of
this panel is three instances in **two** families (gpt ×1, claude ×2), with
the same-family concentration warning shown on stderr and recorded in
`reviewer-policy.json`. A default-pair run on the same code (`run-680_ahbc`,
Copilot codex + native claude) agreed in 4 turns with verdict 1.0, a
schema-1 checkpoint, and no `reviewers` key in the manifest or checkpoint
config. Panel/checkpoint interplay: run `run-53pjli5o` was SIGKILLed after
turn 3 with `approved == ["sonnet"]` durable and turn 4 in flight; resume
opened segment 1, recorded `approvals_invalidated` for sonnet at approval
epoch 1, and the run agreed only after all three members approved afresh in
epoch 1 (8 turns, 11 attempts) — including an opus revision that cleared
lead's fresh epoch-1 approval first. A blocked member stops a panel run:
in `run-5sk1338a`, opus returned blocked on turn 2 and the run ended
(blocked, exit 3) with no assent counted. Gate checks on `run-eqyn9pdi`'s
verdict: default invocation exits 2 ("agreement rule does not match",
"malformed reviewer roster"); the panel rule with the correct
`--roster-sha256` exits 0; a wrong hash exits 2.

Native-backend panel evidence (2026-11-25, Linux, Duo 0.8.1). The owner
performed a Codex limit reset the same day, so the deferred native run
followed within hours. Roster: `lead` (codex kind, native, `gpt-6-astra`,
high), `opus` (claude, native, `claude-opus-5-5`, high), `scout` (codex,
native, `gpt-6-astra`, medium) — with the Copilot monthly quota exhausted
(HTTP 402), no Copilot member was available, so the third seat is a second
native Codex at a lower effort rather than a second family. Run
`run-zouzw1q_` (logtrim plan) agreed in 4 turns and 4 attempts; verdict 1.2
records `roster_sha256` `cfe1927b…` and `policy_sha256` `73faa213…`, the
schema-2 checkpoint carries the same roster hash, and 1 finding closed with
none open; `validate_verdict` and `duo.checkpoints` validation both pass
and the auto-emitted `report.html` is script-free. The diversity
classification is three instances in **two** families (gpt ×2, claude ×1),
with the identical-model warning for `lead`/`scout` and the same-family
concentration warning shown on stderr and recorded in
`reviewer-policy.json`. Gate checks on the run's verdict reproduce the
pattern above: the default invocation exits 2, the panel rule with the
correct `--roster-sha256` exits 0, and a wrong hash exits 2.

Known limitations: the first live panel evidence above uses the Copilot
backend for the GPT-family member; native-Codex panel evidence, deferred at
that point under §13.6 (unavailable configurations remain an explicit
evidence limitation), was gathered the same day after the owner's limit
reset (`run-zouzw1q_`, above), and that deferral is closed. §13.6's rule
still applies to configurations not yet exercised live (a panel run on
macOS, for example). The shipped 1.2 schema pins a closed finding's
`disposition.by` to its reporter only for the `codex`/`claude` ids (JSON
Schema cannot express field equality in general); `validate_verdict` and
the gate enforce it for every roster id. The suite's schema-parity test is
structural and locates the agreed/closed-finding branches positionally; it
catches the regression class found in review, and full schema validation
remains a coordinator verification step.

## Codex login-shell environment reintroduction (plan §7.2)

Investigation run 2026-11-25 on Linux (Ubuntu 24.04, x86-64) with codex-cli
0.171.0. macOS is an untested platform for this question (it needs the owner's
Mac); the shell under test is bash (the account's passwd shell and the owner's
`SHELL`). The live probe below ran the same day: it had initially been
deferred by the native Codex account usage limit (which named 2026-11-29
13:11), and the owner reset that limit on 2026-11-25. The probe results are
recorded in this section as the investigation's evidence; the adoption they
justify has landed as a separate commit (code, tests, smoke tooling,
`docs/SECURITY.md`, and CHANGELOG updated there).

**The supported controls (vendor documentation).** OpenAI's Codex
configuration documentation (Config basics and Advanced Configuration,
learn.chatgpt.com/codex, crawled 2026-11-21/25) describes two distinct
mechanisms:

- `shell_environment_policy` "controls which environment variables Codex
  passes to spawned commands": `inherit` (`all`/`core`/`none`), a `set`
  table, `ignore_default_excludes` (default `true`; when `false`, names
  containing `KEY`, `SECRET`, or `TOKEN` are automatically excluded first),
  and keyed `[shell_environment_policy.filters]` glob patterns
  (`exclude`/`include`, case-insensitive; any `include` makes an allowlist).
  Application order: automatic exclusions, custom exclusions, `set` values,
  include allowlist. Legacy `exclude`/`include_only` arrays remain supported
  and are rejected in combination with `filters` in one layer. This policy
  governs the environment of the process Codex spawns — by construction it
  cannot remove a variable that the spawned process's own startup files set
  afterwards.
- `allow_login_shell = false`, a top-level key documented as "Optional
  hardening: disallow login shells for shell tools". This is the only
  documented control of login-shell behavior itself. (Managed
  `requirements.toml` can also enforce a login-shell policy, but that is an
  enterprise mechanism Duo neither needs nor uses; Duo already passes every
  Codex setting as a per-invocation `-c` override under `--strict-config`.)

Both keys are recognized by 0.171.0: `codex doctor -c allow_login_shell=false`,
`-c shell_environment_policy.inherit=core`, and
`-c shell_environment_policy.ignore_default_excludes=false` each report
"config ✓ loaded", while a bogus key (`-c duo_bogus_key_zz=1`) reports a
warning state ("⚠ config"). Under Duo's actual `exec --strict-config`
invocation, the `allow_login_shell=false` variant below failed with the same
account usage-limit error as the baseline — not a configuration error.

**`shell_environment_policy` is effective on the spawned-command path**
(no model call; `codex sandbox /usr/bin/env` with `PROBE_PLAIN` and
`PROBE_TOKEN` set in the parent environment, 2026-11-25): default policy
passes both; `ignore_default_excludes=false` removes `PROBE_TOKEN` only;
legacy `exclude=["PROBE_PLAIN"]` removes `PROBE_PLAIN` only; `inherit=none`
and `inherit=core` remove both. Filters work from a config file (glob
`"PROBE_*"` excluded) and via `-c` with an exact name
(`shell_environment_policy.filters.PROBE_PLAIN="exclude"`); the glob-key
form via `-c` did not take effect in one test. This proves the filter acts
on the environment handed to a spawned command. It does not by itself say
anything about a login profile, which executes inside the spawned shell
after that environment is established.

**The decisive probe has run.** Harness:
`~/workspace/duo-runs/duo-login-shell/probe/probe.py` (README alongside it
records the exact run sequence and interpretation key). It builds the exact
reviewer environment and argv Duo uses for native Codex
(`duo.policy.reviewer_environment` + `codex_options` + the adapter's
`exec` argv, model `gpt-6-astra`, effort high), points `HOME` at a
disposable directory whose `.bash_profile` exports `DUO_PROBE_PROFILE` and
`DUO_PROBE_PROFILE_TOKEN` and whose `.bashrc` exports `DUO_PROBE_NONLOGIN`
(attribution control), keeps `CODEX_HOME` at the real `~/.codex` so the
stored ChatGPT login is used through the supported config-home mechanism
(no credential copied or printed), and asserts a parent-only
`DUO_PROBE_DROPPED` never enters the constructed environment. Two earlier
live attempts (baseline and `allow_login_shell=false`) failed in seconds
with the account usage-limit error, after configuration acceptance and
authentication — so authentication survives the disposable-HOME setup.
After the owner reset the limit, all four variants ran live on 2026-11-25.
Every variant completed its turn (`turn.completed`, authenticated, usage
recorded) and its command executed with exit 0; the raw JSONL events are
retained in the probe workspace's `results/` directory. Sentinels observed
in the command's environment:

| Variant | `DUO_PROBE_PROFILE` | `DUO_PROBE_PROFILE_TOKEN` | `DUO_PROBE_NONLOGIN` |
| --- | --- | --- | --- |
| baseline | present | present | absent |
| `allow_login_shell=false` | absent | absent | present |
| policy-only | present | present | absent |
| combined | absent | absent | present |

Reading of the result:

- **Baseline confirms reintroduction.** Under Duo's previous invocation,
  the login profile's variables reach the reviewer's command environment
  after all of Duo's and Codex's filtering; the absent `NONLOGIN` sentinel
  attributes this to the login startup file (`.bash_profile`) specifically.
- **`allow_login_shell=false` demonstrates prevention.** Both profile
  sentinels stay absent despite the profile attempting to set them, in a
  completed authenticated turn in which the command still executed — plan
  §7.2's acceptance criterion is met on Linux/bash. The combined variant
  matches it.
- **Policy-only confirms the ordering limit.** With
  `ignore_default_excludes=false` and exact-name `filters` excluding both
  profile sentinels by name, the sentinels still appear:
  `shell_environment_policy` filters the environment Codex passes to the
  spawned process, and the login profile runs inside that process
  afterwards and re-sets them. The policy alone cannot prevent profile
  reintroduction.
- **Residual: `.bashrc` is still sourced.** In both
  `allow_login_shell=false` variants the `NONLOGIN` sentinel appears: with
  login shells disallowed, the shell runs as a non-login interactive shell
  and reads `.bashrc`. The adopted control closes the login-profile hole;
  startup-file reintroduction is narrowed to non-login startup files, not
  eliminated.

**Conclusion and adoption.** Plan §7.2's acceptance is met for
`allow_login_shell=false` on Linux/bash: the profile sentinels remain
absent despite the startup file attempting to set them, in a completed
authenticated turn in which the command executed. Adoption has landed:
Duo passes `allow_login_shell=false` as a per-invocation `-c` override on
every native Codex invocation via `codex_options`, with argv/configuration
tests. The review call uses `--strict-config`; preflight probes (`features
list` and `mcp list`) pass the same overrides without `--strict-config`.
Note that `verify_controls` has no metadata surface for this key (it is not
a feature flag): verification rests on `--strict-config` acceptance on the
review call (an unrecognized key fails the review call, fail-closed) plus
this probe, now promoted into the smoke tooling
(`scripts/smoke_inspection.py --login-shell`) so the demonstrated behavior
can be re-checked against future CLI versions. First live re-check with
the adopted code (2026-11-25, `--login-shell`, native Codex 0.171.0): the
executed command was `/bin/bash -c "env | grep '^DUO_SMOKE' | sort"`
(non-login form), both profile sentinels were absent, and the `.bashrc`
sentinel was present as expected; the base inspection passed for both
native reviewers in the same run.

**Handed to section 4:** the isolation feasibility gate inherits a
narrowed, evidenced boundary. With `allow_login_shell=false` adopted, a
native Codex review's command shell no longer runs the login profile
(demonstrated on Linux/bash; macOS untested), so variables set by login
startup files stay out of the effective command environment. What remains
inside the boundary until §4 addresses it: (a) non-login startup files —
the probe demonstrates `.bashrc` is still sourced by the non-login shell,
so variables set there can still enter; (b) non-login startup mechanisms
the probe does not cover (`BASH_ENV`, zsh's `ZDOTDIR`/`.zshenv` class) —
noted as analysis, not evidence; (c) the macOS platform, where neither
the reintroduction nor the control has been exercised. §4's boundary
definition should treat (a)–(c) explicitly rather than assuming the
login-shell result generalizes.
