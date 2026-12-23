from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from typing import Callable

from . import copilot
from .diversity import classify_roster
from .models import (AgentError, AgentTimeout, Config, DEFAULT_CLAUDE_MAX_TURNS, ReviewerSpec, RunError,
                     SCHEMA, validate_payload)
from .policy import (CLAUDE_SETTINGS, check_claude_managed_files, claude_options, claude_tools,
                     codex_options, reviewer_environment, verify_controls, verify_version)
from .prompts import backend_prefix, check_prompt_budget
from .storage import RunStore, run_usage


class LimitExceeded(Exception):
    """A resource limit was exceeded while the CLI ran; the message is safe to report."""


POLL_SECONDS = 0.5  # how often limits are checked; overshoot is bounded by output rate x this


def run_process(argv: list[str], prompt: str, repo: Path, timeout: float,
                stdout: Path, stderr: Path, *, env: dict[str, str] | None = None,
                check: Callable[[], str | None] | None = None) -> int:
    """Keep diagnostics on disk and terminate the entire CLI process group.

    While the CLI runs, ``check`` is called every POLL_SECONDS; a message from it
    stops the process group and raises LimitExceeded.
    """
    with stdout.open("wb") as out, stderr.open("wb") as err:
        process = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=out, stderr=err,
            cwd=repo, start_new_session=True, env=env,
        )

        def feed() -> None:
            # A thread, so a CLI that exits or stops reading cannot block monitoring.
            try:
                process.stdin.write(prompt.encode("utf-8"))
                process.stdin.close()
            except (OSError, ValueError):
                pass

        writer = threading.Thread(target=feed, daemon=True)
        try:
            writer.start()
            deadline = time.monotonic() + timeout
            while True:
                try:
                    process.wait(timeout=max(0.0, min(POLL_SECONDS, deadline - time.monotonic())))
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(argv, timeout) from None
                    message = check() if check else None
                    if message:
                        raise LimitExceeded(message)
        except BaseException:
            # Monitoring and setup failures must stop the reviewer too, including
            # filesystem errors while measuring its output or audit directory.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise
        finally:
            if writer.ident is not None:
                writer.join(timeout=5)
    # A fast CLI may finish between checks; its output still counts.
    message = check() if check else None
    if message:
        raise LimitExceeded(message)
    return process.returncode


FENCED_JSON = re.compile(r"\A```(?:json)?[ \t]*\n(.*)\n[ \t]*```\Z", re.DOTALL)
DIAGNOSTIC_BYTES = 8192


def parse_json(text: str, *, allow_fence: bool = False) -> object:
    if allow_fence:
        # Model replies may wrap the object in one Markdown code fence.
        text = text.strip()
        match = FENCED_JSON.match(text)
        if match:
            text = match.group(1)
    try:
        return json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise AgentError("Agent returned missing or invalid JSON") from exc


def read_json(path: Path, *, allow_fence: bool = False) -> object:
    try:
        if path.stat().st_size > 16 * 1024 * 1024:
            raise AgentError("Agent response exceeds the 16 MiB limit", category="limit")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise AgentError("Agent returned missing or invalid JSON") from exc
    return parse_json(text, allow_fence=allow_fence)


def copilot_final_candidate(data: object) -> bool:
    """A message that can be the answer: text, an empty tool-request list, final phase.

    `toolRequests` must be present: if the field were renamed, a tool-calling
    message would otherwise look final.
    """
    return (isinstance(data, dict) and isinstance(data.get("content"), str)
            and bool(data["content"].strip()) and data.get("toolRequests") == []
            and data.get("phase") in (None, "final_answer"))


def copilot_recorded_message(data: object) -> bool:
    """An assistant message with the fields and values recorded in every fixture.

    Anything else means Copilot's event format changed: a renamed field or a
    new phase would otherwise only disqualify the answer, and every retry
    would repeat the full model call.
    """
    return (isinstance(data, dict) and isinstance(data.get("content"), str)
            and isinstance(data.get("toolRequests"), list)
            and data.get("phase") in COPILOT_PHASES)


