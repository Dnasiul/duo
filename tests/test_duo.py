from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from duo.adapters import CLIAdapter, claude_failure, classify_failure, run_process
from duo.cli import main
from duo.models import (MAX_TEXT_BYTES, SECRET_PATTERNS, AgentError, Config, RunError,
                        new_secret, validate_payload, validate_review)
from duo.policy import CODEX_DISABLED
from duo.prompts import build_prompt, revision_diff
from duo.storage import content_hash, PlanFile, RunStore, atomic_write, read_input, run_lock
from duo.workflow import Reviewer, initial_state, run_reviews


def response(decision, plan="", reason="Review complete", *, findings=None, finding_updates=None):
    return {"decision": decision, "plan": plan, "reason": reason,
            "findings": findings or [], "finding_updates": finding_updates or []}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.audit = self.root / "audit"
        self.store = RunStore(self.audit)
        self.config = Config(self.repo, "codex-test", "claude-test", skip_git_repo_check=True)
        # Policy parsing/enforcement has its own tests. Keep fake agent tests
        # independent of any host administrator configuration.
        for target in ("duo.adapters.check_claude_managed_files",
                       "duo.policy.check_claude_managed_files", "duo.adapters.verify_version"):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

    def node(self, replies, plan="", **changes):
        if plan:
            (self.repo / "plan.md").write_text(plan)
        config = replace(self.config, **changes)
        file = PlanFile(self.repo)
        adapter = Mock(side_effect=replies)
        node = Reviewer(config, adapter, file, self.store, sleep=lambda _: None)
        return node, initial_state("Task", "Criteria", file.initial, config), adapter

    def run_turns(self, node, state):
        while state["status"] == "running":
            state = node(state)
        return state

    def executable(self, name, body):
        path = self.root / name
        probes = f'''import sys
if '--version' in sys.argv:
    print('test CLI 1.0'); sys.exit(0)
if '--help' in sys.argv:
    print('--sandbox --ephemeral --json --output-schema --ignore-rules --ignore-user-config --strict-config --safe-mode --restricted --setting-sources --settings --strict-mcp-config --no-chrome --disable-slash-commands --tools --allowedTools --output-format stream-json --verbose --json-schema'); sys.exit(0)
if 'features' in sys.argv:
    print({chr(10).join(name + ' stable false' for name in CODEX_DISABLED)!r}); sys.exit(0)
if 'mcp' in sys.argv:
    print('[]'); sys.exit(0)
if 'doctor' in sys.argv:
    print('Managed settings (remote): none configured for this organization'); sys.exit(0)
'''
        path.write_text(f"#!{sys.executable}\n" + probes + body, encoding="utf-8")
        path.chmod(0o755)
        self.config = replace(self.config, codex_bin=str(path), claude_bin=str(path))
        return str(path)


