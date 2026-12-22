"""Capture a Git change for diff review: one fixed, hashed subject.

The change is the difference between two commits, so it cannot drift while the
run is going. The repository is still checked: HEAD must stay at the reviewed
head and tracked files must stay unchanged, so what reviewers read in the
working tree is the head they are reviewing.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from .models import MAX_TEXT_BYTES, RunError, new_secret, normalize

# Plumbing (diff-tree) ignores the porcelain diff.* settings that change output
# (prefixes, renames, order files, external diff, textconv, color). Quoting and
# the algorithm are pinned too. Submodules are never ignored: diff-tree would
# otherwise omit a change to one whose .gitmodules entry sets "ignore = all".
# examples/check_verdict.py uses the same argv.
DIFF_ARGS = ("-c", "core.quotePath=false", "diff-tree", "-r", "-p", "--no-renames",
             "--full-index", "--no-color", "--no-ext-diff", "--no-textconv",
             "--src-prefix=a/", "--dst-prefix=b/", "--diff-algorithm=myers",
             "--indent-heuristic", "--ignore-submodules=none", "-U3")
FILES_ARGS = ("-c", "core.quotePath=false", "diff-tree", "-r", "-z", "--no-renames",
              "--full-index", "--ignore-submodules=none", "--raw")
NUMSTAT_ARGS = ("-c", "core.quotePath=false", "diff-tree", "-r", "-z", "--no-renames",
                "--ignore-submodules=none", "--numstat")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
BINARY_LINE = re.compile(r"^(Binary files .* differ|GIT binary patch)$", re.M)


def git_environment() -> dict[str, str]:
    """No user or system Git configuration, no redirected repository, C messages."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0",
               GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return env