COPILOT_PHASES = (None, "commentary", "final_answer")
# Events that mean the agent kept working; none may follow the final answer.
COPILOT_ACTIVITY = ("assistant.message", "assistant.turn_start", "user.message")
COPILOT_MCP_FIELDS = ("mcpServerName", "mcpConfigServerName", "mcpToolName", "mcpConfigSource")


def short(value: object) -> str:
    """A stream value quoted in an error message; tool names come from the model."""
    return repr(str(value)[:60])


def copilot_policy_event(kind: object, data: object, search: bool) -> str | None:
    """Why an event shows Copilot outside Duo's MCP policy, or None.

    Only the search server may run, and only with --allow-web; its one tool is
    web_search, marked read-only. Provider-side web search counts as web access.
    """
    if not isinstance(data, dict):
        data = {}
    if kind == "session.mcp_servers_loaded":
        servers = data.get("servers")
        if not isinstance(servers, list) or not all(isinstance(s, dict) for s in servers):
            return "an unreadable MCP server list"
        for server in servers:
            allowed = search and server.get("name") == copilot.SEARCH_SERVER and server.get("source") == "builtin"
            if server.get("status") != "disabled" and not allowed:
                return f"MCP server {short(server.get('name'))} {short(server.get('status'))}"
    elif kind == "session.mcp_server_status_changed":
        if data.get("status") != "disabled" and not (search and data.get("serverName") == copilot.SEARCH_SERVER):
            return f"MCP server {short(data.get('serverName'))} {short(data.get('status'))}"
    elif kind == "tool.execution_start":
        mcp = any(key in data for key in COPILOT_MCP_FIELDS) or data.get("toolName") == copilot.SEARCH_TOOL
        if mcp and not (search and data.get("toolName") == copilot.SEARCH_TOOL
                        and data.get("mcpToolName") == copilot.SEARCH_TOOL
                        and data.get("mcpServerName") == copilot.SEARCH_SERVER
                        and data.get("mcpConfigServerName") == copilot.SEARCH_SERVER
                        and data.get("mcpConfigSource") == "builtin" and data.get("readOnly") is True):
            return f"MCP tool call {short(data.get('toolName'))}"
    elif isinstance(kind, str) and kind.startswith("assistant.server_tool") and not search:
        return "provider-side web search"
    return None


def copilot_reply(path: Path, *, search: bool = False) -> object:
    """The final assistant answer from Copilot's JSONL event stream.

    Text output is wrapped for a terminal, which breaks JSON strings, and mixes
    progress narration with the answer. Events carry each message unchanged.
    The answer is the last assistant message, it must be the only final
    candidate, no agent activity may follow it, and a successful terminal
    `result` event must come after it. Tool output is never a candidate.
    Any event outside Duo's MCP policy (`copilot_policy_event`, with `search`
    for --allow-web) refuses the reply as a configuration failure.
    """
    messages = []  # (index, data) for every assistant.message, in order
    activity = []  # indexes of events that show further agent work
    results = []  # (index, success)
    phased = False
    try:
        # Events include tool results, so allow more than a single response.
        if path.stat().st_size > 64 * 1024 * 1024:
            raise AgentError("Copilot output exceeds the 64 MiB limit", category="limit")
        with path.open(encoding="utf-8") as lines:
            for index, line in enumerate(lines):
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                except RecursionError as exc:
                    # Not skipped: an unread event could be one Duo's policy refuses.
                    raise AgentError("Copilot stream has an event nested too deeply to read",
                                     category="stream") from exc
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                violation = copilot_policy_event(kind, event.get("data"), search)
                if violation:
                    raise AgentError(f"Copilot ran outside Duo's tool policy: {violation}",
                                     category="configuration")
                if kind == "result":
                    exit_code = event.get("exitCode")
                    results.append((index, isinstance(exit_code, int)
                                    and not isinstance(exit_code, bool) and exit_code == 0))
                if kind in COPILOT_ACTIVITY or (isinstance(kind, str) and kind.startswith("tool.")):
                    activity.append(index)
                if kind == "assistant.message":
                    data = event.get("data")
                    messages.append((index, data))
                    if isinstance(data, dict) and data.get("phase") is not None:
                        phased = True
    except (OSError, UnicodeError) as exc:
        raise AgentError("Agent returned missing or invalid JSON") from exc
    # Format checks first: they decide whether the stream is one Duo can read.
    if not messages:
        raise AgentError("Copilot stream has no assistant message", category="stream")
    if not all(copilot_recorded_message(data) for _, data in messages):
        raise AgentError("Copilot stream has an assistant message in an unrecorded format",
                         category="stream")
    if not results:
        raise AgentError("Copilot stream is missing a successful terminal result event",
                         category="stream")
    if any(not success for _, success in results):
        raise AgentError("Copilot stream has an unsuccessful terminal result event",
                         category="stream")
    candidates = [index for index, data in messages if copilot_final_candidate(data)]
    if not candidates:
        raise AgentError("Copilot returned no final answer")
    if len(candidates) > 1:
        raise AgentError("Copilot stream has more than one final answer")
    index, data = messages[-1]
    if index != candidates[0]:
        raise AgentError("Copilot's last assistant message is not a final answer")
    if phased and data.get("phase") != "final_answer":
        raise AgentError("Copilot's final message is not marked as the final answer")
    if any(later > index for later in activity):
        raise AgentError("Copilot continued working after its final answer")
    if any(earlier < index for earlier, _ in results):
        raise AgentError("Copilot stream has a terminal result event before its final answer",
                         category="stream")
    return parse_json(data["content"], allow_fence=True)