class WorkflowTests(Fixture):
    def test_draft_then_two_explicit_approvals(self):
        node, state, adapter = self.node([
            response("revise", "# Plan\n"), response("approve"), response("approve"),
        ])
        result = self.run_turns(node, state)
        self.assertEqual(result["status"], "agreed")
        self.assertEqual(result["turns"], 3)
        self.assertEqual([c.args[0] for c in adapter.call_args_list], ["codex", "claude", "codex"])
        self.assertEqual((self.repo / "plan.md").read_text(), "# Plan\n")
        self.assertEqual(json.loads((self.store.path / "state.json").read_text())["status"], "agreed")

    def test_revision_invalidates_earlier_approval(self):
        node, state, _ = self.node([
            response("approve"), response("revise", "New\n"), response("approve"), response("approve"),
        ], plan="Old\n")
        state = node(state)
        self.assertEqual(state["approved"], ["codex"])
        state = node(state)
        self.assertEqual(state["approved"], [])
        state = node(state)
        self.assertEqual(state["status"], "running")
        self.assertEqual(node(state)["status"], "agreed")

    def test_existing_plan_and_claude_first(self):
        node, state, adapter = self.node([response("approve"), response("approve")],
                                        plan="Existing", start="claude")
        result = self.run_turns(node, state)
        self.assertEqual(result["turns"], 2)
        self.assertEqual(adapter.call_args_list[0].args[0], "claude")

    def test_blocked_preserves_plan_and_question(self):
        node, state, _ = self.node([response("blocked", reason="Which database?")], plan="Existing")
        result = node(state)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["history"][-1]["reason"], "Which database?")
        self.assertEqual((self.repo / "plan.md").read_text(), "Existing")

    def test_turn_limit_and_agreement_on_last_turn(self):
        node, state, _ = self.node([response("approve")], plan="Existing", max_turns=1)
        self.assertEqual(node(state)["status"], "limit_reached")
        node, state, _ = self.node([response("approve"), response("approve")], plan="Existing", max_turns=2)
        self.assertEqual(self.run_turns(node, state)["status"], "agreed")

    def test_invalid_approval_retried_with_feedback(self):
        node, state, adapter = self.node([response("approve"), response("revise", "Plan")])
        result = node(state)
        self.assertEqual(result["turns"], 1)
        self.assertEqual(result["attempts"], 2)
        self.assertIn("Cannot approve an empty plan", adapter.call_args.args[1])

    def test_exhausted_validation_preserves_approvals_and_file(self):
        node, state, adapter = self.node([response("revise", "Old\r\n")] * 3, plan="Old\n")
        state["approved"] = ["claude"]
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["approved"], ["claude"])
        self.assertEqual(result["turns"], 0)
        self.assertEqual(adapter.call_count, 3)
        self.assertEqual((self.repo / "plan.md").read_text(), "Old\n")

    def test_permanent_failure_is_not_retried(self):
        node, state, adapter = self.node([AgentError("Login required", retryable=False)])
        self.assertEqual(node(state)["status"], "error")
        self.assertEqual(adapter.call_count, 1)

    def test_save_failure_does_not_accept_revision(self):
        node, state, _ = self.node([response("revise", "New")], plan="Old")
        node.on_review = Mock()
        with patch.object(node.plan_file, "write", side_effect=OSError("Disk full")):
            result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["plan"], "Old")
        self.assertEqual(result["turns"], 0)
        node.on_review.assert_not_called()

    def test_review_callback_only_receives_accepted_saved_reviews(self):
        node, state, _ = self.node([
            response("revise", "Old"), response("revise", "New"),
        ], plan="Old")
        calls = []
        def completed(number, turn, before, after):
            self.assertEqual((self.repo / "plan.md").read_text(), after)
            saved = json.loads((self.store.path / "state.json").read_text())
            self.assertEqual(saved["turns"], number)
            calls.append((number, turn["decision"], before, after))
        node.on_review = completed
        result = node(state)
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(calls, [(1, "revise", "Old", "New")])

    def test_external_edit_during_call_stops_approval(self):
        node, state, adapter = self.node([], plan="Old")
        def edit(*args):
            (self.repo / "plan.md").write_text("User edit")
            return response("approve")
        adapter.side_effect = edit
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["approved"], [])
        self.assertEqual((self.repo / "plan.md").read_text(), "User edit")

    def test_expired_deadline_does_not_call_agent(self):
        node, state, adapter = self.node([])
        node.deadline = 0
        self.assertEqual(node(state)["status"], "limit_reached")
        adapter.assert_not_called()

    def test_late_response_not_published(self):
        node, state, adapter = self.node([])
        def late(*args):
            node.deadline = 0
            return response("revise", "Late plan")
        adapter.side_effect = late
        self.assertEqual(node(state)["status"], "limit_reached")
        self.assertFalse((self.repo / "plan.md").exists())

    def test_retry_policy_comes_only_from_the_failure_category(self):
        from duo.models import FAILURE_ATTEMPTS
        for category, limit in FAILURE_ATTEMPTS.items():
            with self.subTest(category=category):
                error = AgentError("x", category=category)
                self.assertEqual((error.attempt_limit, error.retryable), (limit, limit != 1))
        self.assertEqual(AgentError("x").category, "reply")
        self.assertEqual(AgentError("x", retryable=False).category, "permanent")
        with self.assertRaises(TypeError):
            AgentError("x", category="reply", retryable=True)
        with self.assertRaises(ValueError):
            AgentError("x", category="wording")

    def test_unrecognized_cli_output_is_retried_once(self):
        # Plan §6 step 4: a format failure repeats with every attempt, and each
        # attempt is a full model call, so it is retried once, not --max-attempts.
        stream = AgentError("Copilot stream is missing a successful terminal result event",
                            category="stream")
        node, state, adapter = self.node([stream, stream, response("revise", "Plan")],
                                         max_attempts=5)
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertEqual(adapter.call_count, 2)
        self.assertEqual(result["error"], "codex: Copilot stream is missing a successful terminal "
                         "result event (2 attempts failed this way; the installed CLI's output "
                         "format may have changed)")
        events = [json.loads(line) for line in (self.store.path / "events.jsonl").read_text().splitlines()]
        self.assertEqual([e["category"] for e in events if e["event"] == "attempt_failed"],
                         ["stream", "stream"])
        # Other failures between them count separately; one damaged stream recovers.
        reply = AgentError("Agent returned missing or invalid JSON")
        node, state, adapter = self.node([stream, reply, response("revise", "Plan")],
                                         max_attempts=5)
        self.assertEqual(node(state)["turns"], 1)
        self.assertEqual(adapter.call_count, 3)
        # Reply failures keep the full --max-attempts.
        node, state, adapter = self.node([reply] * 5, max_attempts=5)
        self.assertEqual(node(state)["status"], "error")
        self.assertEqual(adapter.call_count, 5)

    def test_retry_after_respected(self):
        node, state, _ = self.node([AgentError("Rate limit", retry_after=12), response("revise", "Plan")])
        node.sleep = Mock()
        self.assertEqual(node(state)["turns"], 1)
        node.sleep.assert_called_once_with(12)

    def test_failure_without_time_to_retry_is_an_error(self):
        # A failing CLI must not be reported as a budget limit.
        node, state, adapter = self.node([])
        def fail(*args):
            node.deadline = 0
            raise AgentError("Agent CLI failed; see the attempt diagnostics")
        adapter.side_effect = fail
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertIn("no time left to retry", result["error"])

    def test_timeout_cut_short_by_deadline_is_limit_reached(self):
        from duo.models import AgentTimeout
        node, state, adapter = self.node([])
        node.clock = Mock(side_effect=[0, 100])  # before the call, then after it
        node.sleep = Mock()
        node.deadline = 30  # less than the per-call timeout, so the call is capped
        adapter.side_effect = AgentTimeout("Agent CLI timed out")
        self.assertEqual(node(state)["status"], "limit_reached")
        self.assertEqual(adapter.call_args.args[2], 30)
        node.sleep.assert_not_called()

    def test_own_timeout_with_deadline_passed_is_an_error(self):
        from duo.models import AgentTimeout
        node, state, adapter = self.node([])
        node.config = replace(node.config, timeout=10)
        node.clock = Mock(side_effect=[0, 100])
        node.sleep = Mock()
        node.deadline = 50  # the call had its full timeout, then the deadline passed
        adapter.side_effect = AgentTimeout("Agent CLI timed out")
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertIn("timed out (no time left to retry)", result["error"])
        node.sleep.assert_not_called()

    def test_excessive_retry_after_ends_run_without_waiting(self):
        node, state, adapter = self.node([AgentError("Rate limited", retry_after=3600)])
        node.sleep = Mock()
        result = node(state)
        self.assertEqual(result["status"], "error")
        self.assertIn("asked to retry after 3600 s", result["error"])
        node.sleep.assert_not_called()
        self.assertEqual(adapter.call_count, 1)

    def test_terminal_state_never_calls_agent(self):
        node, state, adapter = self.node([])
        state["status"] = "blocked"
        self.assertEqual(node(state)["status"], "blocked")
        adapter.assert_not_called()

    def test_review_loop_runs_to_agreement(self):
        node, state, _ = self.node([
            response("revise", "Plan"), response("approve"), response("approve"),
        ])
        result = run_reviews(node, state)
        self.assertEqual(result["status"], "agreed")
        self.assertEqual(result["turns"], 3)

    def test_review_loop_contract(self):
        node, state, _ = self.node([])
        calls = []

        def reviewer(value):
            calls.append(dict(value))
            return {**value, "status": "blocked", "extra": "dropped"}
        reviewer.config = node.config
        original = dict(state)
        # Runs once even when the incoming status is terminal, as the graph did.
        result = run_reviews(reviewer, {**state, "status": "agreed", "unrelated": 1})
        self.assertEqual(len(calls), 1)
        self.assertNotIn("unrelated", calls[0])
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(set(result), set(original))
        self.assertEqual(state, original)

        def endless(value):
            calls.append(None)
            return dict(value)
        endless.config = node.config
        calls.clear()
        with self.assertRaisesRegex(RunError, "did not finish within"):
            run_reviews(endless, state)
        self.assertEqual(len(calls), node.config.max_turns + 5)


