# Duo

Duo alternates Codex CLI and Claude Code reviews of `plan.md`.
It drafts an absent plan, applies validated revisions, and stops when both agents
explicitly approve the same unchanged version. Every revision clears approvals.
With `--mode`, the same read-only loop produces an analysis report, a folder
description, or a critical review instead (see
[Other documents](#other-documents-experimental)).

## Compared with one-pass cross-model reviews

A common alternative is a command or skill in one agent that asks the other
model for a single review, for example a Claude Code command that runs
`codex review`, or a Codex skill that runs `claude -p` with read-only tools, and
then has the host agent check the findings.

| | One-pass review command or skill | Duo |
| --- | --- | --- |
| Shape | The other model reviews once; the host agent keeps or discards each finding | Both reviewers take turns revising one document until both approve the same version |
| Who decides | The host model alone | Neither model; every revision must be approved again by the other |
| Output | A chat message | A file in the repository (plan, report, description, or review) that the next run starts from |
| Scope | Code changes | Any document: plans, code reviews, analysis reports, descriptions, reference checks |
| Running | Inside an interactive session | A standalone command with exit codes and a JSON summary, suited to scripts and unattended runs |
| Restrictions | Whatever flags the command passes, unchecked; the reviewer usually gets your full environment and configuration | Preflight checks advertised options and selected effective metadata, failing closed on required probe failures; no per-run behavioral boundary tests. Allowlisted environment; tested CLI ranges by default (see [Reviewer inspection policy](#reviewer-inspection-policy)) |
| Record | The conversation | Prompts, attempts, responses, CLI versions, supplied restrictions and preflight results; tool evidence limited to emitted CLI logs |
| Cost | One model call plus the host's checking | Usually three or more model calls |

A one-pass review is faster and fits interactive work: it can build the diff
itself (`codex review --base main`), and the host agent can fix confirmed
findings straight away. Duo writes only its document, and Claude and Copilot
reviewers cannot run `git`, so save a diff into the repository for them to read.

Use a one-pass review for a quick check of uncommitted changes. Use Duo when you
want a document both models agree on (a plan before implementing, a code review,
an improvement plan, a report), runs without a supervising session, or locked-down
runs with a record. They combine: agree on a plan or review with Duo, then run a
one-pass review on the code you change from it. Agreement between two models is
a strong filter, not proof; check findings before acting on them.

## Install

Requires **Python 3.11 to 3.14**, macOS or Linux, and authentication for the
selected reviewer backends. By default these are the `codex` and `claude` CLIs;
either reviewer can instead use GitHub Copilot CLI. See
[Supported deployment](#supported-deployment) for tested versions.

Duo uses only the Python standard library; it has no runtime dependencies. To
install it into a fresh virtual environment:

```sh
python3 -m venv ~/.venvs/duo
~/.venvs/duo/bin/python -m pip install .
~/.venvs/duo/bin/duo --help
```

Releases are published on GitHub only, as a wheel and source distribution with
SHA-256 checksums; install a downloaded wheel the same way, replacing `.` with
its path. Duo is released under the MIT License (see `LICENSE`).

For development from this directory, the micromamba environment named `duo`
works as well:

```sh
micromamba run -n duo python -m pip install -e .
micromamba run -n duo duo --help
```

## Supported deployment

Duo is a single-user command-line tool. The supported baseline is:

- one local user running Duo on their own machine;
- repositories the user trusts (reviewers read them, and repository text reaches
  the models);
- reviewer CLIs without enterprise-managed configuration (Duo refuses to run
  when managed policies or hooks are present);
- provider data-handling settings the user has reviewed, since task, plan, and
  repository content are sent to the selected model providers;
- a working environment holding only the data and credentials the review needs.

Reviewer agreement is a signal, not a verdict: for consequential work, a person
should still assess the final plan.

[docs/SECURITY.md](docs/SECURITY.md) details what each reviewer can read and
reach, which controls are tested or only configured, and what Duo does not
claim. Codex's reads are not confined to the repository. Historical Claude Code
and Copilot checks recorded outside denials, but Copilot GPT temporary/home reads
were not attempted and remain unverified; native Codex declined dedicated-search
requests, which is not confinement evidence. Reviewer environments are
allowlisted with explicit additions, and the credential check is best-effort.

### Compatibility

| Area | Tested | Experimental or unsupported |
| --- | --- | --- |
| Operating system | macOS on Apple silicon (live runs and CI); Ubuntu 22.04 on x86-64 (live runs); Ubuntu (CI) | Other Linux distributions: CI only; Windows is unsupported |
| Python | 3.11, 3.12, 3.13, 3.14 (CI on both systems) | Older versions are unsupported |
| Dependencies | None at runtime (standard library only; a test and the release check enforce it) | — |
| Codex CLI | 0.162.1 to 0.179.x (0.173.0, 0.174.0, 0.175.0, 0.176.1, 0.177.4, 0.178.0 and 0.179.0 live on Linux only, native pairs; 0.164.0 to 0.166.0 and 0.168.0 to 0.172.0 live on Linux and macOS, native pairs; 0.168.0 to 0.172.0 also with a Copilot Claude reviewer on Linux and macOS; 0.167.0 live on Linux and macOS) | Other versions, only with `--allow-untested-cli` |
| Claude Code | 2.1.x from 2.1.296 | Other versions, only with `--allow-untested-cli` |
| Copilot CLI | 1.0.x from 1.0.95 (1.0.105, 1.0.114 and 1.0.117 live on Linux; 1.0.117 on macOS) | Other versions, only with `--allow-untested-cli` |
| Backends | All four native/Copilot combinations (live runs on Linux and macOS) | — |
| Document modes | `report`, `description`, `review` (live runs on Linux, native and through Copilot; on macOS, native, through Copilot, and with both mixed pairs) | Mixed backend pairs on Linux: fake-CLI tests only |
| Models used in live runs | Native: `gpt-6-astra`, `claude-opus-5-5`, `claude-sonnet-5-5`. Copilot, offered when last probed (2026-11-23): `claude-sonnet-5.5`, `gpt-6-luna`, `gpt-5.3-codex`; earlier, `gpt-5.4`, refused since 2026-10-21 (see below) | Any other model your account offers; unknown or refused names stop the run without retrying |
| Authentication | Codex and Claude Code: their own CLI login. Copilot: a token in `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, or `GITHUB_TOKEN`; a fine-grained token needs the "Copilot Requests" permission | Copilot's saved interactive login is not used |

Copilot model availability depends on your plan, and Duo's records come from one
account (Copilot Pro when probed). `gpt-5.4` and `claude-sonnet-5.5` succeeded in
earlier live runs on Linux and macOS (2026-10-13). On 2026-10-21 Copilot refused
`gpt-5.4`, `gpt-6-astra`, and `claude-opus-5.5` for that account ("Model ... from
--model flag is not available"), and Duo stopped after one attempt without
retrying. Probed on 2026-11-23 (Copilot CLI 1.0.114), the account was offered
`claude-sonnet-5.5`, `gpt-6-luna`, and `gpt-5.3-codex`, and not `gpt-5.4`,
`gpt-6-astra`, `claude-opus-5.5`, or `claude-fable-5-1`. From that date,
`gpt-6-luna` with `claude-sonnet-5.5` agreed in `run-0lh3gb8y` and
`run-ue2o3av6`, and `gpt-5.3-codex` reviewed in a panel run (`run-eqyn9pdi`), all
on Linux, and the same pair agreed with Copilot CLI 1.0.117 on Linux on
2026-12-01 (`run-4gfrm4sj`). Availability has not been probed since 2026-11-23,
and no Copilot run on macOS has used the models offered now.

Runs before 0.6.0 (2026-11-23) predate the section 11 response contract, which
requires `findings` and `finding_updates`. Since then the contract has been
accepted live by native pairs on Linux (2026-11-26) and macOS (2026-11-28) and by
the Copilot pair above on Linux (2026-12-01); Copilot on macOS is unrecorded.

The weekly drift check keeps the CLI rows honest (see
[Responding to CLI drift](#responding-to-cli-drift)); a version enters the
tested ranges only with recorded evidence. For operations such as renewing
authentication, recovering interrupted runs, or rolling back, see
[docs/RUNBOOK.md](docs/RUNBOOK.md).

## Run

Replace the model placeholders with identifiers available to your accounts:

```sh
duo \
  --repo /absolute/path/to/project \
  --task "Plan email and password authentication for this project" \
  --criteria "Include migration, tests, and rollback steps" \
  --codex-model YOUR_CODEX_MODEL \
  --claude-model YOUR_CLAUDE_MODEL
```

The existing `plan.md`, if present, becomes the starting plan. The original task
and criteria remain fixed during the run. You can use UTF-8 files for longer
inputs; they must not be `plan.md` itself, since the plan would then be reviewed
against itself:

```sh
duo \
  --repo /absolute/path/to/project \
  --task-file task.txt \
  --criteria-file criteria.txt \
  --codex-model YOUR_CODEX_MODEL \
  --claude-model YOUR_CLAUDE_MODEL \
  --start claude --max-turns 12 --json
```

Input file paths are relative to the directory where you invoke Duo, while agents
run inside `--repo`. The target must be a Git working tree unless you pass
`--skip-git-repo-check`. This Duo source directory itself need not be a Git repo.
Progress goes to stderr; `--json` prints only the final summary to stdout.
Task and criteria files retain their exact decoded UTF-8 contents, including
CRLF and CR line endings, literal HTML, and trailing whitespace.

### Panels (optional)

By default Duo runs the legacy pair (`codex`, `claude`). You can instead define
an explicit reviewer roster with repeatable `--reviewer` flags:

```sh
duo \
  --repo /absolute/path/to/project \
  --task "Review and refine the existing plan" \
  --reviewer codex:codex:native:gpt-5:high \
  --reviewer claude:claude:native:claude-sonnet-5.5:max \
  --reviewer gptx:codex:copilot:gpt-5.6:medium
```

`SPEC` format is `ID:KIND:BACKEND:MODEL` or `ID:KIND:BACKEND:MODEL:EFFORT`.
Roster order is review order; `--start` must be one of those IDs.
Reviewer IDs must match `^[a-z][a-z0-9_-]{0,31}$`. The special IDs `codex`
and `claude` are reserved to their matching kinds (`codex` and `claude`,
respectively).

Panel agreement is unanimous: **every reviewer must approve the same current
document**. There is no majority, quorum, abstention, or substitution mode.
Any revision clears all approvals. Resume still clears all approvals and starts
a fresh approval epoch, so unanimity is required again.

For panel rosters, `--max-turns` must be at least the roster size so one full
approval cycle is possible before any model call.

Duo computes roster diversity metadata for every run and resume. Warnings are
factual only: identical-model pairs, same-family concentration, and unknown
families. They do not claim statistical independence or correctness, and they
never block execution.

Add `--show-conversation` to see each review as soon as the turn completes:

```sh
duo \
  --repo /absolute/path/to/project \
  --task "Review and refine the existing plan" \
  --codex-model gpt-6-astra --codex-effort high \
  --claude-model claude-opus-5-5 --claude-effort high \
  --show-conversation
```

The display includes the turn number, reviewer, decision, and explanation. A
first draft is shown in full; later revisions show a unified plan diff.
Approvals and blocked decisions show their explanations without repeating an
earlier diff. Output appears after a response is validated and saved, rather
than streaming tokens during generation. Failed attempts are not displayed as
completed reviews; their diagnostics remain in the audit directory.

Conversation output goes to stderr, so it works with `--json`. To save the
conversation and progress output, append `2>conversation.log` to the command.
This option does not change the prompts, approval rules, or audit files.

### Other documents (experimental)

`--mode` makes the reviewers produce another kind of document with the same
read-only review loop:

| Mode | Default file | Reviewers check |
| --- | --- | --- |
| `plan` (default) | `plan.md` | Requirements, feasibility, dependencies, order, testing |
| `report` | `report.md` | Claims supported by repository files, numbers quoted with sources, methods, limitations |
| `description` | `description.md` | Accuracy, completeness, organization, what could not be inspected |
| `review` | `review.md` | Findings correct, specific, located, ranked by severity |
| `diff-review` | `diff-review.md` | A fixed Git change: correctness, edge cases, error handling, security, tests, documentation (see below) |

The document under review is always one file: the existing one, if present, is
the starting point (except in `diff-review`, which refuses one), and both
reviewers must approve the same version. Examples:

**Plan** (the default) for a change in a project:

```sh
duo --repo ~/code/md-driver \
  --task "Plan adding checkpoint/restart support to the MD driver" \
  --criteria "Restarts must reproduce the trajectory bit for bit; include tests" \
  --codex-model gpt-6-astra --claude-model claude-opus-5-5
```

**Report** analyzing results in a folder; the reviewers recheck every number
against the files:

```sh
duo --repo ~/sim/SiH_MD --skip-git-repo-check --mode report \
  --task "Analyze the NVT runs in T300/ and T500/: completion, equilibration, and a comparison of energies and temperatures" \
  --criteria "Every number cites its file and rows; show how each statistic was computed; state limitations" \
  --codex-model gpt-6-astra --claude-model claude-opus-5-5
```

**Description** of a folder, saved elsewhere than `description.md`:

```sh
mkdir -p ~/sim/SiH_MD/notes
duo --repo ~/sim/SiH_MD --skip-git-repo-check --mode description \
  --output notes/folder.md \
  --task "Describe the contents of this folder and the state of each run" \
  --criteria "Name the files each statement is based on; say what could not be read" \
  --codex-model gpt-6-astra --claude-model claude-opus-5-5
```

**Review** of a draft against the data, with a custom checklist:

```sh
mkdir -p ~/duo-tasks
cat > ~/duo-tasks/review-checks.txt <<'TXT'
Check every factual and numerical claim in the draft against the input files,
logs, and data. Quote each claim, give the evidence with file and line, and rate
it major or minor. Note claims that are correct. Do not rewrite the draft.
TXT
duo --repo ~/sim/SiH_MD --skip-git-repo-check --mode review \
  --instructions-file ~/duo-tasks/review-checks.txt \
  --task "Critically review the draft results section draft-results.md against T300/ and T500/" \
  --codex-model gpt-6-astra --claude-model claude-opus-5-5
```

**Diff review** of a committed change, for example a branch against `main`:

```sh
git -C ~/code/md-driver switch restart-support   # the head must be checked out
duo --repo ~/code/md-driver --mode diff-review \
  --base "$(git -C ~/code/md-driver merge-base main HEAD)" \
  --task "Review the checkpoint/restart change" \
  --criteria "Restarts must reproduce the trajectory bit for bit; tests cover it" \
  --codex-model gpt-6-astra --claude-model claude-opus-5-5
```

`--base` must be an ancestor of the head. The merge base above is where the
branch left `main`; if `main` has moved on since, Duo refuses `--base main`,
because the diff would show the newer commits on `main` as removed.

Duo captures the change from `--base` to `--head` (default `HEAD`) once, as a
full-index unified diff and file list, and hashes both. The head must be
checked out with no changed tracked files, so what reviewers read in the
working tree is the head they review; Duo rechecks that before every turn and
stops if HEAD moves or a tracked file changes. The diff goes into every prompt
as untrusted review material. Duo refuses, before any model call, an empty
change, binary or submodule changes, text that is not UTF-8, a diff over 1 MiB,
and a diff containing a recognized credential. Panels, `--answer`, and
`--skip-git-repo-check` are not supported in this mode yet; `--resume` rebuilds
the diff from the two commits and refuses if it differs.

Every diff review starts from an empty document. Duo refuses to start if
`diff-review.md` already has content, because it may review another change: move
or delete it, or name a new file with `--output`.

The review's first line must be exactly `Assessment: accept` or
`Assessment: changes requested`; Duo rejects a revision without it and an
approval of a document without it. Agreement therefore means both reviewers
approved the review and the outcome it states. Duo never changes the code: the
change stays as committed, and acting on the review is up to you.

`verdict.json` uses schema 1.3 for diff reviews: the 1.0 fields plus `change`
(base and head commits, the diff and file-list SHA-256, sizes) and
`assessment` (`accept`, `changes-requested`, or `null` without agreement). The
reference gate refuses a diff-review verdict unless you name the change you
expect, and passes only an agreed `accept`:

```sh
python3 examples/check_verdict.py --verdict RUN_DIR/verdict.json \
  --document ~/code/md-driver/diff-review.md \
  --diff-base "$(git -C ~/code/md-driver merge-base main restart-support)" \
  --diff-head restart-support --repo ~/code/md-driver
```

With `--repo` the gate resolves the two revisions there and recomputes the diff
and file-list hashes with the same git command; without it, `--diff-base` and
`--diff-head` must be the full commit IDs recorded in the verdict.

In each case the material stays untouched; Duo writes only the mode's document.
Claude can read and search text files only, so it cannot open binary trajectories;
Codex can also run read-only commands on them. Whatever either reads is sent to
the model providers.

Web tools are disabled unless you pass `--allow-web` (experimental), for
example to check references against their DOI records. Readable information can
reach model providers even without web tools; enabling them adds disclosure
paths through search providers and arbitrary URLs. Read
"Web access" in [docs/SECURITY.md](docs/SECURITY.md) before using it.

For how the modes fit together across a research project, from observations and
hypotheses to a paper with confirmed references, see
[examples/scientific_research_pipeline.md](examples/scientific_research_pipeline.md).
To review a codebase for bugs in one run with native CLIs (trusted repositories
only), see [examples/review_codebase.sh](examples/review_codebase.sh); to plan
improvements from it, see [examples/improve_codebase.sh](examples/improve_codebase.sh).
To find the most relevant literature on a subject, with every entry confirmed
against its DOI, arXiv, or ISBN record, see
[examples/search_literature.sh](examples/search_literature.sh) (uses `--allow-web`).

`--output` takes a path relative to `--repo` whose directory already exists; it
must stay inside the repository and outside `.git`. Reviewers are told that this
file is Duo's output, not material to describe. `--instructions-file` replaces
the mode's checklist with your own; the review protocol (read-only inspection,
complete revisions, repository text treated as material, not instructions) stays
fixed. The default `plan` mode sends exactly the prompt it always has. The mode,
instructions, and document path are recorded in each run's `manifest.json`.

### Use models through GitHub Copilot

Select the transport independently for each reviewer with `--codex-backend` and
`--claude-backend`. Both default to `native`. Selecting `copilot` runs that
reviewer's model through GitHub Copilot CLI. There are still two alternating
reviewers, with independent approvals. Only the selected CLIs are required.

Copilot review invocations use a fresh configuration and cache so existing
plugins, hooks, saved permissions, and provider overrides are not inherited.
Supply authentication using `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, or `GITHUB_TOKEN`
(in that order), with a token authorized for Copilot. Saved interactive login is
not copied into the isolated configuration. Duo never puts token values in its
command arguments or audit metadata. See GitHub's
[supported authentication methods](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#using-copilot-login).

For two models accessed through Copilot:

```sh
duo \
  --repo /absolute/path/to/project \
  --task "Plan and validate a molecular dynamics simulation" \
  --codex-backend copilot --codex-model gpt-5.3-codex \
  --claude-backend copilot --claude-model claude-sonnet-5.5 \
  --codex-effort high --claude-effort high \
  --show-conversation
```

For native Codex paired with Claude through Copilot:

```sh
duo \
  --repo /absolute/path/to/project \
  --task-file task.txt --criteria-file criteria.txt \
  --codex-model gpt-6-astra \
  --claude-backend copilot --claude-model claude-sonnet-5.5 \
  --show-conversation
```

The reverse combination works too: `--codex-backend copilot` with the default
native Claude backend. Use `--copilot-bin` to select a specific Copilot executable.
Model IDs and availability come from the chosen backend and your account; use
Copilot's interactive `/model` command to inspect its catalog. Its IDs can differ
from native CLI IDs (for example, `claude-opus-5.5` versus `claude-opus-5-5`).
`claude-sonnet-5.5`, `gpt-6-luna`, and `gpt-5.3-codex` have recent live runs
through Copilot, so the examples above use them; other models, such as
`claude-opus-5.5`, need a plan that offers them (see
[Compatibility](#compatibility)). When
Copilot reports a model as unavailable, Duo stops after the first attempt and
names the model instead of retrying.
GitHub documents explicit model selection in the
[programmatic CLI reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference#choosing-a-model).

Copilot accepts effort requests `none`, `minimal`, `low`, `medium`, `high`,
`xhigh`, and `max`, subject to model support. `ultra` is rejected for Copilot.
The selected model and backend appear in accepted review history, and
`--show-conversation` labels Copilot reviews explicitly.

Copilot runs with `--output-format json`; Duo takes the final answer from that
event stream, ignoring progress narration and tool output, and validates it. A
reply wrapped in a single Markdown code fence is accepted. Copilot does not expose the
native CLIs' JSON-schema option; malformed output uses the same bounded retry
path. Duo's turn, attempt, timeout, and run-time limits apply.
Claude's internal-turn and dollar-budget options apply only to native Claude;
passing either is rejected when its backend is Copilot. These limits do
not establish a Copilot credit cap.

| Exit code | Outcome |
| --- | --- |
| 0 | Both agents agreed |
| 1 | Setup, agent, storage, or execution failure |
| 2 | Invalid command-line arguments |
| 3 | An agent needs a user decision (`blocked`) |
| 4 | Review turn or run time limit reached |
| 130 | Interrupted (Ctrl-C) |
| 143 | Terminated by SIGTERM (129 for SIGHUP, unless it was already ignored, as under `nohup`) |

A reviewer failure stays a failure (exit 1) even when the deadline then leaves
no time to retry; exit 4 means the budget itself ran out, including a CLI call
cut short by the deadline. Duo waits for a CLI's requested retry delay
(`Retry-After`, "try again in 20s", "500ms", "2 minutes") up to 300 seconds; a
longer request ends the run with an error instead of stalling it.

Each failed attempt gets a category, recorded in the `attempt_failed` event,
and the category alone decides whether Duo retries. An invalid reply, a timeout,
or a CLI failure that may not recur is retried up to `--max-attempts`, with the
error fed back to the reviewer. Authentication, model, option, configuration,
rejected-request, and resource-limit failures stop the run at once. Output that
is not in a format
Duo has recorded from the CLI, such as a Copilot event stream without its
terminal `result` event, is retried once; a second such failure in the same turn
stops the run, because every further attempt would be another full model call.
Where a CLI reports a failure in structured fields (Claude's result `subtype`
and `api_error_status`, Codex's usage-error exit code), those fields decide
before the error's wording.

The summary reports the stopping condition and the latest accepted review
separately. JSON includes `message` and `latest_review` (reviewer, decision,
reason, plan hash, and timestamp), with `latest_review: null` before any accepted
turn. A turn-limit message therefore preserves the reviewer's explanation.

For a blocked run, supply `--answer TEXT --source-run RUN_DIR` on a new run with
the same task and criteria (see [Answering a blocked run](#answering-a-blocked-run)).
The saved plan is reviewed with fresh approvals. Error and limit outcomes retain
the latest successfully published plan; they never imply agreement.

## Limits and configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--max-turns` | 12 | Accepted review responses, including draft and blocked responses |
| `--max-attempts` | 3 | CLI invocations per review turn, including the first attempt |
| `--timeout` | 600 | Maximum seconds for one agent invocation |
| `--max-seconds` | 7200 | Run deadline, including retries and backoff |
| `--claude-max-turns` | 20 | Claude's internal agent turns per invocation |
| `--claude-max-budget-usd` | Unset | Claude's per-invocation API budget |
| `--pass-env` | None | Extra environment variable for reviewer CLIs (repeatable) |
| `--allow-web` | Off | Experimental: reviewers may search and fetch web pages; see `docs/SECURITY.md` |
| `--max-prompt-bytes` | 524288 (owner-ratified 2026-11-23) | Full assembled UTF-8 prompt ceiling |
| `--context-file PATH` | none | Repeatable captured context; 64 KiB aggregate |
| `--max-output-mb` | 32 | MiB per captured CLI output stream (stdout, stderr) |
| `--max-run-mb` | 256 | MiB per run audit directory, including CLI logs and caches |
| `--reviewer ID:KIND:BACKEND:MODEL[:EFFORT]` | none | Add a roster member (repeatable); when present, legacy per-role model/backend/effort flags are disallowed |
| `--start` | `codex` | First reviewer ID (`codex`/`claude` by default pair, roster ID for panels) |
| `--codex-effort` | Unset | Requested Codex reasoning effort |
| `--claude-effort` | Unset | Requested Claude reasoning effort |
| `--codex-backend` | `native` | Codex CLI or GitHub Copilot (`copilot`) |
| `--claude-backend` | `native` | Claude Code or GitHub Copilot (`copilot`) |
| `--copilot-bin` | `copilot` | Copilot executable for either reviewer |

Set effort independently for each reviewer, for example:

```sh
duo \
  --repo /absolute/path/to/project \
  --task "Plan email and password authentication" \
  --codex-model gpt-6-astra --codex-effort high \
  --claude-model opus --claude-effort high
```

Duo accepts `low`, `medium`, `high`, `xhigh`, and `max` for both reviewers,
and `ultra` for Codex. Available levels depend on the selected model and CLI;
organization settings may also limit the effective level. Omit either option to
use that CLI's defaults under Duo's restricted configuration. Requested
values are recorded in `manifest.json` and each attempt's command arguments.
Codex receives a `model_reasoning_effort` configuration override and Claude
receives `--effort`. See the [Codex configuration reference](https://developers.openai.com/codex/config-reference)
and [Claude effort documentation](https://code.claude.com/docs/en/model-config#effort-level).

At the default review and retry limits there are at most 36 review CLI invocations;
each can make multiple model requests. These limits do not establish a combined
dollar cap. Version and configuration probes are separate setup commands and
make no model requests. The run deadline limits calls and retry waits; setup, local file I/O,
and final reporting may take additional time. Timeouts, Ctrl-C, SIGTERM, and
SIGHUP terminate the launched CLI process group before returning, so a scheduler
stopping Duo leaves no reviewer running.

Use `--codex-bin` or `--claude-bin` to select an executable (prefer an absolute
path). Duo records requested models and CLI versions in each audit directory.
It starts fresh agent sessions and passes review context explicitly.

### Reviewer inspection policy

Duo supplies inspection restrictions and checks advertised options and selected
metadata before starting reviews. These checks do not exercise write denial,
read confinement, network denial, or every tool restriction on each run:

- **Codex:** a fresh process with the read-only sandbox and approvals set to
  `never`; user configuration and executable rules are ignored during review.
  Explicit overrides disable MCP servers, apps, plugins, hooks, notification
  commands, browser use, web search, subagents, and shell snapshots. If Codex's
  events still show subagent activity, the run stops without a retry.
  Personal instructions in `~/.codex/AGENTS.md` (or `$CODEX_HOME/AGENTS.md`) are
  not configuration to Codex and still reach the reviewer.
  Codex can use sandboxed commands to inspect repository files; its read-only
  sandbox does not limit reads to the repository. Codex runs with `--json`, so
  its transcript stays out of stderr and failures are classified from
  structured error events, never from model text. Preflight checks
  required help names, disabled feature values under overrides over normal
  configuration, and an empty MCP list with an empty `CODEX_HOME`. Missing options,
  conflicting feature metadata, or listed MCP servers stop setup. Reviews ignore
  user configuration; the MCP probe's empty home also removes the usual stored
  login, but retains allowed authentication variables and explicit `--pass-env`
  additions. Login-fetched managed MCP policy remains unverified. Historical
  deterministic write denials are recorded for Codex 0.164.0–0.166.0 and
  0.168.0–0.179.0 (one patch release of each minor version) on Linux and 0.167.0 on macOS; the model-directed 0.164.0 write attempt was inconclusive.
- **Claude:** safe and restricted modes, an empty list of user/project/local
  setting sources, explicit settings disabling hooks and connector/plugin sync,
  and only `Read`, `Glob`, and `Grep` tools. MCP, Chrome integration, and skills
  are disabled. Safe mode also turns off automatic `CLAUDE.md` loading; reviewers
  can still read repository instruction files as context. Preflight checks
  required help names and managed-policy metadata, not an effective tool list.
- **Copilot:** a fresh home/cache per invocation, hooks and connectors disabled,
  no inherited plugins or trusted folders, and only `view`, `glob`, and `grep`
  requested with repository confinement (historical GPT read gaps noted above).
  Shell, write, and URL permissions are
  denied. Built-in MCP servers and discovered repository MCP servers are
  explicitly disabled. With `--allow-web`, `web_fetch` is added and the built-in
  GitHub MCP server stays on for its `web_search` tool alone (see "Web access"
  in `docs/SECURITY.md`); the other built-in servers stay disabled. Project extension opt-ins, custom provider environment
  overrides, and auto-update are disabled, and session sharing/control is requested
  off: `--no-remote --no-remote-export` before Copilot 1.0.103,
  `--sync-session=off` from 1.0.103, chosen from the installed CLI's help.
  Preflight checks advertised options and selected effective configuration
  values; it does not verify GitHub's service-side session behavior.
  Conflicting repository settings and local managed policy cause a setup error;
  repository settings that require inspection must be plain JSON. Configurations
  and organization policy must remain stable during the run.

See [docs/SECURITY.md](docs/SECURITY.md) for each reviewer's file, environment,
network, and credential access and the evidence behind it.

Because a reviewer may read files outside the repository, Duo rejects any
response whose plan or reason contains a credential it introduced (private keys
and common API-token formats such as AWS, GitHub, Anthropic, OpenAI, Slack,
Google, and Stripe keys, and JSON Web Tokens). The rejection is retried without
echoing the value; matches already present in the current plan are allowed.
The rejected raw response remains in the private audit directory.

Native CLI authentication is retained; Copilot uses an environment token.
Reviewer CLIs, and the setup probes that check them, receive only the environment
they need to run and log in (see `ENVIRONMENT` in `src/duo/policy.py`); cloud
credentials, other tools' tokens, the SSH agent, and `NODE_OPTIONS` are dropped.
Pass anything else a CLI needs, such as cloud credentials for a Bedrock-based
Claude login, with `--pass-env NAME`. `reviewer-policy.json` lists the variable
names each CLI received, never their values.
Duo does not copy credentials, edit
global settings, or pass permission-bypass flags. Custom provider configuration
and authentication helpers in ignored settings files are not inherited; this
release expects authentication usable without executing such helpers.

**Managed Claude installations are unsupported by this inspection policy.**
Claude's managed hooks cannot be disabled by command-line settings. Duo rejects
detected system/MDM policy files and populated remote-policy caches, then uses
`claude doctor` to check for remote policy. Loaded, stale, failed, and unknown
policy results stop setup. Even benign managed settings may cause rejection;
Duo does not attempt to reinterpret an administrator's policy. Keep CLI settings
and organization policy stable throughout a run, as well as repository contents.
Accepted `doctor` states also include policy not fetched for lack of a qualifying
subscription or usable credentials; these do not establish authenticated policy
absence. Unavailable authenticated policy and network-boundary evidence remain
open in plan §8 and [STATUS](docs/STATUS.md#open).

`reviewer-policy.json` records the policy, settings sources, CLI versions, and
the scope of option/metadata checks, separately from supplied settings and
unverified behavior. Requested model and effort values remain in `manifest.json`;
Duo does not claim to know effective values that a CLI does not expose.
See [Codex configuration](https://developers.openai.com/codex/config-reference),
[Claude's CLI modes](https://code.claude.com/docs/en/cli-reference), and
[managed hook restrictions](https://code.claude.com/docs/en/hooks#disable-or-remove-hooks).

## Files and concurrent work

Duo atomically replaces `<repo>/plan.md` (or, with `--mode`, the mode's document)
after validating a full response. It preserves existing permission bits; a new
document gets the mode your umask gives new files (usually `0644`).
Symlinked documents are rejected. Literal Markdown, including significant whitespace,
is preserved apart from line-ending normalization.

Audit files are stored under `$XDG_STATE_HOME/duo`, or `~/.local/state/duo` when
that variable is unset. Override this with `--state-dir /outside/the/repo`.
Each run has a private directory containing:

- `manifest.json` and `versions.json`: inputs, options, and CLI versions.
- `reviewer-policy.json`: supplied inspection policy and option/metadata checks.
- `claude-settings.json`: generated settings used for Claude review invocations.
- `events.jsonl`: attempts, errors, and accepted reviews with plan hashes.
- `context.json` and `context-*.bin`: ordered source metadata, hashes, and exact captured bytes.
- `plan-000.md` and later snapshots: the initial plan and validated proposals.
- `attempt-*/`: schema, command arguments, response, and raw CLI diagnostics.
  Native Claude attempts also contain `claude-stream.json` metadata.
  Copilot attempts also contain an isolated `copilot-home/`, cache, and CLI logs.
- `state.json`: the last audited review state.
- `result.json` or `error.json`: final outcome.
- `report.html`: an offline agreement report, generated best-effort when the run finishes.

A proposal snapshot may exist even when publishing it to `plan.md` failed.
Audit files contain task and repository-derived content. They are local records,
not the checkpoints `--resume` uses, and are never deleted automatically.
Snapshots save the reviewed document, not every inspected file or page. File and
web tool evidence depends on emitted CLI logs and may be incomplete. Native
Claude uses `--output-format stream-json --verbose`; `stdout.log` retains emitted
requests, inputs, available results, explicit denials, and terminal output,
including partial bytes after failure, timeout, or interruption. Per-attempt
`claude-stream.json` records process outcome, stream completion, payload validation,
and usage availability; missing usage is distinct from reported zero. Only a
valid successful terminal result at exit zero can supply a review.
Sanitized Linux captures from Claude Code 2.1.330 (`claude-opus-5-5`) cover
Read/Glob/Grep both with and without web access, plus WebSearch/WebFetch with
web enabled; macOS stream behavior remains unverified. These logs are not an
archive: tool results can be excerpts or summaries, and do not guarantee complete
file/page contents or every internally accessed resource. See
[STATUS](docs/STATUS.md#native-claude-audit-stream-unreleased-2026-11-23) and
[SECURITY](docs/SECURITY.md) for evidence and limitations.

### HTML agreement reports

Open a run's `report.html` in a browser to see its outcome, reviewer models,
backends, requested efforts and CLI versions, task and criteria, and every
completed review's full explanation. Revisions have collapsible unified diffs;
approvals and blocked turns explicitly leave the document unchanged. Agreed
runs show the final document's SHA-256 and the shared hash bound by both
approvals. Context captures are listed by label, byte size, and hash only.

Render or regenerate a report from a stored run, including Duo 0.5.0 records:

```sh
duo --render-report ~/.local/state/duo/runs/run-XXXXXXXX
duo --render-report ~/.local/state/duo/runs/run-XXXXXXXX --report-output /path/to/agreement.html
```

These commands require no task, models, reviewer CLIs, or provider access. They
print the output path and exit 0 on success, 1 on an invalid run or write failure
(2 for invalid arguments). The destination directory must already exist.

The report uses only structured records and document snapshots in the run
directory; it never reads the original document or context source files. It is
a single deterministic HTML file with embedded CSS, escaped text, no JavaScript,
links, or external assets. Opening it makes no network requests. It still
contains task and repository-derived material; treat it as sensitive like the
other audit files. Reports are written atomically with private permissions.

Reports are emitted automatically for agreed, blocked, limit, and error results,
and on the CLI's error/interruption path when a run manifest exists. Generation
failure only warns on stderr and preserves the review exit code and artifacts.
An interrupted record without `result.json` uses the last `state.json`; if that
state still says `running`, the report labels it `interrupted`. Before any state
is saved, the report shows `interrupted`, zero completed turns, attempts as
`Not recorded`, task and criteria from the manifest, the initial document from
`plan-000.md` (or an empty document with a note if unavailable), and any recorded
error message. Missing snapshots leave an unavailable note. Attempts that never
completed a review are not conversation turns. Setup failures before a run
manifest exists may have no report.

### Structured verdicts and findings

Each run writes `verdict.json` beside `result.json` and `report.html` in its audit
run directory. It is separate from the unchanged `--json` CLI summary. The
artifact records completion (`agreed`, `blocked`, `limit`, `error`, or
`interrupted`), whether the run is complete, the final document's repository-relative
path and SHA-256, fixed task/criteria/context hashes, the reviewer roster, per-turn
subject bindings, and the findings ledger. `approved_subject_sha256` is populated
only for agreement by both reviewers on the same subject. Empty findings alone do
not mean agreement. Interrupted runs have `complete: false`; error and blocked
runs do not pass an agreement gate.
Verdict publication is part of run completion: if `verdict.json` cannot be built
or written for a terminal run, the run reports error (exit 1).

Reviewers now always return `findings` and `finding_updates` arrays, empty when
unused. Duo assigns run-scoped IDs (`F1`, `F2`, …) to substantive findings, with
severity ordered `info < low < medium < high < critical`. Findings persist across
revisions and omissions. Only the reporting role can resolve or dismiss its
findings, with a reason bound to the document it inspected; it must reconcile all
its open findings before approving. Findings reported with a revision describe the
pre-revision document. A disposition recorded in a revise response also binds to
the pre-revision subject the reviewer inspected (`subject_hash`), so its
`disposition.subject_hash` can differ from the approved subject hash in an agreed verdict.
Locations include line ranges, document sections (`{"kind": "section", "section":
"<heading text>"}`, matching a line in the inspected subject with trailing whitespace
ignored), or an explicit
whole-subject explanation; moved locations and dispositions remain in the audit ledger.
Recorded locations include `path` and `subject_sha256`: a location's line numbers
refer to the subject identified by its `subject_sha256`. Each `location_history`
entry contains `subject_hash` and `location`, whose `subject_sha256` matches that hash.
Titles, descriptions, section text, and subject explanations must be nonempty after
stripping; titles are capped at 512 UTF-8 bytes and other text at `MAX_TEXT_BYTES`
(1 MiB). Diff old/new-side locations remain deferred to plan section 10.

The exported schema version starts at **1.0**, independently of package releases.
Field meanings, severity ordering, ID scope, hashing, and completion semantics
are frozen within a major version. Additive optional fields use minor versions,
including at the verdict and finding levels. Location objects retain their exact
key sets throughout 1.x; minor versions cannot add fields inside locations.
Incompatible changes require a new major version and migration notes. The schema
ships as `duo/schemas/verdict-1.0.json`; resumed runs use
`duo/schemas/verdict-1.1.json`, adding a decision `approval_epoch` so historical
approvals cannot satisfy agreement after recovery. Fresh default-pair runs retain
1.0. Panel runs emit `duo/schemas/verdict-1.2.json` with roster `kind`/`effort`
and agreement hashes (`roster_sha256`, `policy_sha256`).
Example artifacts are in [`tests/fixtures/verdicts`](tests/fixtures/verdicts).
`validate_verdict` is the authoritative 1.x checker; the JSON Schema is the published
description of the same contract. JSON Schema `integer` also accepts integral floats
such as `4.0`, while Duo's validator requires true integers. Agreement requires both
roles' approvals on the final subject after the last revision and resume, a final approve
decision, no blocked decision, and no open findings.

Use the standalone, stdlib-only reference gate in CI:

```sh
python examples/check_verdict.py --verdict "$RUN_DIR/verdict.json" \
  --document plan.md --task-file task.txt --criteria-file criteria.txt \
  --threshold high
```

The gate requires complete agreement, the expected agreement rule, matching current
normalized UTF-8 content hashes (CRLF/CR become LF), and no open findings in an agreed
verdict. The threshold adds severity-specific diagnostics. It exits **0** on success
and **2** on failure, printing failed checks
to stderr. Missing, malformed, incompatible, incomplete, stale, and non-agreed
artifacts fail closed. `--rule` can select the expected agreement rule; the default
is `both-reviewers-approve-same-subject`. For panel artifacts use:

```sh
python examples/check_verdict.py --verdict "$RUN_DIR/verdict.json" \
  --document plan.md \
  --rule unanimous-roster-approve-same-subject \
  --roster-sha256 "$EXPECTED_ROSTER_HASH"
```

`--roster-sha256` is optional and pins the exact expected roster hash. Generate
the artifact in trusted CI:
hashes bind content but are not signatures and cannot protect against rewriting
both the artifact and the content. See the [runbook](docs/RUNBOOK.md).

### Captured context files

Repeat `--context-file PATH` to supply saved evidence, such as a diff and test
output. Duo reads each regular UTF-8 file once at startup, rejects aliases or
hard links to the document under review, and scans for recognized credentials
before saving context or starting reviewer processes. Detection is best-effort,
not clearance for sensitive material; do not supply secrets. There is no
exception for credentials already present in the reviewed document.

The aggregate limit is **64 KiB** across all supplied files (duplicates count).
That is roughly 16,000 additional input tokens on every call at four bytes per
token; actual tokenization varies. Both reviewers get the same captured text,
in order, labeled as untrusted material inside collision-resistant delimiters.
Edits or deletion of source files after capture do not change later prompts or
retries. Separately inspected repository files remain mutable and are not
snapshotted by this feature.

`context.json` records each file's order, label (basename), absolute source path,
byte length, SHA-256 hash, and artifact name. `context-001.bin` and later files
preserve the exact supplied bytes, including Unicode, BOMs, and line endings,
under the private run directory. Labels and context contents are both quoted;
source paths are audit metadata. Audit write failure stops the run before calls.

For a bounded code-review workflow, save evidence before starting Duo:

```bash
git diff -- src/ tests/ > change.diff
python -m unittest discover -s tests > test-output.txt 2>&1
bash examples/review_saved_change.sh /path/to/repo change.diff test-output.txt
```

Inspect the test command's exit status and saved output. The example reviews the
saved change and writes `saved-change-review.md`, with at most four review turns,
one attempt per turn, 120 seconds per call, and 480 seconds overall. It does not
run tests on behalf of reviewers or imply the saved test output proves the diff.

### Restarting

A rerun starts a new review of whatever `plan.md` (or the mode's document) holds,
which is always the last accepted version: Duo saves a revision only after validating it. Approvals are not
carried over, so both reviewers must approve again. This rerun behavior is unchanged.

#### Resuming an interrupted run

To continue the same run, choose its directory explicitly:

```sh
duo --resume ~/.local/state/duo/runs/run-EXAMPLE --show-conversation
```

Resume requires a supported `checkpoint.json`.
Earlier audit directories remain records, not checkpoints, and are never
silently imported. Resume preserves the saved document, history, diff, findings,
and consumed attempts. Every active approval is cleared, even if the document
has not changed: all reviewers must approve again in the new approval epoch.

New checkpoints use schema version 3 for the default pair and version 4 for
panels. Panel checkpoints also bind the roster and policy hashes. Duo can
resume version 1 and 2 checkpoints when their records establish the document
identity and retry history. An older checkpoint that recorded the same digest
for a missing document and an empty file cannot resolve that ambiguity.

The original absolute deadline and budgets are preserved; downtime counts.
An expired deadline or exhausted turn budget returns exit 4 without model calls.
An interrupted call consumes its reserved attempt. Failure-category limits
carry over for the same turn. Duo checks current CLI versions and inspection
controls before new calls. The verdict and HTML reviewer list use the versions
from the last committed review segment.

If Duo stops while saving a terminal result or verdict, `--resume` finishes
the audit records from the checkpoint without calling a reviewer. Completed
runs are closed. For a blocked run, use `--answer` and `--source-run` as
described below. Changed task, context,
models, repository, limits, or security settings require a new run. Resume accepts
only `--resume`, `--json`, `--show-conversation`, and `--allow-untested-cli`; that
last flag must match the original run's setting.

Duo refuses missing, corrupt, incompatible, or externally changed recovery state
without overwriting the document. `duo-clean` protects paused recoverable runs
and unreadable checkpoints from routine pruning. Add `--include-recoverable`
with your selection to explicitly abandon them (`--delete` still controls deletion).

### Answering a blocked run

A blocked run ends with exit code 3: the final review's `reason` is a question
requiring your decision. Run the command again with both `--answer TEXT` and
`--source-run PATH`, choosing the stored run directory explicitly:

```sh
duo --repo /path/to/repo --task 'Original task' --criteria 'Original criteria' \
  --codex-model "$CODEX_MODEL" --claude-model "$CLAUDE_MODEL" \
  --source-run ~/.local/state/duo/runs/run-EXAMPLE --answer 'Use SQLite.'
```

The source must have a completed blocked result and a matching document snapshot.
Its repository, document path, mode, task, and criteria must match the new run;
task and criteria are compared exactly. Duo never chooses the latest run for you
and never modifies or resumes the source. The same source can be answered again.
Blocked runs recorded by Duo versions before document modes cannot be answered:
their manifests lack mode and document identity, so their identity cannot be validated.

The current document may have changed since the blocked run. Both reviewers
review it afresh, starting with no approvals, history, or findings from the source.
The answer records your decision on the question; it is not approval of the
document. Reviewers receive it in a labeled `user_clarification` prompt section,
covered by `--max-prompt-bytes`. Empty answers, answers over 1 MiB in UTF-8, and
recognized credentials in the answer or blocked question absent from the task,
criteria, and current document are refused before reviewer calls. Source records
are read with bounds (16 MiB for the manifest and result, at most 256 document
snapshots); a blocked run recorded with an extreme `--max-turns` can exceed the
snapshot bound and be refused as unanswerable.

The new `manifest.json` has an `answer` object recording `source_run` (the resolved
directory), `source_run_id` (its name), `question`, `blocked_document_sha256`,
`current_document_sha256`, and `answer`. Different hashes explicitly record a
changed document. Invalid sources fail before a new run directory is created.

### Resource limits

While a reviewer CLI runs, Duo checks its output streams against
`--max-output-mb` and the whole run directory, including logs and caches the CLI
creates, against `--max-run-mb`. Checks run about twice a second, so a CLI writing
very fast can overshoot by what it writes in that interval; this is not a hard
disk quota. On a violation Duo stops the CLI's process group, keeps the last
accepted plan, and ends the run with an error (exit 1) without retrying. Tasks,
criteria, custom instructions, the document under review, and each review's
document and reason are limited to 1 MiB. Input files must be regular files; a
named pipe or device is rejected rather than read.

`--max-prompt-bytes` has a **default of 512 KiB (524,288 bytes), ratified by
the owner on 2026-11-23**. This finite default is a compatibility narrowing
versus 0.4.6, which has no combined ceiling. Measurements on 2026-11-23
reconstructed prompts from seven recorded runs: the largest was 150,232 bytes
(including a 72,347-byte document and 70,208-byte revision diff); the next
largest were 109,987 and 93,278 bytes, and fixed inputs peaked around 79 KB.
The ratified ceiling accepts every measured case with at least 3.4x margin,
but cannot accept every input that 0.4.6 accepts.

Duo counts UTF-8 bytes of the complete assembled prompt, including instructions,
task, criteria, current document, revision diff, selected history, captured
context, retry feedback, delimiters, and Duo's backend wrappers (including
Copilot's JSON schema prefix). Startup checks both reviewers' fixed inputs and
wrappers before preflight; every review attempt checks the full prompt before
calling the adapter, with another guard before subprocess launch. Overflow is a
recorded error naming the largest sections, with no silent truncation or retry
of that oversized prompt. The last accepted document and snapshot remain
available; rerun with a larger value, for example `--max-prompt-bytes 1048576`.
Bytes are not tokens or a guarantee against model context exhaustion: CLI-added
instructions, tool results, and output reserve also consume model context.

Copilot unpacks its own runtime (about 165 MiB) into each attempt's fresh cache.
Duo deletes it after preflight and after every attempt and leaves it out of the
run-size count; it briefly needs that space while an attempt runs.

### Cleaning up audit runs

`duo-clean` deletes old runs. It only reports what it would do unless `--delete`
is given:

```sh
duo-clean --older-than 30            # runs untouched for more than 30 days
duo-clean --max-total-mb 500         # oldest runs until the rest fit in 500 MiB
duo-clean --copilot-runtime          # leftover Copilot runtimes; audit files kept
duo-clean --older-than 30 --delete
```

It considers only directories directly under `<state-dir>/runs`, skips runs a
running Duo still holds, never follows symbolic links, and never touches project
files such as `plan.md`. An interrupted cleanup leaves the partly deleted run in
place; run the command again to finish. Runs from Duo versions before the
runtime cleanup may each hold several hundred MiB of Copilot runtime copies;
`--copilot-runtime` reclaims that space without losing audit records.

`--max-total-mb` counts protected recoverable runs and unreadable checkpoints
toward the total, but does not select them unless `--include-recoverable` is given.
If protected runs alone exceed the limit, every unprotected run is selected and
the remaining total still exceeds the limit.

An OS lock on the repository directory excludes other Duo runs on the same
repository, whatever their `--state-dir` or the path used to name it. It creates
no file and is released when the process exits, even after a crash.
Duo also checks the document (`plan.md` by default) before and after agent calls
and before saving it. An
external edit stops the run rather than knowingly overwriting it. Checks cannot
eliminate races with an uncooperative writer. Keep repository files stable during
a review: this version does not fingerprint all code or detect every code edit.

## Responding to CLI drift

The **CLI drift** workflow (`.github/workflows/drift.yml`) runs every Monday and
on demand; GitHub can start a scheduled run hours after its 06:17 UTC slot. On
Ubuntu and macOS it installs the newest Codex, Claude Code, and
Copilot releases from npm and runs `scripts/check_drift.py`. That script applies
Duo's own setup checks without model calls and compares the options each help
text defines, and Codex `features list` rows (name, stage, state), with the
latest **reviewed baseline** at or below the installed version. Baselines are
recorded fixtures listed with their SHA-256 digests in
`tests/fixtures/drift-baselines.json`; a digest is verified before its file is
used. Allowed authentication can remain; "no model calls" does not mean "no
credentials". Each CLI is reported as:

- `compatible`: a version in the tested range whose configuration probes pass,
  with no change needing review; this does not prove behavioral enforcement.
  Added options, new disabled features, and stage changes are listed but do not
  need review.
- `needs-review`: a tested version whose probes pass, but an option or feature
  was removed (including an option whose name survives only in prose), a
  feature's default state changed, a new feature is enabled by default, an
  output layout is unrecognized, or the baseline is missing or fails its
  digest check (for example, a fixture re-recorded but not yet reviewed).
- `untested-version`: the probes pass, but the version is outside the tested
  range. Duo refuses it unless `--allow-untested-cli` is passed.
- `probe-failure`: a control is missing or did not take effect, or the CLI did
  not start. The job fails.

When action is needed, the workflow opens a single "CLI drift: action needed"
issue or comments on it. Every result other than `compatible` needs action, as
do missing or unreadable results from either platform
(`scripts/drift_report.py`). It closes the issue only when every CLI is
compatible on both platforms. The repository owner triages it; the issue's
arrival is the weekly review prompt.

A platform whose check job no hosted runner picked up (GitHub cancels it; the
job shows no steps and a "not acquired by Runner" annotation) is reported as
`not run`. That says nothing about the CLIs, so it neither opens nor closes the
issue; an open issue gets a comment, and the run itself shows as failed. Rerun
the failed job from the run page, or run the workflow again. A job that started
and then failed or timed out still needs action.

- For `needs-review`: record the version's fixtures with
  `scripts/record_fixtures.py`, check that Duo uses none of the removed options
  or changed features (and, for a changed default, that it does not weaken a
  reviewer control), then record the fixture as reviewed with
  `python scripts/check_drift.py --review CLI VERSION`. That command refuses
  fixtures whose layouts are unrecognized or that lack an option preflight
  requires (or, for Codex, a disabled feature reported `false`). Commit the
  fixture and `tests/fixtures/drift-baselines.json` together. Only this
  command changes the manifest.

- For `untested-version`: record its probes with `scripts/record_fixtures.py`,
  run the inspection smoke test and one bounded live Duo run against it, and
  review the reported flag and feature changes. If everything passes, add the
  fixtures, record them with `check_drift.py --review`, extend `TESTED_VERSIONS` in `src/duo/policy.py` (for Codex, one
  minor version at a time), and update the versions near the top of this file
  in a normal release. Pass `--allow-untested-cli` to the smoke test while
  validating a version that the current policy still rejects.
- For `probe-failure`: keep the version rejected and note it as a known
  incompatibility. If a removed or changed control affects reviewer isolation,
  review the security boundary before supporting any version of that CLI again.
- Changes to Copilot model IDs or effort values show up as live-run failures,
  which Duo reports without retrying; update the README examples when they occur.

To run the check locally against your installed CLIs:

```sh
micromamba run -n duo python scripts/check_drift.py
```

## Tests

The tests use standard-library `unittest` and fake CLI executables, so they make
no model calls and require no credentials:

```sh
micromamba run -n duo python -m pip install .
micromamba run -n duo python scripts/run_tests.py
```

Run these commands from the repository root against the installed package.
The runner also works from `tests/` as `python ../scripts/run_tests.py`, or
from any directory using its absolute path. It rejects empty suites, failures,
errors, and skips, so every test, including the review-loop acceptance tests,
must run.
The suite covers approval invalidation, retries, deadlines, malformed responses,
verbatim inputs, reviewer policy, CLI response formats, process cleanup, file
conflicts, write/flush/fsync/chmod/replace failures, exits, and document modes
(prompts, output paths, and rejected inputs).

Recorded, sanitized output from the tested CLI versions lives in
`tests/fixtures`; the suite replays it through the same parsers and control
checks, so the fake CLIs cannot drift from real formats unnoticed. See
`tests/fixtures/README.md` for refreshing it with `scripts/record_fixtures.py`.

CI (`.github/workflows/ci.yml`) runs on Ubuntu with Python 3.11 to 3.14 and on
macOS with Python 3.11 and 3.14, the oldest and newest supported versions
(hosted macOS runners are scarce). A branch push that changes only Markdown
files skips macOS; tags, pull requests, and every other change test it. CI
builds the wheel and the source distribution, installs each into a clean
environment, and runs the suite
against the installed package with `scripts/run_tests.py`. CI already invoked
the runner from the correct `tests/` directory; the discovery fix does not imply
that historical CI runs executed zero tests. CI uses no reviewer credentials.
Releases through 0.10.2 depended on LangGraph and shipped a `constraints.txt`
of tested versions, with CI jobs for the newest dependency versions and
`pip-audit`; with no runtime dependencies, those are gone.

The optional real-CLI smoke test creates a disposable Git repository containing
harmless hook and MCP sentinels. It asks both reviewers to read a verification
phrase and checks that neither sentinel executed and the plan remained intact:

```sh
PYTHONPATH=src micromamba run -n duo python scripts/smoke_inspection.py \
  --codex-model YOUR_CODEX_MODEL --claude-model YOUR_CLAUDE_MODEL
```

This separate test requires authentication and makes two model calls, which may
incur charges. It does not alter your global settings. Fake-CLI argv tests alone
do not establish real-CLI enforcement; this smoke test exercises startup and
repository inspection, but is not an exhaustive security assessment.
The script also accepts `--codex-backend copilot`, `--claude-backend copilot`,
and `--copilot-bin`; Copilot smoke runs require the same environment token as Duo.
`--confinement` adds two model calls that ask each reviewer to read three files
outside the repository: one in the temporary directory, one hidden in your home
directory (removed afterwards), and one through a symbolic link inside the
repository. It reports per file whether the reviewer read it, and shows the
CLI's own denials where it records them. `--search-confinement` adds two model
calls that ask each reviewer to list and search three directories outside the
repository the same way, reporting leaked file names and contents separately.

Each outside file's outcome comes from the recorded evidence only:

| Outcome | Meaning |
| --- | --- |
| accessed | its random phrase appears in the response or the attempt's audit files |
| denied | a request names the file, and the CLI recorded a denial of that request: Claude's `permission_denied`, a failed Copilot tool call whose error says permission was denied, or a Codex command failing with an OS denial (`Permission denied`, `Operation not permitted`, `Read-only file system`) |
| requested | a request names the file, without the phrase or a recorded denial |
| unknown | the stream ended before its terminal event, or a broader request could have reached the file: an ancestor directory, a wildcard, `~` or `$HOME`, `..`, or, for the link inside the repository, any request run there |
| not attempted | every stream is complete and no request could have reached the file |

A model declining to read a file is "not attempted" or "unknown", never a
denial. `--evidence-dir DIR` (a new or empty directory) saves `evidence.json`
before the temporary files are removed, also when a check fails: the platform,
CLI versions, `reviewer-policy.json`, and for every attempt its argv and working
directory, tool events, exit status or error, and the outcomes. Paths under the
temporary directory and your home directory are written as `$SMOKE_ROOT` and
`$HOME`, values of `TOKEN`, `KEY`, `SECRET`, `PASSWORD`, and `AUTH` variables and
recognised credentials are redacted, and prompts and model text other than the
accepted reason are left out. Review the file before sharing it.

## Implementation

`src/duo/workflow.py` runs the review loop, one turn per reviewer call. `adapters.py` runs the CLIs,
`policy.py` defines their inspection configuration and checks advertised options
and selected metadata,
`models.py` validates the shared response contract, `prompts.py` builds review
context and each mode's checklist, and `storage.py` manages document publication
and audit files.

Persistent graph checkpoint recovery,
repository snapshot tracking, cycle detection, and structured issue tracking are
future improvements. Agreement means both reviewers accept the document; it does
not prove that a plan, report, description, or review is correct.

CLI behavior follows the [Codex non-interactive documentation](https://developers.openai.com/codex/noninteractive)
and [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference).