def git(repo: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                                env=git_environment(), stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RunError(f"Cannot run git for the diff review: {exc}") from exc
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RunError(f"git {args[0] if args[0] != '-c' else args[2]} failed: "
                       f"{message[-1] if message else 'exit ' + str(result.returncode)}")
    return result.stdout


def resolve(repo: Path, revision: str, label: str) -> str:
    if not revision.strip() or revision.startswith("-"):
        raise RunError(f"{label} must name a commit")
    try:
        commit = git(repo, "rev-parse", "--verify", "--end-of-options",
                     revision + "^{commit}").decode().strip()
    except RunError as exc:
        raise RunError(f"{label} {revision!r} is not a commit in the repository") from exc
    if not COMMIT.fullmatch(commit):
        raise RunError(f"{label} did not resolve to a full commit ID")
    return commit


def require_ancestor(repo: Path, base: str, head: str) -> None:
    """The base must be in the head's history.

    Otherwise the diff would also undo whatever the base gained since the two
    diverged, and reviewers would see that as part of the change.
    """
    try:
        common = git(repo, "merge-base", base, head).decode().strip()
    except RunError as exc:
        raise RunError("--base and --head have no common ancestor in this repository "
                       "(a shallow clone may lack it)") from exc
    if common != base:
        raise RunError(f"--base ({base[:12]}) is not an ancestor of the head ({head[:12]}): the diff "
                       "would show commits made only on the base as removed. Use their merge base: "
                       f"--base {common}")


@dataclass(frozen=True)
class Change:
    base: str
    head: str
    text: str
    files: tuple[dict, ...]

    @property
    def data(self) -> bytes:
        return self.text.encode("utf-8")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def files_sha256(self) -> str:
        return hashlib.sha256(canonical(list(self.files))).hexdigest()

    def record(self) -> dict:
        return {"kind": "git-diff", "base": self.base, "head": self.head,
                "diff_sha256": self.sha256, "diff_bytes": len(self.data),
                "files_sha256": self.files_sha256, "files": len(self.files)}


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def changed_files(repo: Path, base: str, head: str) -> tuple[dict, ...]:
    raw = git(repo, *FILES_ARGS, base, head).split(b"\0")
    files = []
    index = 0
    while index < len(raw) and raw[index]:
        try:
            meta = raw[index].decode("ascii")
            if not meta.startswith(":") or index + 1 >= len(raw):
                raise ValueError(meta)
            old_mode, new_mode, old_blob, new_blob, status = meta[1:].split(" ")
        except (UnicodeError, ValueError) as exc:
            raise RunError("Unexpected git diff-tree output; diff review cannot list the change") from exc
        path = raw[index + 1].decode("utf-8", "strict")
        files.append({"path": path, "status": status, "old_mode": old_mode, "new_mode": new_mode,
                      "old_blob": old_blob, "new_blob": new_blob})
        index += 2
    return tuple(sorted(files, key=lambda item: item["path"]))


def binary_paths(repo: Path, base: str, head: str) -> list[str]:
    fields = git(repo, *NUMSTAT_ARGS, base, head).split(b"\0")
    binary = []
    for field in fields:
        added, _, rest = field.partition(b"\t")
        deleted, _, path = rest.partition(b"\t")
        if added == b"-" and deleted == b"-":
            binary.append(path.decode("utf-8", "replace"))
    return binary


def capture_change(repo: Path, base_revision: str, head_revision: str, document: Path) -> Change:
    """Refuse, before any model call, anything Duo cannot show reviewers in full."""
    try:
        top = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    except (RunError, UnicodeError) as exc:
        raise RunError("Diff review needs --repo to be a Git repository") from exc
    if top != repo:
        raise RunError(f"Diff review needs --repo to be the repository's top level ({top})")
    base = resolve(repo, base_revision, "--base")
    head = resolve(repo, head_revision, "--head")
    check_repository(repo, head, document)
    require_ancestor(repo, base, head)
    try:
        files = changed_files(repo, base, head)
    except UnicodeError as exc:
        raise RunError("A changed path is not valid UTF-8; diff review cannot show it") from exc
    if not files:
        raise RunError("The change from --base to --head is empty; there is nothing to review")
    submodules = [item["path"] for item in files if "160000" in (item["old_mode"], item["new_mode"])]
    if submodules:
        raise RunError(f"Diff review does not support submodule changes: {', '.join(submodules[:5])}")
    binary = binary_paths(repo, base, head)
    if binary:
        raise RunError(f"Diff review does not support binary changes: {', '.join(binary[:5])}")
    data = git(repo, *DIFF_ARGS, base, head)
    if len(data) > MAX_TEXT_BYTES:
        raise RunError(f"The diff exceeds the {MAX_TEXT_BYTES // 1024} KiB limit "
                       f"({len(data)} bytes); review a smaller change")
    try:
        text = data.decode("utf-8")
    except UnicodeError as exc:
        raise RunError("The diff is not valid UTF-8; diff review cannot show it") from exc
    # Independent of --numstat: a binary file can never reach reviewers as a
    # placeholder line they cannot review.
    if BINARY_LINE.search(text):
        raise RunError("Diff review does not support binary changes")
    kind = new_secret(normalize(text), "")
    if kind:
        raise RunError(f"The diff contains a recognized credential ({kind}); remove it before review")
    return Change(base, head, text, files)


def check_repository(repo: Path, head: str, document: Path) -> None:
    """HEAD is the reviewed head and tracked files match it, apart from Duo's document."""
    current = git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    if current != head:
        raise RunError(f"HEAD ({current[:12]}) is not the reviewed head ({head[:12]}); "
                       "check out the head commit before reviewing it")
    entries = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=no",
                  "--ignore-submodules=none").split(b"\0")
    own = document.relative_to(repo).as_posix().encode("utf-8")
    changed = []
    skip = False
    for entry in entries:
        if skip:
            skip = False
            continue
        if not entry:
            continue
        status, path = entry[:2], entry[3:]
        if status[:1] in (b"R", b"C"):
            skip = True  # the source path follows in the next field
        if path != own:
            changed.append(path.decode("utf-8", "replace"))
    if changed:
        raise RunError("Tracked files differ from the reviewed head: "
                       f"{', '.join(changed[:5])}; commit or stash them first")


def recapture(repo: Path, base: str, head: str, document: Path, expected_sha256: str) -> Change:
    """Rebuild a recorded change on resume and refuse if it is not the same diff."""
    change = capture_change(repo, base, head, document)
    if change.base != base or change.head != head or change.sha256 != expected_sha256:
        raise RunError("The recomputed diff does not match the recorded change; "
                       "start a new diff review")
    return change