class ContractTests(Fixture):
    def test_invalid_payloads(self):
        cases = [None, [], {}, {**response("approve"), "extra": 1},
                 response("unknown"), response("approve", " "),
                 response("blocked", "text"), response("revise", " \n"),
                 response("approve", reason=" "), response("revise", 42)]
        for item in cases:
            with self.subTest(item=item), self.assertRaises(AgentError):
                validate_review(item, "Old")

    def test_new_credentials_are_rejected_without_echoing_them(self):
        secrets = ["AKIA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a1" * 18, "sk-ant-api03-" + "x" * 30,
                   "sk-proj-abc" + "T3BlbkFJ" + "def123", "-----BEGIN OPENSSH PRIVATE KEY-----",
                   "xoxb-" + "1234567890-abc", "AIza" + "B" * 35, "sk_live_" + "c" * 24,
                   "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.c2lnbmF0dXJlMTIzNDU2"]
        for secret in secrets:
            for item in (response("revise", f"Plan\nUse {secret}\n"),
                         response("approve", reason=f"Found {secret} in ~/.aws")):
                with self.subTest(secret=secret, decision=item["decision"]):
                    with self.assertRaises(AgentError) as caught:
                        validate_review(item, "Old")
                    self.assertTrue(caught.exception.retryable)
                    self.assertNotIn(secret, str(caught.exception))

    def test_credentials_already_in_plan_and_ordinary_text_are_allowed(self):
        example = "AKIA" + "IOSFODNN7EXAMPLE"
        plan = f"Document the sample key {example}.\n"
        validate_review(response("revise", plan + "Add rotation.\n"), plan)
        validate_review(response("approve", reason=f"Keeps {example} as a sample"), plan)
        ordinary = "Use sk-learn-compatible-pipeline-steps and task-runner-config-v2.\n"
        validate_review(response("revise", ordinary), "Old")

    def test_marker_token_matches_preserve_original_values_and_boundaries(self):
        marker = "T3Bl" + "bkFJ"
        original = re.compile(r"\bsk-[A-Za-z0-9_-]*" + marker + r"[A-Za-z0-9_-]+")
        pattern = SECRET_PATTERNS["OpenAI API key"]
        for prefix in ("", "word", "_", "é", "-", "sk-", "sk-" * 100):
            for body in ("", marker, marker + "x", "x" + marker + "-",
                         marker + marker, marker + "-sk-" + marker + "x"):
                for suffix in ("", "é", ".sk-" + marker + "x", "\nsk-" + marker + "x"):
                    text = prefix + "sk-" + body + suffix
                    with self.subTest(text=text):
                        expected = [(m.span(), m.group()) for m in original.finditer(text)]
                        self.assertEqual([(m.span(), m.group()) for m in pattern.finditer(text)],
                                         expected)
                        self.assertEqual(new_secret(text, ""),
                                         "OpenAI API key" if expected else None)
                        self.assertIsNone(new_secret(text, "prefix" + text + "suffix"))

    def test_jwt_matches_preserve_original_values_and_boundaries(self):
        from itertools import product

        original = re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
        pattern = SECRET_PATTERNS["JSON Web Token"]
        part = "eyJ" + "a" * 10
        jwt = part + "." + part + "." + "b" * 10
        segments = ("", "a" * 9, "a" * 10, "eyJ", "eyJ" + "a" * 9,
                    part, part + "-eyJ", part + "_eyJ", "eyJ-" * 5)
        bodies = [".".join(parts) for parts in product(segments, repeat=3)]
        bodies += [".".join([part] * count) for count in range(2, 9)]
        bodies += [jwt + separator + jwt for separator in (".", "..", "-", "_", " ", "\n")]
        bodies += [part + ".." + jwt, "eyJshort." + jwt,
                   part + ".eyJshort." + jwt,
                   "eyJ-" * 100, part + "." + "eyJ-" * 100,
                   "eyJ-" * 100 + jwt]
        for prefix, body, suffix in product(
                ("", "word", "_", "é", "-", "word-", "word_", "eyJ-", "before: "),
                bodies, ("", "é", "-tail", "_tail", "." + jwt, "\nafter: " + jwt)):
            text = prefix + body + suffix
            with self.subTest(text=text):
                expected = [(m.span(), m.group()) for m in original.finditer(text)]
                self.assertEqual([(m.span(), m.group()) for m in pattern.finditer(text)],
                                 expected)
                match = pattern.search(text)
                self.assertEqual((match.span(), match.group()) if match else None,
                                 expected[0] if expected else None)
        for text in (jwt, "word-" + jwt, "word_" + jwt, "é" + jwt,
                     jwt + "\r\n" + jwt):
            with self.subTest(text=text):
                self.assertEqual(new_secret(text, ""),
                                 "JSON Web Token" if original.search(text) else None)
                self.assertIsNone(new_secret(text, "prefix" + text + "suffix"))

    def test_distinct_known_credentials_are_substrings_not_reparsed_tokens(self):
        # Prefixes and suffixes overlap in known; its leading word prevents
        # credential regex matches there. All response values still count as known.
        short = "github_pat_" + "a" * 22
        long = short + "_" + short
        other = "ghp_" + "b" * 36
        values = [short, long, short + "_", other, other + "c"]
        text = "\n".join(values + values)
        known = "word" + long + "\nword" + other + "c"
        self.assertIsNone(new_secret(text, known))
        for item in (response("revise", text), response("approve", reason=text)):
            validate_review(item, known)
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(new_secret(text + "\n" + value + "NEW", known), "GitHub token")

    def test_existing_private_key_header_does_not_allow_new_key_material(self):
        for kind in ("PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY",
                     "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY"):
            header, footer = f"-----BEGIN {kind}-----", f"-----END {kind}-----"
            old_key = f"{header}\nU1lOVEhFVElDX09MRF9LRVk=\n{footer}"
            new_key = f"{header}\nU1lOVEhFVElDX05FV19LRVk=\n{footer}"
            for known in (f"Recognize keys by {header}", old_key):
                for candidate in (new_key, new_key.removesuffix(footer),
                                  old_key + "\n" + new_key,
                                  header + "\n" + new_key):
                    for item in (response("revise", candidate),
                                 response("approve", reason=candidate)):
                        with self.subTest(kind=kind, known=known, candidate=candidate,
                                          decision=item["decision"]):
                            with self.assertRaises(AgentError) as caught:
                                validate_review(item, known)
                            self.assertTrue(caught.exception.retryable)
                            self.assertNotIn("U1lOVEhFVElDX05FV19LRVk=", str(caught.exception))

    def test_unchanged_complete_private_key_is_allowed(self):
        key = ("-----BEGIN OPENSSH PRIVATE KEY-----\n"
               "U1lOVEhFVElDX09MRF9LRVk=\n-----END OPENSSH PRIVATE KEY-----")
        plan = f"Existing example:\n{key}\n"
        validate_review(response("revise", plan + "Add rotation.\n"), plan)
        validate_review(response("approve", reason=f"Keeps the existing example:\n{key}"), plan)

    def test_existing_header_examples_allow_unrelated_prose_changes(self):
        header = "-----BEGIN OPENSSH PRIVATE KEY-----"
        for example in (f"Recognize PEM files by `{header}`.\n",
                        f"```\n{header}\n```\n",
                        f"Recognize PEM files by:\n{header}"):
            plan = example + "\nCheck file permissions.\n"
            with self.subTest(example=example):
                validate_review(response("revise", plan + "Add a rotation checklist.\n"), plan)
                validate_review(response("approve", reason=example + "\nThe plan is ready."), plan)

    def test_private_key_matches_do_not_cross_response_fields(self):
        header = "-----BEGIN OPENSSH PRIVATE KEY-----"
        # Each reason would look like an extra base64 line if joined to plan.
        for example in (header, header + "\nU1lOVEhFVElDX09MRF9LRVk="):
            for reason in ("Ready", "U1lOVEhFVElDX05FV19LRVk="):
                with self.subTest(example=example, reason=reason):
                    validate_review(response("revise", "Add a checklist.\n" + example,
                                             reason=reason), example)

    def test_encrypted_pem_metadata_does_not_hide_new_body_material(self):
        prefix = ("-----BEGIN RSA PRIVATE KEY-----\n"
                  "Proc-Type: 4,ENCRYPTED\n"
                  "DEK-Info: AES-256-CBC,0123456789ABCDEF\n\n")
        old = prefix + "U1lOVEhFVElDX09MRF9LRVk=\n-----END RSA PRIVATE KEY-----"
        new = prefix + "U1lOVEhFVElDX05FV19LRVk="
        for newline in ("\n", "\r\n"):
            known = old.replace("\n", newline)
            for candidate in (new, new + "\n-----END RSA PRIVATE KEY-----"):
                candidate = candidate.replace("\n", newline)
                for item in (response("revise", candidate), response("approve", reason=candidate)):
                    with self.subTest(newline=newline, decision=item["decision"], candidate=candidate):
                        with self.assertRaises(AgentError):
                            validate_review(item, known)
            validate_review(response("revise", "Add a checklist.\n" + known), known)

    def test_flattened_or_escaped_key_after_known_header_is_rejected(self):
        header, footer = "-----BEGIN PRIVATE KEY-----", "-----END PRIVATE KEY-----"
        body = "U1lOVEhFVElDX05FV19LRVlfTUFURVJJQUw="
        known = f"Detect keys by the line {header} in files.\n"
        for candidate in (f'"{header}\\n{body}\\n{footer}"', f'"{header}\\\\n{body}"',
                          f'"{header}\\r\\n{body}\\r\\n{footer}"', f"{header} {body} {footer}",
                          f"{header} {body}"):
            for item in (response("revise", known + candidate + "\n"),
                         response("approve", reason=candidate)):
                with self.subTest(candidate=candidate, decision=item["decision"]):
                    with self.assertRaises(AgentError) as caught:
                        validate_review(item, known)
                    self.assertNotIn(body, str(caught.exception))

    def test_unchanged_key_with_different_line_endings_is_allowed(self):
        key = "-----BEGIN PRIVATE KEY-----\nU1lOVEhFVElDX09MRF9LRVk=\n-----END PRIVATE KEY-----"
        plan = f"Example:\n{key}\n"
        validate_review(response("revise", (plan + "Add a step.\n").replace("\n", "\r\n")), plan)
        validate_review(response("approve", reason=f"Keeps\r\n{key}".replace("\n", "\r\n")), plan)

    def test_prose_words_after_known_header_are_not_key_material(self):
        header = "-----BEGIN PRIVATE KEY-----"
        for before, after in ((f"{header}\n\nDONE\n", f"{header}\n\nTODO\n"),
                              (f"Find {header} in files.\n", f"Find {header} in configs.\n")):
            with self.subTest(after=after):
                validate_review(response("revise", after), before)

    def test_complete_private_keys_with_short_body_lines_are_rejected(self):
        body = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo="
        for kind in ("PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY",
                     "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY"):
            header, footer = f"-----BEGIN {kind}-----", f"-----END {kind}-----"
            known = f"Recognize keys by `{header}`.\n"
            for parts in ([body[:2], body[2:]],
                          [body[i:i + 4] for i in range(0, len(body), 4)]):
                for separator in ("\n", "\r\n", "\\n", "\\\\n", "\\r\\n", " "):
                    key = separator.join([header, *parts, footer])
                    for item in (response("revise", key), response("approve", reason=key)):
                        with self.subTest(kind=kind, parts=parts, separator=separator,
                                          decision=item["decision"]):
                            with self.assertRaises(AgentError) as caught:
                                validate_review(item, known)
                            self.assertTrue(caught.exception.retryable)
                            self.assertNotIn(key, str(caught.exception))
                    # The same complete key already in the plan may be retained.
                    validate_review(response("revise", "Add rotation.\n" + key), key)
                    validate_review(response("approve", reason=key), key)

    def test_private_key_scan_is_fast_on_long_whitespace(self):
        import time
        text = "-----BEGIN PRIVATE KEY-----" + " \n" * 50000 + "!" + " " * 50000 + "!"
        started = time.monotonic()
        validate_review(response("revise", text + "x"), text)
        self.assertLess(time.monotonic() - started, 2)

    def measure_credential_scan(self, text, known, expected=None):
        # A subprocess timeout bounds even a hung regex, unlike an assertion
        # made only after new_secret returns. Time scanning separately from startup.
        script = """import json, sys, time
from duo.models import new_secret
text, known = json.load(sys.stdin)
started = time.perf_counter()
result = new_secret(text, known)
print(json.dumps([result, time.perf_counter() - started]))
"""
        completed = subprocess.run([sys.executable, "-c", script],
                                   input=json.dumps([text, known]), text=True,
                                   capture_output=True, timeout=5, check=True)
        result, elapsed = json.loads(completed.stdout)
        self.assertEqual(result, expected)
        self.assertLess(elapsed, 5)
        return elapsed

    def test_credential_scan_is_bounded_on_adversarial_inputs_at_size_limit(self):
        header = "-----BEGIN RSA PRIVATE KEY-----"
        n = MAX_TEXT_BYTES
        repeated = (header + "\n") * (n // (len(header) + 1))
        tokens = ("ghp_" + "a1" * 18 + " ") * (n // 41)
        cases = (
            ("eyJ-" * (n // 4), "", None),
            ("eyJ" + "a" * 10 + "." + ("eyJ-" * (n // 4))[:n - 14], "", None),
            (header + ("\nab" * n)[:n - len(header)], "", "private key"),
            (header + ("\\n" * n)[:n - len(header)], "", "private key"),
            (header + "\n" + "A" * (n - 80) + "\n-----END DSA PRIVATE KEY-----", "", "private key"),
            (repeated, repeated, None),                         # every match already known
            (tokens, tokens, None),
        )
        for text, known, expected in cases:
            self.measure_credential_scan(text, known, expected)

    def test_credential_scan_adversarial_size_doubling(self):
        sizes = [128 * 1024, 256 * 1024, 512 * 1024, MAX_TEXT_BYTES]
        for case in ("sk-prefixes", "jwt-prefixes", "jwt-second-part-prefixes",
                     "duplicate-known-at-end", "distinct-known-at-end"):
            measurements = []
            case_sizes = [12_288, 24_576, 49_152, *sizes] if case == "sk-prefixes" else sizes
            for size in case_sizes:
                if case == "sk-prefixes":
                    text, known = ("sk-" * (size // 3)).ljust(size), ""
                elif case == "jwt-prefixes":
                    text, known = "eyJ-" * (size // 4), ""
                elif case == "jwt-second-part-prefixes":
                    text = "eyJ" + "a" * 10 + "." + ("eyJ-" * (size // 4))[:size - 14]
                    known = ""
                elif case == "duplicate-known-at-end":
                    token = "ghp_" + "a1" * 18
                    text = ((token + " ") * (size // 41)).ljust(size)
                    known = " " * (size - len(token)) + token
                else:
                    # Distinct early branches, shared suffixes, and duplicates;
                    # known occurrences occupy only the second half of the document.
                    values = [f"ghp_{i:08x}" + "a1" * 14 for i in range(size // 82)]
                    text = " ".join(values * 2).ljust(size)
                    known = " ".join(reversed(values)).rjust(size)
                self.assertEqual(len(text.encode()), size)
                self.assertLessEqual(len(known.encode()), size)
                with self.subTest(case=case, size=size):
                    # Extra repetitions reduce additive scheduling noise.
                    measurements.append(min(self.measure_credential_scan(text, known)
                                            for _ in range(5)))
            # Fit log-log growth across all four largest sizes so no single
            # small-size timing serves as the baseline. Linear work has slope
            # 1, quadratic work 2; 1.6 allows moderate cache/allocator effects
            # while remaining below the observed pre-fix slopes of 1.79–1.91.
            log_sizes = [math.log2(size) for size in case_sizes[-4:]]
            log_times = [math.log2(elapsed) for elapsed in measurements[-4:]]
            mean_size = sum(log_sizes) / len(log_sizes)
            mean_time = sum(log_times) / len(log_times)
            slope = (sum((size - mean_size) * (elapsed - mean_time)
                         for size, elapsed in zip(log_sizes, log_times))
                     / sum((size - mean_size) ** 2 for size in log_sizes))
            self.assertLess(slope, 1.6,
                            (case, slope, list(zip(case_sizes, measurements))))
            # An additional pooled check dilutes isolated timing spikes. These
            # pairs are fourfold apart: linear work grows 4x, quadratic 16x.
            # The fitted slope above is the main growth regression detector.
            self.assertLess(sum(measurements[-2:]),
                            sum(measurements[-4:-2]) * 10 + 0.02,
                            (case, list(zip(case_sizes, measurements))))

    def test_whitespace_is_preserved(self):
        text = "  code  \r\nValue\u00a0"
        self.assertEqual(validate_review(response("revise", text), "Old")["plan"],
                         "  code  \nValue\u00a0")

    def test_prompt_is_verbatim_and_collision_checked(self):
        state = initial_state("Task", "Criteria", "<tag> &amp;\ncollision  \n", self.config)
        state["history"] = [{"agent": "claude", "decision": "approve", "reason": "Approved-secret"}]
        with patch("duo.prompts.secrets.token_hex", side_effect=["collision", "new-boundary"]):
            prompt = build_prompt(state)
        self.assertIn("<<<current_plan new-boundary\n" + state["plan"] + "\n>>>current_plan new-boundary", prompt)
        self.assertNotIn("Approved-secret", prompt)

    def test_diff_without_final_newline(self):
        diff = revision_diff("Old", "New", "codex", "Reason")
        self.assertIn("-Old\n\\ No newline at end of file\n+New\n", diff)

    def test_invalid_configuration(self):
        for changes in ({"max_turns": 0}, {"max_attempts": -1}, {"timeout": float("nan")},
                        {"max_seconds": float("inf")}, {"start": "other"}, {"codex_model": ""},
                        {"codex_effort": "typo"}, {"claude_effort": "ultra"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.config, **changes)


class StorageTests(Fixture):
    def test_input_limit_and_symlink_policy(self):
        path = self.root / 'input'
        data = b'x' * MAX_TEXT_BYTES
        path.write_bytes(data)
        self.assertEqual(read_input(path), data)
        link = self.repo / 'plan.md'
        link.symlink_to(path)
        self.assertEqual(read_input(link), data)
        with self.assertRaisesRegex(RunError, 'symbolic link'):
            PlanFile(self.repo)
        path.write_bytes(data + b'x')
        with self.assertRaisesRegex(RunError, 'exceeds the 1024 KiB limit'):
            read_input(path)
        with self.assertRaisesRegex(RunError, 'regular file'):
            read_input(self.repo)

    def test_input_read_stays_bounded_if_file_grows_after_stat(self):
        path = self.root / 'growing'
        path.write_bytes(b'x' * (MAX_TEXT_BYTES * 2))
        real_fdopen = os.fdopen
        reads = []

        @contextmanager
        def capture(*args, **kwargs):
            with real_fdopen(*args, **kwargs) as stream:
                proxy = Mock(wraps=stream)
                reads.append(proxy.read)
                yield proxy

        info = Mock(st_mode=path.stat().st_mode, st_size=0)
        with patch('duo.storage.os.fstat', return_value=info), \
                patch('duo.storage.os.fdopen', side_effect=capture):
            with self.assertRaisesRegex(RunError, 'exceeds the 1024 KiB limit'):
                read_input(path)
        reads[0].assert_called_once_with(MAX_TEXT_BYTES + 1)

    def test_atomic_write_preserves_mode_and_cleans_temporary_files(self):
        path = self.repo / "plan.md"
        path.write_text("Old")
        path.chmod(0o640)
        file = PlanFile(self.repo)
        file.write("New  \n")
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(path.read_text(), "New  \n")
        self.assertEqual(list(self.repo.iterdir()), [path])

    def test_new_plan_follows_umask(self):
        for mask, expected in ((0o022, 0o644), (0o077, 0o600)):
            path = self.repo / "plan.md"
            path.unlink(missing_ok=True)
            previous = os.umask(mask)
            try:
                PlanFile(self.repo).write("New\n")
            finally:
                os.umask(previous)
            with self.subTest(mask=oct(mask)):
                self.assertEqual(path.stat().st_mode & 0o777, expected)

    def test_failed_replace_preserves_original(self):
        path = self.repo / "plan.md"
        path.write_text("Old")
        with patch.object(Path, "replace", side_effect=OSError("No space")), self.assertRaises(OSError):
            atomic_write(path, b"New")
        self.assertEqual(path.read_text(), "Old")
        self.assertEqual(list(self.repo.iterdir()), [path])

    def test_creation_deletion_and_symlink_conflicts(self):
        file = PlanFile(self.repo)
        path = self.repo / "plan.md"
        path.write_text("")
        with self.assertRaises(RunError):
            file.check()
        file = PlanFile(self.repo)
        path.unlink()
        with self.assertRaises(RunError):
            file.check()
        target = self.root / "target"
        target.write_text("Other")
        path.symlink_to(target)
        with self.assertRaises(RunError):
            PlanFile(self.repo)

    def test_lock_excludes_other_run_and_releases(self):
        with run_lock(self.repo):
            with self.assertRaises(RunError):
                with run_lock(self.repo):
                    self.fail("Acquired a lock twice")
        with run_lock(self.repo):
            pass
        # The lock creates nothing in the repository.
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_lock_holds_across_state_directories_and_paths(self):
        alias = self.root / "alias"
        alias.symlink_to(self.repo)
        out = io.StringIO()
        with run_lock(self.repo), redirect_stdout(out):
            # A second run with another state directory, naming the repo via a symlink.
            code = main(["--repo", str(alias), "--state-dir", str(self.root / "other-state"),
                         "--task", "Task", "--codex-model", "c", "--claude-model", "a", "--json"])
        self.assertEqual(code, 1)
        self.assertIn("holds the lock", json.loads(out.getvalue())["message"])


class AdapterTests(Fixture):
    def test_codex_stdin_schema_and_response_file(self):
        binary = self.executable("codex-fake", '''import json, pathlib, sys
assert sys.argv[-1] == '-'
assert not any(arg.startswith('model_reasoning_effort=') for arg in sys.argv)
assert sys.stdin.read() == 'Literal $(touch unwanted) `echo hello`'
assert sys.argv[sys.argv.index('--sandbox') + 1] == 'read-only'
schema = pathlib.Path(sys.argv[sys.argv.index('--output-schema') + 1])
assert json.loads(schema.read_text())['additionalProperties'] is False
output = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])
output.write_text(json.dumps({'decision':'approve','plan':'','reason':'Ready', 'findings': [], 'finding_updates': []}))
print('Activity that is not JSON')
''')
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        value = adapter("codex", 'Literal $(touch unwanted) `echo hello`', 5)
        self.assertEqual(value["decision"], "approve")
        self.assertFalse((self.repo / "unwanted").exists())

    def test_claude_success_envelope(self):
        binary = self.executable("claude-fake", '''import json, sys
assert '--strict-mcp-config' in sys.argv
assert '--effort' not in sys.argv
assert sys.argv[sys.argv.index('--tools') + 1] == 'Read,Glob,Grep'
assert json.loads(sys.argv[sys.argv.index('--json-schema') + 1])['type'] == 'object'
sys.stdin.read()
print(json.dumps({'type':'result','is_error':False,'subtype':'success','structured_output':{'decision':'approve','plan':'','reason':'Ready', 'findings': [], 'finding_updates': []}}))
''')
        adapter = CLIAdapter(replace(self.config, claude_bin=binary), self.store)
        self.assertEqual(adapter("claude", "Review", 5)["reason"], "Ready")

    def test_claude_error_metadata_even_with_zero_exit(self):
        binary = self.executable("claude-error", "print('{\"type\": \"result\", \"is_error\": true, \"subtype\": \"error_max_turns\"}')\n")
        adapter = CLIAdapter(replace(self.config, claude_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("claude", "Review", 5)
        self.assertFalse(caught.exception.retryable)

    def test_missing_and_malformed_output(self):
        binary = self.executable("missing", "print('not json')\n")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary, claude_bin=binary), self.store)
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent), self.assertRaises(AgentError):
                adapter(agent, "Review", 5)

    def test_failure_is_sanitized(self):
        binary = self.executable("failure", "import sys\nprint('invalid api key SECRET', file=sys.stderr)\nsys.exit(1)\n")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("codex", "Review", 5)
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertFalse(caught.exception.retryable)

    def test_failure_classification_uses_stderr_tail_not_model_output(self):
        # Codex stdout is the model's message; an error after a long transcript is still found.
        binary = self.executable("late-failure", "import sys\n"
                                 "print('Plan: return 401 unauthorized when not logged in')\n"
                                 "print('x' * 100000, file=sys.stderr)\n"
                                 "print('Error: invalid api key', file=sys.stderr)\nsys.exit(1)\n")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("codex", "Review", 5)
        self.assertEqual(str(caught.exception), "Agent authentication is invalid")
        binary = self.executable("model-text", "print('return 401 unauthorized when not logged in')\n"
                                 "raise SystemExit(1)\n")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("codex", "Review", 5)
        self.assertTrue(caught.exception.retryable)

    def test_codex_failures_classified_from_json_error_events(self):
        events = [{"type": "item.completed", "item": {"type": "agent_message",
                   "text": "Return 401 unauthorized when not logged in"}},
                  {"type": "error", "message": "Reconnecting... 1/5 (stream disconnected)"},
                  {"type": "turn.failed", "error": {"message": "stream disconnected"}}]
        cases = [(events, True),
                 (events[:2] + [{"type": "turn.failed", "error": {
                     "message": "unexpected status 401 Unauthorized: Missing bearer"}}], False)]
        for stream, retryable in cases:
            body = ("import json, sys\n"
                    f"assert '--json' in sys.argv\n"
                    f"for event in {stream!r}:\n    print(json.dumps(event))\n"
                    "raise SystemExit(1)\n")
            binary = self.executable("codex-events", body)
            adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
            with self.subTest(retryable=retryable), self.assertRaises(AgentError) as caught:
                adapter("codex", "Review", 5)
            self.assertEqual(caught.exception.retryable, retryable)

    def test_unrecognized_claude_model_is_permanent_and_named(self):
        # Shape of Claude Code 2.1.296 output for --model opus-5-5.
        binary = self.executable("claude-model", "import json, sys\n"
                                 "print('[claude-code:unrecognized_model] {\"model\":\"opus-5-5\"}', file=sys.stderr)\n"
                                 "print(json.dumps({'type':'result','is_error': True, 'subtype': 'success', "
                                 "'api_error_status': 404, 'result': \"There's an issue with the "
                                 "selected model (opus-5-5). It may not exist or you may not have access to it.\"}))\n"
                                 "raise SystemExit(1)\n")
        adapter = CLIAdapter(replace(self.config, claude_bin=binary, claude_model="opus-5-5"), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("claude", "Review", 5)
        self.assertFalse(caught.exception.retryable)
        self.assertEqual(str(caught.exception),
                         "Requested model is unavailable in the selected CLI: opus-5-5")

    def test_claude_nonzero_exit_classified_from_error_metadata(self):
        binary = self.executable("claude-auth", "import json\n"
                                 "print(json.dumps({'type':'result','is_error': True, 'subtype': 'success', "
                                 "'result': 'Invalid API key · Please run /login'}))\n"
                                 "raise SystemExit(1)\n")
        adapter = CLIAdapter(replace(self.config, claude_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("claude", "Review", 5)
        self.assertFalse(caught.exception.retryable)

    def test_timeout(self):
        binary = self.executable("slow", "import time\ntime.sleep(30)\n")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        with self.assertRaisesRegex(AgentError, "timed out"):
            adapter("codex", "Review", 0.1)

    def test_structured_claude_fields_decide_before_wording(self):
        cases = [
            ({"subtype": "error_max_turns", "is_error": True}, "limit"),
            ({"subtype": "error_max_budget_usd", "is_error": True}, "limit"),
            ({"subtype": "success", "is_error": True, "api_error_status": 401}, "authentication"),
            ({"subtype": "success", "is_error": True, "api_error_status": 403}, "authentication"),
            ({"subtype": "success", "is_error": True, "api_error_status": 404}, "model"),
            ({"subtype": "success", "is_error": True, "api_error_status": 400}, "request"),
            ({"subtype": "success", "is_error": True, "api_error_status": 413}, "request"),
            ({"subtype": "success", "is_error": True, "api_error_status": 429}, "transient"),
            # A 429 for missing usage credits cannot clear on retry.
            ({"subtype": "success", "is_error": True, "api_error_status": 429,
              "api_error_code": "credits_required"}, "model"),
            ({"subtype": "success", "is_error": True, "api_error_status": 429,
              "api_error": "model_requires_usage_credits"}, "model"),
            ({"subtype": "success", "is_error": True, "api_error_status": 500}, "transient"),
            ({"subtype": "success", "is_error": True, "api_error_status": 529}, "transient"),
        ]
        for envelope, category in cases:
            with self.subTest(envelope=envelope):
                # Wording that would say otherwise does not override the field.
                error = classify_failure("unauthorized; unknown option; retry after 7s",
                                         "m", structured=claude_failure(envelope))
                self.assertEqual(error.category, category)
                self.assertNotIn("unauthorized", str(error))
                self.assertEqual(error.retry_after, 7 if category == "transient" else None)
        # Fields that do not decide leave the wording fallback in place.
        for envelope in (None, [], {}, {"subtype": "success", "is_error": False,
                                        "api_error_status": 401},
                         {"is_error": True, "api_error_status": True},
                         {"is_error": True, "api_error_status": "401"},
                         {"is_error": True, "api_error_status": 302},
                         {"subtype": ["error_max_turns"], "is_error": True}):
            with self.subTest(envelope=envelope):
                self.assertIsNone(claude_failure(envelope))
        self.assertEqual(classify_failure("Error: invalid api key").category, "authentication")
        self.assertEqual(classify_failure("Server error").category, "transient")
        self.assertIsNone(classify_failure("unknown option --x; retry in 5s").retry_after)

    def test_codex_usage_error_is_permanent_whatever_its_wording(self):
        # codex-cli 0.172.0 rejects an unknown argument with exit 2 and no events.
        for body, category in (
                ("import sys\nprint('error: argument rejected', file=sys.stderr)\nsys.exit(2)\n",
                 "option"),
                # Events mean Codex started the turn; exit 2 alone is not a usage error.
                ("import sys\nprint('{\"type\": \"thread.started\"}')\nsys.exit(2)\n",
                 "transient"),
                ("import sys\nprint('error: argument rejected', file=sys.stderr)\nsys.exit(1)\n",
                 "transient")):
            binary = self.executable("codex-usage", body)
            adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
            with self.subTest(body=body), self.assertRaises(AgentError) as caught:
                adapter("codex", "Review", 5)
            self.assertEqual(caught.exception.category, category)

    def codex_with_events(self, events, ending):
        """A fake Codex that writes a valid reply, prints events, then runs ending."""
        return self.executable("codex-events", f"""import json, pathlib, sys, time
sys.stdin.read()
pathlib.Path(sys.argv[sys.argv.index('-o') + 1]).write_text(json.dumps({response("revise", "Plan")!r}))
for event in {events!r}:
    print(event if isinstance(event, str) else json.dumps(event), flush=True)
{ending}
""")

    def test_codex_subagent_activity_stops_the_run(self):
        # Item types recorded with codex-cli 0.162.1 (only the wait is logged)
        # and 0.180.0 (the spawn and the subagent's completion too).
        wait = {"type": "item.completed", "item": {"id": "item_0", "type": "collab_tool_call",
                                                   "tool": "wait", "status": "completed"}}
        activity = {"type": "item.started", "item": {"id": "item_2", "type": "sub_agent_activity",
                                                     "kind": "completed"}}
        filler = {"type": "item.completed", "item": {"type": "agent_message", "text": "x" * 200_000}}
        for events, ending, timeout in (
                ([wait], "", 5), ([activity], "", 5),
                # Early activity counts however much output follows it.
                ([wait, filler, filler], "", 5),
                (["{damaged", wait], "", 5),
                # Neither a failure nor a timeout may hide it behind a retry.
                ([wait], "print('Server error', file=sys.stderr); sys.exit(1)", 5),
                ([wait], "time.sleep(30)", 1)):
            binary = self.codex_with_events(events, ending)
            adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
            with self.subTest(events=str(events)[:80], ending=ending), \
                    self.assertRaisesRegex(AgentError, "subagents") as caught:
                adapter("codex", "Review", timeout)
            self.assertEqual(caught.exception.category, "configuration")
            self.assertFalse(caught.exception.retryable)

    def test_refused_or_quoted_subagent_calls_do_not_stop_the_run(self):
        # codex-cli 0.178+ logs a call to a tool it does not offer as a plain tool_call.
        refused = {"type": "item.completed", "item": {"id": "item_0", "type": "tool_call",
                                                      "tool": "collaborationspawn_agent"}}
        quoted = {"type": "item.completed", "item": {
            "type": "agent_message", "text": '{"item": {"type": "collab_tool_call"}}'}}
        odd = [["collab_tool_call"], {"item": "collab_tool_call"}, {"item": {"type": ["collab_tool_call"]}}]
        binary = self.codex_with_events([refused, quoted, *odd, "collab_tool_call"], "")
        adapter = CLIAdapter(replace(self.config, codex_bin=binary), self.store)
        self.assertEqual(adapter("codex", "Review", 5)["decision"], "revise")

    def test_claude_failure_without_a_valid_stream_uses_its_last_result(self):
        # A damaged earlier event invalidates the stream; the result's fields still decide.
        binary = self.executable("claude-damaged", "import json\n"
                                 "print('{\"type\": \"assistant\", \"message\":')\n"
                                 "print(json.dumps({'type':'result','is_error': True, 'subtype': 'success', "
                                 "'api_error_status': 401, 'result': 'retry in 5s'}))\n"
                                 "raise SystemExit(1)\n")
        adapter = CLIAdapter(replace(self.config, claude_bin=binary), self.store)
        with self.assertRaises(AgentError) as caught:
            adapter("claude", "Review", 5)
        self.assertEqual(caught.exception.category, "authentication")

    def test_rate_limit_delay(self):
        self.assertEqual(classify_failure("Rate limited. Retry-after: 20").retry_after, 20)
        for text, seconds in (("retry in 500ms", 0.5), ("Please try again in 20s.", 20),
                              ("retry after 2 minutes", 120), ("retry in 1.5 min", 90),
                              ("try again in 1h", 3600), ("retry after 250 milliseconds", 0.25)):
            with self.subTest(text=text):
                self.assertAlmostEqual(classify_failure(text).retry_after, seconds)
        self.assertIsNone(classify_failure("Server error").retry_after)

    def test_adapter_and_reviewer_full_cycle(self):
        binary = self.executable("agent", '''import json, pathlib, sys
prompt = sys.stdin.read()
if '(No plan exists yet.' in prompt:
    result = {'decision':'revise','plan':'# Draft\\n','reason':'Initial draft', 'findings': [], 'finding_updates': []}
else:
    result = {'decision':'approve','plan':'','reason':'Ready', 'findings': [], 'finding_updates': []}
if '-o' in sys.argv:
    pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text(json.dumps(result))
else:
    print(json.dumps({'type':'result','is_error':False,'subtype':'success','structured_output':result}))
''')
        config = replace(self.config, codex_bin=binary, claude_bin=binary)
        file = PlanFile(self.repo)
        node = Reviewer(config, CLIAdapter(config, self.store), file, self.store)
        result = self.run_turns(node, initial_state("Task", "Criteria", "", config))
        self.assertEqual(result["status"], "agreed")
        self.assertEqual(result["attempts"], 3)
        self.assertEqual((self.repo / "plan.md").read_text(), "# Draft\n")


class CLITests(Fixture):
    def arguments(self):
        return ["--repo", str(self.repo), "--state-dir", str(self.audit),
                "--task", "Task", "--codex-model", "c", "--claude-model", "a", "--json"]

    def test_empty_task_fails_before_agent_or_audit_creation(self):
        args = self.arguments()
        args[args.index("--task") + 1] = " "
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(args), 1)
        self.assertEqual(json.loads(out.getvalue())["status"], "error")

    def test_plan_file_cannot_be_the_task_or_criteria(self):
        plan = self.repo / "plan.md"
        plan.write_text("# Plan\n")
        (self.root / "link.md").symlink_to(plan)
        runs = set((self.audit / "runs").iterdir())
        for option in ("--task-file", "--criteria-file"):
            for path in (plan, self.root / "link.md", Path(os.path.relpath(plan))):
                args = self.arguments()
                if option == "--task-file":
                    index = args.index("--task")
                    args[index:index + 2] = [option, str(path)]
                else:
                    args += [option, str(path)]
                out = io.StringIO()
                with self.subTest(option=option, path=path), redirect_stdout(out):
                    self.assertEqual(main(args), 1)
                    summary = json.loads(out.getvalue())
                    self.assertIn(f"{option} must not be the plan under review", summary["message"])
        # Rejected before any audit run is created.
        self.assertEqual(set((self.audit / "runs").iterdir()), runs)

    def test_state_directory_inside_repo_rejected(self):
        args = self.arguments()
        args[args.index("--state-dir") + 1] = str(self.repo / "audit")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(args), 1)
        self.assertFalse((self.repo / "audit").exists())

    def test_machine_readable_outcomes_and_exit_codes(self):
        for status, code in (("agreed", 0), ("blocked", 3), ("limit_reached", 4), ("error", 1)):
            with self.subTest(status=status):
                result = initial_state("Task", "", "", self.config)
                result.update(status=status, plan="Draft", turns=2, attempts=2,
                              approved=["codex", "claude"] if status == "agreed" else [],
                              history=[{"agent": role, "decision": "approve" if status == "agreed" else "blocked",
                                        "reason": "Explanation", "plan_hash": content_hash("Draft"),
                                        "timestamp": "2026-11-23T00:00:00+00:00"}
                                       for role in ("codex", "claude")],
                              error="" if status != "error" else "Failed")
                out = io.StringIO()
                with patch("duo.cli.run_reviews", return_value=result), \
                     patch.object(CLIAdapter, "preflight", return_value={}), redirect_stdout(out):
                    self.assertEqual(main(self.arguments()), code)
                self.assertEqual(json.loads(out.getvalue())["status"], status)

    def test_keyboard_interrupt_returns_130(self):
        out = io.StringIO()
        with patch("duo.cli.run_reviews", side_effect=KeyboardInterrupt), \
             patch.object(CLIAdapter, "preflight", return_value={}), redirect_stdout(out):
            self.assertEqual(main(self.arguments()), 130)
        self.assertIn("Interrupted", json.loads(out.getvalue())["message"])

    def test_sigterm_stops_reviewer_and_returns_143(self):
        import signal, time
        marker = self.root / "reviewer.pid"
        binary = self.executable("slow-agent", f"""import os, pathlib, sys, time
sys.stdin.read()
pathlib.Path({str(marker)!r}).write_text(str(os.getpid()))
time.sleep(60)
""")
        # Same isolation from host policy as the in-process fixture.
        driver = ("import sys\nfrom unittest.mock import patch\nfrom duo.cli import main\n"
                  "with patch('duo.adapters.verify_version'), patch('duo.adapters.check_claude_managed_files'), "
                  "patch('duo.policy.check_claude_managed_files'):\n    sys.exit(main(sys.argv[1:]))\n")
        process = subprocess.Popen(
            [sys.executable, "-c", driver, *self.arguments(), "--skip-git-repo-check",
             "--codex-bin", binary, "--claude-bin", binary],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(200):
                if marker.exists() and marker.read_text():
                    break
                if process.poll() is not None:
                    self.fail(f"Duo exited early: {process.communicate()}")
                time.sleep(0.05)
            else:
                self.fail("Reviewer CLI never started")
            reviewer = int(marker.read_text())
            process.send_signal(signal.SIGTERM)
            stdout, _ = process.communicate(timeout=20)
        finally:
            if process.poll() is None:
                process.kill()
        self.assertEqual(process.returncode, 143)
        self.assertIn("Terminated by SIGTERM", json.loads(stdout)["message"])
        with self.assertRaises(ProcessLookupError):
            os.kill(reviewer, 0)

    def test_sighup_ignored_by_nohup_stays_ignored(self):
        import signal
        seen = []

        def record(argv):
            seen.append(signal.getsignal(signal.SIGHUP))
            return 0
        before = signal.getsignal(signal.SIGHUP)
        self.addCleanup(signal.signal, signal.SIGHUP, before)
        with patch("duo.cli.run", side_effect=record):
            for handler in (signal.SIG_IGN, signal.SIG_DFL):
                signal.signal(signal.SIGHUP, handler)
                self.assertEqual(main([]), 0)
                self.assertEqual(signal.getsignal(signal.SIGHUP), handler)
        self.assertEqual(seen[0], signal.SIG_IGN)
        self.assertTrue(callable(seen[1]))

    def test_unreadable_reply_text_is_retried(self):
        from duo.adapters import parse_json
        surrogate = json.dumps(response("revise", "cut off \ud83d"))
        good = json.dumps(response("revise", "# Plan\n"))
        approve = json.dumps(response("approve"))
        for bad in (surrogate, "[" * 200000):
            with self.subTest(bad=bad[:20]):
                replies = iter([bad, good, approve, approve])
                (self.repo / "plan.md").unlink(missing_ok=True)
                with patch.object(CLIAdapter, "preflight", return_value={}), patch("duo.workflow.time.sleep"), \
                        patch.object(CLIAdapter, "__call__", side_effect=lambda *a: validate_payload(
                            parse_json(next(replies)))), \
                        redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
                    code = main(self.arguments())
                summary = json.loads(out.getvalue())
                self.assertEqual((code, summary["turns"], summary["attempts"]), (0, 3, 4), summary)

    def test_signal_handlers_are_restored(self):
        import signal
        before = signal.getsignal(signal.SIGTERM)
        with patch("duo.cli.run_reviews", side_effect=KeyboardInterrupt), \
             patch.object(CLIAdapter, "preflight", return_value={}), redirect_stdout(io.StringIO()):
            main(self.arguments())
        self.assertIs(signal.getsignal(signal.SIGTERM), before)

    def test_effort_options_reach_agents_and_audit(self):
        binary = self.executable("effort-agent", '''import json, pathlib, sys
if '--version' in sys.argv:
    print('test CLI 1.0')
    sys.exit(0)
sys.stdin.read()
result = {'decision': 'approve', 'plan': '', 'reason': 'Ready', 'findings': [], 'finding_updates': []}
if 'exec' in sys.argv:
    assert sys.argv[sys.argv.index('-c') + 1] == 'model_reasoning_effort="xhigh"'
    pathlib.Path(sys.argv[sys.argv.index('-o') + 1]).write_text(json.dumps(result))
else:
    assert sys.argv[sys.argv.index('--effort') + 1] == 'high'
    print(json.dumps({'type':'result','is_error': False, 'subtype': 'success', 'structured_output': result}))
''')
        (self.repo / "plan.md").write_text("Existing plan")
        output = io.StringIO()
        args = self.arguments() + [
            "--codex-bin", binary, "--claude-bin", binary, "--skip-git-repo-check",
            "--codex-effort", "xhigh", "--claude-effort", "high",
        ]
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 0)
        summary = json.loads(output.getvalue())
        self.assertEqual(summary["status"], "agreed")
        self.assertEqual(summary["attempts"], 2)
        manifest = json.loads((Path(summary["run_dir"]) / "manifest.json").read_text())
        self.assertEqual(manifest["config"]["codex_effort"], "xhigh")
        self.assertEqual(manifest["config"]["claude_effort"], "high")

    def test_invalid_effort_is_rejected_before_running(self):
        for flag in ("--codex-effort", "--claude-effort"):
            with self.subTest(flag=flag), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(self.arguments() + [flag, "typo"])
                self.assertEqual(caught.exception.code, 2)

    def test_conversation_is_opt_in_and_keeps_json_clean(self):
        for enabled in (False, True):
            with self.subTest(show_conversation=enabled):
                (self.repo / "plan.md").unlink(missing_ok=True)
                output, conversation = io.StringIO(), io.StringIO()
                replies = [
                    response("revise", "# Plan\nOriginal step\n", "Draft explanation"),
                    response("revise", "# Plan\nBetter step\n", "Revision explanation"),
                    response("approve", reason="Codex approval explanation"),
                    response("approve", reason="Claude approval explanation"),
                ]
                calls = []
                def respond(*args):
                    # Completed reviews are visible before the next invocation.
                    if enabled and calls:
                        self.assertIn(replies[len(calls) - 1]["reason"], conversation.getvalue())
                    reply = replies[len(calls)]
                    calls.append(args)
                    return reply
                args = self.arguments() + (["--show-conversation"] if enabled else [])
                with patch.object(CLIAdapter, "preflight", return_value={}), \
                     patch.object(CLIAdapter, "__call__", side_effect=respond), \
                     redirect_stdout(output), redirect_stderr(conversation):
                    self.assertEqual(main(args), 0)
                summary = json.loads(output.getvalue())
                self.assertEqual(summary["status"], "agreed")
                self.assertEqual(summary["turns"], 4)
                transcript = conversation.getvalue()
                if enabled:
                    for n, (agent, decision) in enumerate(
                        (("codex", "revise"), ("claude", "revise"),
                         ("codex", "approve"), ("claude", "approve")), 1
                    ):
                        self.assertIn(f"--- Turn {n}: {agent} [{decision}] ---", transcript)
                    for reply in replies:
                        self.assertEqual(transcript.count(reply["reason"]), 1)
                    self.assertIn("Initial plan:\n# Plan\nOriginal step\n", transcript)
                    self.assertIn("-Original step\n+Better step\n", transcript)
                    self.assertEqual(transcript.count("Plan diff:"), 1)
                else:
                    self.assertNotIn("--- Turn", transcript)
                    self.assertNotIn("Initial plan:", transcript)
                    self.assertNotIn("Plan diff:", transcript)
                    for reply in replies:
                        self.assertNotIn(reply["reason"], transcript)

    def test_conversation_displays_blocked_question(self):
        (self.repo / "plan.md").write_text("Existing plan")
        output, conversation = io.StringIO(), io.StringIO()
        with patch.object(CLIAdapter, "preflight", return_value={}), \
             patch.object(CLIAdapter, "__call__", return_value=response("blocked", reason="Which database?")), \
             redirect_stdout(output), redirect_stderr(conversation):
            self.assertEqual(main(self.arguments() + ["--show-conversation"]), 3)
        self.assertEqual(json.loads(output.getvalue())["status"], "blocked")
        self.assertIn("--- Turn 1: codex [blocked] ---\nWhich database?", conversation.getvalue())
        self.assertNotIn("Plan diff:", conversation.getvalue())

    def test_conversation_shows_existing_plan_revision_without_final_newline(self):
        (self.repo / "plan.md").write_text("Old")
        output, conversation = io.StringIO(), io.StringIO()
        with patch.object(CLIAdapter, "preflight", return_value={}), \
             patch.object(CLIAdapter, "__call__", return_value=response("revise", "New", "Fix omission")), \
             redirect_stdout(output), redirect_stderr(conversation):
            self.assertEqual(main(self.arguments() + ["--show-conversation", "--max-turns", "1"]), 4)
        self.assertEqual(json.loads(output.getvalue())["status"], "limit_reached")
        self.assertNotIn("Initial plan:", conversation.getvalue())
        self.assertIn("-Old\n\\ No newline at end of file\n+New\n", conversation.getvalue())


if __name__ == "__main__":
    unittest.main()