def read_tail(path: Path, size: int = DIAGNOSTIC_BYTES) -> str:
    # CLIs report fatal errors last; earlier output may quote the repository.
    with path.open("rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(f.tell() - size, 0))
        return f.read().decode("utf-8", errors="replace")


def claude_error_text(envelope: object) -> str:
    """Claude's error metadata only; review text is never classified."""
    if not isinstance(envelope, dict):
        return ""
    fields = [str(envelope.get("subtype", ""))]
    if envelope.get("is_error") is True:
        fields.append(str(envelope.get("result", ""))[:DIAGNOSTIC_BYTES])
    return "\n".join(fields)


# Python 3.14's JSON parser can accept nesting that formerly raised RecursionError.
# Claude events nest well under 20 levels; 128 leaves ample room while bounding depth.
CLAUDE_MAX_JSON_DEPTH = 128


def check_claude_json_depth(text: str) -> None:
    """Bound container nesting before parsing; leave JSON syntax validation to loads."""
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > CLAUDE_MAX_JSON_DEPTH:
                raise AgentError("Claude returned missing or invalid stream data", category="stream")
        elif char in "]}":
            depth -= 1


def claude_result(path: Path, metadata: dict, *, max_output_mb: int) -> dict:
    """Read a complete JSONL stream, never an intermediate assistant answer.

    Unknown event types are retained on disk and tolerated. Every emitted line
    must still be an event object, and exactly one result must end the stream.
    Metadata describes the stream, independently of process/workflow success.
    """
    metadata.update(completion="invalid", terminal_results=0, usage_available=False,
                    usage=None)
    terminal = None
    last_type = None
    try:
        if path.stat().st_size > max_output_mb * 1024 * 1024:
            raise AgentError(f"Claude output exceeds the {max_output_mb} MiB limit "
                             "(--max-output-mb)", category="limit")
        with path.open(encoding="utf-8") as lines:
            for line in lines:
                if not line.strip():
                    continue
                check_claude_json_depth(line)
                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise AgentError("Claude returned an invalid stream event",
                                     category="stream") from exc
                if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                    raise AgentError("Claude returned an invalid stream event", category="stream")
                last_type = event["type"]
                if last_type == "result":
                    metadata["terminal_results"] += 1
                    terminal = event
    except (OSError, UnicodeError, RecursionError) as exc:
        raise AgentError("Claude returned missing or invalid stream data", category="stream") from exc
    if metadata["terminal_results"] != 1:
        metadata["completion"] = "missing" if terminal is None else "ambiguous"
        raise AgentError("Claude stream must contain exactly one terminal result", category="stream")
    if last_type != "result":
        raise AgentError("Claude emitted events after its terminal result", category="stream")
    if not isinstance(terminal.get("subtype"), str) or type(terminal.get("is_error")) is not bool:
        raise AgentError("Claude returned an invalid result envelope", category="stream")
    metadata["completion"] = ("success" if terminal["subtype"] == "success"
                              and terminal["is_error"] is False else "unsuccessful")
    metadata["usage_available"] = isinstance(terminal.get("usage"), dict)
    metadata["usage"] = terminal["usage"] if metadata["usage_available"] else None
    return terminal


def claude_tail_results(path: Path) -> list[dict]:
    """Result events from the stream's tail, even if another event is damaged."""
    events = (_json_line(line) for line in read_tail(path, 8 * DIAGNOSTIC_BYTES).splitlines())
    return [event for event in events if isinstance(event, dict) and event.get("type") == "result"]


def claude_stream_error_text(path: Path) -> str:
    """Bounded failure diagnostics, even if another stream event is damaged."""
    return "\n".join(claude_error_text(event) for event in claude_tail_results(path)[-4:])


def codex_error_text(events: Path) -> str:
    """Error messages from Codex's JSONL events; agent messages are never read."""
    messages = []
    # Failures are the last events; the first tail line may be partial.
    for line in read_tail(events, 8 * DIAGNOSTIC_BYTES).splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "turn.failed" and isinstance(event.get("error"), dict):
            messages.append(str(event["error"].get("message", "")))
        elif event.get("type") == "error":
            message = str(event.get("message", ""))
            # Reconnection notices are transient; the final error follows them.
            if not message.startswith("Reconnecting"):
                messages.append(message)
    return "\n".join(message[:DIAGNOSTIC_BYTES] for message in messages[-4:])


MODEL_UNAVAILABLE = "Requested model is unavailable in the selected CLI"
MODEL_NEEDS_CREDITS = "Requested model needs usage credits the account does not have"
OPTION_REJECTED = "Installed CLI does not support a requested option"

# Wording fallbacks, used only when no structured field decides: lowercase
# fragment -> (category, message). FAILURE_ATTEMPTS decides retries.
FAILURE_WORDING = {
    "authentication failed": ("authentication", "Authentication failed; sign in to the agent CLI"),
    "not logged in": ("authentication", "Agent CLI is not logged in"),
    "invalid api key": ("authentication", "Agent authentication is invalid"),
    "unauthorized": ("authentication", "Agent authentication is unauthorized"),
    "authentication required": ("authentication", "Agent CLI authentication is required"),
    "no authentication": ("authentication", "Agent CLI authentication is required"),
    "unknown model": ("model", MODEL_UNAVAILABLE),
    "model is not supported": ("model", MODEL_UNAVAILABLE),
    # Claude Code reports an unknown or inaccessible model this way.
    "unrecognized_model": ("model", MODEL_UNAVAILABLE),
    "issue with the selected model": ("model", MODEL_UNAVAILABLE),
    # Copilot CLI: 'Model "<name>" from --model flag is not available.'
    "from --model flag is not available": ("model", MODEL_UNAVAILABLE),
    "unknown option": ("option", OPTION_REJECTED),
    "unexpected argument": ("option", "Installed CLI does not support a requested argument"),
    "error loading config": ("configuration", "Agent configuration is incompatible with inspection policy"),
    "invalid configuration": ("configuration", "Agent configuration is incompatible with inspection policy"),
    "requirements.toml": ("configuration", "Managed Codex configuration is incompatible with inspection policy"),
    "not inside a trusted directory": ("configuration", "Codex requires a Git repository or --skip-git-repo-check"),
    "error_max_turns": ("limit", "Claude exhausted its internal turn limit"),
    "error_max_budget_usd": ("limit", "Claude exhausted its per-call budget"),
}

# Claude result-envelope subtypes that decide on their own (error_max_turns is
# recorded in claude-2.1.330 events-maxturns.jsonl).
CLAUDE_SUBTYPES = {name: FAILURE_WORDING[name] for name in ("error_max_turns", "error_max_budget_usd")}
# HTTP statuses that may succeed on retry; other 4xx statuses reject the request.
TRANSIENT_STATUSES = frozenset({408, 409, 425, 429})


def claude_failure(envelope: object) -> tuple[str, str] | None:
    """(category, message) from a Claude result envelope's structured fields, if they decide."""
    if not isinstance(envelope, dict):
        return None
    subtype = envelope.get("subtype")
    if isinstance(subtype, str) and subtype in CLAUDE_SUBTYPES:
        return CLAUDE_SUBTYPES[subtype]
    status = envelope.get("api_error_status")
    if envelope.get("is_error") is not True or type(status) is not int:
        return None
    if status in (401, 403):
        return "authentication", f"Agent API rejected its authentication (HTTP {status})"
    if status == 404:
        # Recorded for an unknown model (claude-2.1.296 result-unrecognized-model.json).
        return "model", MODEL_UNAVAILABLE
    if (envelope.get("api_error_code") == "credits_required"
            or envelope.get("api_error") == "model_requires_usage_credits"):
        # An HTTP 429 that retrying cannot clear (claude-2.1.333 result-credits-required.json).
        return "model", MODEL_NEEDS_CREDITS
    if status in TRANSIENT_STATUSES or 500 <= status < 600:
        return "transient", f"Agent API failed (HTTP {status}); see the attempt diagnostics"
    if 400 <= status < 500:
        return "request", f"Agent API rejected the request (HTTP {status})"
    return None


def classify_failure(diagnostic: str, model: str | None = None, *,
                     structured: tuple[str, str] | None = None) -> AgentError:
    """Use diagnostic text for classification only; never echo it into prompts.

    A structured (category, message) decision, when the CLI provided one, takes
    precedence over wording. The configured model name, not CLI output, may
    appear in the message.
    """
    text = diagnostic.lower()
    decision = structured or next(
        (value for fragment, value in FAILURE_WORDING.items() if fragment in text), None)
    if decision is None:
        decision = ("transient", "Agent CLI failed; see the attempt diagnostics")
    category, message = decision
    if category == "model" and model:
        message = f"{message}: {model}"
    retry_after = retry_delay(text) if category == "transient" else None
    return AgentError(message, category=category, retry_after=retry_after)


def codex_usage_error(code: int, events: Path) -> bool:
    """Codex's argument parser exits 2 before emitting any event (codex-cli 0.172.0)."""
    if code != 2:
        return False
    try:
        return not any(isinstance(event, dict) for event in
                       (_json_line(line) for line in read_tail(events).splitlines()))
    except OSError:
        return False


# Codex event item types that only a running subagent produces. A refused call to
# a tool Codex does not offer is a "tool_call" item (0.178.0 and later) or no event.
CODEX_SUBAGENT_ITEMS = ("collab_tool_call", "sub_agent_activity")


def refuse_codex_subagents(events: Path) -> None:
    """Stop the run if Codex's JSONL events show subagent activity.

    A backstop for agents.enabled=false. Before 0.176.0 Codex logs a wait for a
    subagent but not its start, so an empty result does not prove none ran.
    """
    try:
        # The output limit bounds the file; most lines are skipped unparsed.
        with events.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if not any(name in line for name in CODEX_SUBAGENT_ITEMS):
                    continue
                event = _json_line(line)
                item = event.get("item") if isinstance(event, dict) else None
                if isinstance(item, dict) and item.get("type") in CODEX_SUBAGENT_ITEMS:
                    raise AgentError("Codex used subagents, which Duo turns off; its review was "
                                     "not accepted. Check for managed Codex settings and CLI "
                                     "compatibility", category="configuration")
    except OSError as exc:
        raise AgentError("Cannot read the agent CLI's captured output", category="local") from exc


def _json_line(line: str) -> object:
    try:
        return json.loads(line)
    except (ValueError, RecursionError):
        return None


RETRY_AFTER = re.compile(
    r"(?:retry-after\s*[:=]\s*|(?:retry|try again) (?:in|after)\s+)(\d+(?:\.\d+)?)\s*"
    r"(ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hours?)?\b")
def retry_delay(text: str) -> float | None:
    """A requested delay in seconds. A bare number is seconds, as in Retry-After."""
    match = RETRY_AFTER.search(text)
    if not match:
        return None
    unit = (match.group(2) or "s").lower()
    if unit == "ms" or unit.startswith("milli"):
        scale = 0.001
    elif unit.startswith("h"):
        scale = 3600
    elif unit.startswith("m"):
        scale = 60
    else:
        scale = 1
    return float(match.group(1)) * scale


class CLIAdapter:
    def __init__(self, config: Config, store: RunStore):
        self.config = config
        self.store = store
        self.policy_verified = False
        self.untested: dict[str, str] = {}
        self.settings_path = self.store.path / "claude-settings.json"
        self.copilot_session: list[str] = []  # set by preflight for the installed Copilot

    def environment(self, cli: str) -> dict[str, str]:
        return reviewer_environment(cli, self.config.pass_env)

    def probe(self, argv: list[str], env: dict[str, str] | None = None) -> str:
        """Run a setup probe without model calls; allowed authentication may remain.

        Uses the reviewer's restricted environment unless an explicit probe
        environment is supplied (e.g. the empty Codex home for MCP listing).
        """
        if env is None:
            env = self.environment("claude" if argv[0] == self.config.claude_bin else "codex")
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=30,
                                  cwd=self.config.repo, env=env, stdin=subprocess.DEVNULL)
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            raise RunError("Cannot verify reviewer configuration; CLI probe failed") from exc
        if proc.returncode:
            raise RunError("Cannot verify reviewer configuration; CLI probe returned an error")
        return proc.stdout

    def preflight(self) -> dict[str, str]:
        self.policy_verified = False
        roster = self.config.roster()
        native = {spec.kind for spec in roster if spec.backend == "native"}
        uses_copilot = any(spec.backend == "copilot" for spec in roster)
        if uses_copilot:
            copilot.require_auth(os.environ)
        if "claude" in native:
            check_claude_managed_files()
        versions = {}
        untested = []
        for agent, binary in (("codex", self.config.codex_bin),
                              ("claude", self.config.claude_bin)):
            if agent not in native:
                continue
            if shutil.which(binary) is None:
                raise RunError(f"{agent} executable not found: {binary}")
            try:
                proc = subprocess.run([binary, "--version"], capture_output=True, text=True,
                                      timeout=15, cwd=self.config.repo, env=self.environment(agent))
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise RunError(f"Cannot run {agent} --version") from exc
            if proc.returncode:
                raise RunError(f"{agent} --version failed")
            # The whole output is checked; only its start is recorded.
            status = verify_version(agent, proc.stdout, self.config.allow_untested_cli)
            versions[agent] = proc.stdout.strip()[:200]
            if status == "untested":
                untested.append(agent)
        if not self.config.skip_git_repo_check:
            try:
                proc = subprocess.run(
                    ["git", "rev-parse", "--is-inside-work-tree"],
                    cwd=self.config.repo, capture_output=True, text=True, timeout=15,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise RunError("Cannot check whether the target is a Git repository") from exc
            if proc.returncode or proc.stdout.strip() != "true":
                raise RunError("Target must be a Git repository; use --skip-git-repo-check otherwise")
        if "claude" in native:
            self.store.json("claude-settings.json", CLAUDE_SETTINGS)
        policy = verify_controls(self.config.codex_bin, self.config.claude_bin,
                                 self.settings_path, self.probe, agents=native,
                                 pass_env=self.config.pass_env, allow_web=self.config.allow_web)
        if uses_copilot:
            directory = Path(tempfile.mkdtemp(prefix="copilot-preflight-", dir=self.store.path))
            versions["copilot"], policy["copilot"] = copilot.preflight(self.config, directory)
            self.copilot_session = policy["copilot"]["session_flags"]
            if policy["copilot"].get("version_status") == "untested":
                untested.append("copilot")
        if self.config.reviewers:
            policy["reviewers"] = {
                spec.id: {"kind": spec.kind, "backend": spec.backend, "model": spec.model}
                for spec in roster
            }
        else:
            policy["reviewers"] = {
                agent: {"backend": getattr(self.config, f"{agent}_backend"),
                        "model": getattr(self.config, f"{agent}_model")}
                for agent in ("codex", "claude")
            }
        policy["diversity"] = classify_roster(roster)
        # Names only: which variables each reviewer CLI receives, never their values.
        policy["environment"] = {cli: sorted(self.environment(cli)) for cli in sorted(native)}
        if uses_copilot:
            # Built as a review builds it, so Duo's own Copilot settings are listed too.
            names = directory / "environment"
            names.mkdir()
            policy["environment"]["copilot"] = sorted(copilot.environment(names, self.config.pass_env))
        policy["versions"] = versions
        # Probes still ran; the versions are simply not part of the supported set.
        self.untested = {name: versions[name] for name in untested}
        policy["untested_cli"] = self.untested
        self.store.json("reviewer-policy.json", policy)
        self.policy_verified = True
        return versions

    def command(self, member_id: str, directory: Path) -> list[str]:
        config = self.config
        spec = config.spec(member_id)
        if spec.backend == "copilot":
            return copilot.command(config, spec, directory, self.copilot_session)
        if spec.kind == "codex":
            argv = [config.codex_bin, "--no-daemon", "exec", "--sandbox", "read-only",
                    "--ignore-user-config", "--ignore-rules", "--strict-config",
                    # JSONL events on stdout keep the transcript out of stderr
                    # and report failures as structured error events.
                    "--ephemeral", "--json", "-m", spec.model,
                    "--output-schema", str(directory / "review.schema.json"),
                    "-o", str(directory / "response.json")]
            if spec.effort is not None:
                argv += ["-c", f'model_reasoning_effort="{spec.effort}"']
            argv += codex_options(config.allow_web)
            if config.skip_git_repo_check:
                argv.append("--skip-git-repo-check")
            return argv + ["-"]
        argv = [config.claude_bin, "-p", "--model", spec.model,
                "--output-format", "stream-json", "--verbose", "--json-schema", json.dumps(SCHEMA),
                "--tools", ",".join(claude_tools(config.allow_web)),
                "--allowedTools", ",".join(claude_tools(config.allow_web)),
                *claude_options(self.settings_path), "--disallowedTools", "mcp__*",
                "--no-session-persistence", "--max-turns",
                str(config.claude_max_turns or DEFAULT_CLAUDE_MAX_TURNS)]
        if spec.effort is not None:
            argv += ["--effort", spec.effort]
        if config.claude_max_budget_usd is not None:
            argv += ["--max-budget-usd", str(config.claude_max_budget_usd)]
        return argv

    def limit_message(self, stdout: Path, stderr: Path) -> str | None:
        """A resource-limit violation for the running attempt, or None."""
        output_limit = self.config.max_output_mb * 1024 * 1024
        for stream in (stdout, stderr):
            try:
                if stream.stat().st_size > output_limit:
                    return (f"Agent CLI {stream.stem} exceeded the {self.config.max_output_mb} MiB "
                            "output limit (--max-output-mb)")
            except FileNotFoundError:
                pass
        if run_usage(self.store.path) > self.config.max_run_mb * 1024 * 1024:
            return (f"Run storage exceeded the {self.config.max_run_mb} MiB limit (--max-run-mb), "
                    "including CLI logs and caches")
        return None

    def __call__(self, member_id: str, prompt: str, timeout: float) -> dict:
        spec = self.config.spec(member_id)
        backend = spec.backend
        check_prompt_budget(prompt, self.config.max_prompt_bytes, backend)
        prompt = backend_prefix(backend) + prompt
        if not self.policy_verified:
            self.preflight()
        if spec.kind == "claude" and backend == "native":
            check_claude_managed_files()
        directory = self.store.attempt_dir()
        env = self.environment(spec.kind)
        if backend == "copilot":
            copilot.check_sources(self.config.repo)
            env = copilot.environment(directory, self.config.pass_env)
            copilot.require_auth(env)
        schema = directory / "review.schema.json"
        schema.write_text(json.dumps(SCHEMA), encoding="utf-8")
        argv = self.command(member_id, directory)
        (directory / "command.json").write_text(json.dumps(argv), encoding="utf-8")
        stdout, stderr = directory / "stdout.log", directory / "stderr.log"
        # Raw CLI events survive failures and interruption; they are not an
        # archive of every inspected file or page.
        self.store.event({"event": "cli_start", "agent": member_id, "kind": spec.kind,
                          "backend": backend, "model": spec.model,
                          "attempt_dir": directory.name})
        if backend == "native" and spec.kind == "claude":
            return self.claude_attempt(argv, prompt, timeout, stdout, stderr, env, spec)
        try:
            code = run_process(argv, prompt, self.config.repo, timeout, stdout, stderr, env=env,
                               check=lambda: self.limit_message(stdout, stderr))
        except subprocess.TimeoutExpired as exc:
            if backend == "native" and spec.kind == "codex":
                refuse_codex_subagents(stdout)
            raise AgentTimeout("Agent CLI timed out") from exc
        except LimitExceeded as exc:
            # Retrying would likely repeat the runaway output; stop the run instead.
            raise AgentError(str(exc), category="limit") from exc
        except OSError as exc:
            raise AgentError("Cannot start or capture the agent CLI", category="local") from exc
        finally:
            if backend == "copilot":
                copilot.discard_runtime(directory)
        if backend == "native" and spec.kind == "codex":
            refuse_codex_subagents(stdout)
        if code:
            # Bounded reads; diagnostic text is kept local, never put in a prompt.
            # Only structured error fields are read from stdout, which otherwise
            # carries model text (Copilot's stdout is never read).
            diagnostic = read_tail(stderr)
            structured = None
            if backend == "native" and spec.kind == "codex":
                diagnostic += "\n" + codex_error_text(stdout)
                if codex_usage_error(code, stdout):
                    structured = ("option", OPTION_REJECTED)
            raise classify_failure(diagnostic, spec.model, structured=structured)
        if backend == "copilot":
            return validate_payload(copilot_reply(stdout, search=self.config.allow_web))
        if spec.kind == "codex":
            return validate_payload(read_json(directory / "response.json"))

    def claude_attempt(self, argv: list[str], prompt: str, timeout: float,
                       stdout: Path, stderr: Path, env: dict[str, str],
                       spec: ReviewerSpec) -> dict:
        metadata = {"process_status": "interrupted", "returncode": None,
                    "payload_validated": False}
        stream_error = None
        envelope = None
        failing = False
        try:
            try:
                code = run_process(argv, prompt, self.config.repo, timeout, stdout, stderr,
                                   env=env, check=lambda: self.limit_message(stdout, stderr))
                metadata.update(process_status="exited", returncode=code)
            except subprocess.TimeoutExpired as exc:
                metadata["process_status"] = "timeout"
                raise AgentTimeout("Agent CLI timed out") from exc
            except LimitExceeded as exc:
                metadata["process_status"] = "resource_limit"
                raise AgentError(str(exc), category="limit") from exc
            except OSError as exc:
                metadata["process_status"] = "capture_error"
                raise AgentError("Cannot start or capture the agent CLI", category="local") from exc
            finally:
                # Also inspect partial logs after timeout, SIGTERM, or Ctrl-C.
                # Parsing failure must never replace the original interruption.
                try:
                    envelope = claude_result(stdout, metadata,
                                             max_output_mb=self.config.max_output_mb)
                except AgentError as exc:
                    stream_error = exc
            if code:
                diagnostic = read_tail(stderr) + "\n" + (
                    claude_error_text(envelope) if envelope is not None
                    else claude_stream_error_text(stdout))
                results = [envelope] if envelope is not None else claude_tail_results(stdout)
                raise classify_failure(diagnostic, spec.model,
                                       structured=claude_failure(results[-1] if results else None))
            if stream_error:
                raise stream_error
            if metadata["completion"] != "success":
                raise classify_failure(claude_error_text(envelope), spec.model,
                                       structured=claude_failure(envelope))
            result = validate_payload(envelope.get("structured_output"))
            metadata["payload_validated"] = True
            return result
        except BaseException:
            failing = True
            raise
        finally:
            try:
                self.store.json(f"{stdout.parent.name}/claude-stream.json", metadata)
            except Exception as exc:
                if not failing:
                    raise AgentError("Cannot write Claude stream metadata", category="local") from exc
