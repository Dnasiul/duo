"""Summarize drift-check results across platforms and decide the drift issue's action.

The weekly drift workflow tracks one issue. It is opened (or commented on) when
any platform needs attention, and closed only when every expected platform
reported every CLI as compatible. Attention is needed for any result other than
`compatible` (removals and other changes needing review, untested versions,
probe failures, baseline digest mismatches), and for missing or unreadable
platform results.

One exception: a platform whose check job never got a runner (GitHub cancels a
job that no hosted runner picks up) is reported as `not run`. That says nothing
about drift, so on its own it neither opens nor closes the issue; an open issue
gets a comment. It needs the job list (`--jobs`); without one, missing results
need attention as before.

Standard library only: the report job does not install Duo.

  python3 scripts/drift_report.py --run-url URL --open-issue NUMBER \\
      --platforms ubuntu-latest macos-latest --jobs jobs.json --body body.md drift-*.json

JOBS is the run's job list, as `[{"name", "conclusion", "runner_name"}, ...]`.

prints one action: create, comment, close, or none.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

CLIS = ("codex", "claude", "copilot")
ATTENTION, INCOMPLETE, CLEAN = "attention", "incomplete", "clean"


def detail(item: dict) -> str:
    if item.get("error"):
        return str(item["error"])
    changes = [f"{kind} {what}: {', '.join(names)}"
               for kind, diff in (item.get("changes") or {}).items()
               for what, names in diff.items()]
    review = item.get("review") or []
    parts = [f"**review:** {'; '.join(review)}"] if review else []
    return "; ".join(parts + changes) or "none"


def never_ran(job: object) -> bool:
    """Whether a check job was cancelled before any runner picked it up."""
    return (isinstance(job, dict) and job.get("conclusion") == "cancelled"
            and not job.get("runner_name"))


def summarize(results: dict[str, object], platforms: list[str],
              clis: tuple[str, ...] = CLIS,
              jobs: dict[str, dict] | None = None) -> tuple[list[str], str]:
    """Table rows and the state: ATTENTION, INCOMPLETE or CLEAN.

    RESULTS maps platform to parsed JSON; JOBS maps platform to its check job."""
    rows, attention, incomplete = [], False, False
    for platform in platforms:
        items = results.get(platform)
        if platform not in results and never_ran((jobs or {}).get(platform)):
            incomplete = True
            rows.append(f"| {platform} | | | not run | | no runner picked up the check job; "
                        "rerun it from the run page |")
            continue
        if not isinstance(items, list):
            attention = True
            rows.append(f"| {platform} | | | missing results | | the check job did not finish; see the run |")
            continue
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                attention = True
                rows.append(f"| {platform} | | | unreadable result | | {item!r} |")
                continue
            seen.add(item.get("cli"))
            attention |= item.get("status") != "compatible"
            rows.append(f"| {platform} | {item.get('cli')} | {item.get('version') or '?'} | "
                        f"{item.get('status')} | {item.get('baseline') or '?'} | {detail(item)} |")
        for cli in clis:
            if cli not in seen:
                attention = True
                rows.append(f"| {platform} | {cli} | | missing result | | no result for this CLI |")
    for platform in sorted(set(results) - set(platforms)):
        attention = True
        rows.append(f"| {platform} | | | unexpected platform | | results from an unexpected job |")
    return rows, ATTENTION if attention else INCOMPLETE if incomplete else CLEAN


def action(state: str, open_issue: str | None) -> str:
    if state == ATTENTION:
        return "comment" if open_issue else "create"
    if state == INCOMPLETE:
        return "comment" if open_issue else "none"
    return "close" if open_issue else "none"


def load(paths: list[Path]) -> dict[str, object]:
    results: dict[str, object] = {}
    for path in paths:
        platform = path.name.removeprefix("drift-").removesuffix(".json")
        try:
            results[platform] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            results[platform] = None
    return results


def load_jobs(path: Path | None) -> dict[str, dict]:
    """Check jobs by platform, from job names like `check (macos-latest)`."""
    try:
        jobs = json.loads(path.read_text(encoding="utf-8")) if path else []
    except (OSError, ValueError):
        return {}
    found = {}
    for job in jobs if isinstance(jobs, list) else []:
        name = job.get("name") if isinstance(job, dict) else None
        if isinstance(name, str) and name.startswith("check (") and name.endswith(")"):
            found[name[len("check ("):-1]] = job
    return found


def body(rows: list[str], run_url: str) -> str:
    return ("Weekly CLI drift check: " + run_url + "\n\n"
            "| Platform | CLI | Version | Result | Baseline | Details |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            + "\n".join(rows) + "\n\nSee \"Responding to CLI drift\" in README.md.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--platforms", nargs="+", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--open-issue", default="", help="Number of the open drift issue, if any")
    parser.add_argument("--jobs", type=Path, help="The run's job list (JSON)")
    parser.add_argument("--body", type=Path, required=True)
    args = parser.parse_args()
    rows, state = summarize(load(args.files), args.platforms, jobs=load_jobs(args.jobs))
    args.body.write_text(body(rows, args.run_url), encoding="utf-8")
    print(action(state, args.open_issue or None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
