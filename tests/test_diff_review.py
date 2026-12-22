"""Diff review mode: capture of one fixed Git change, refusals, verdict 1.3 and its gate."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from test_duo import Fixture, response

from duo import diffs
from duo.adapters import CLIAdapter
from duo.checkpoints import config_from, config_payload
from duo.cli import main
from duo.diffs import Change, capture_change, check_repository, recapture
from duo.models import AgentError, Config, RunError, diff_assessment
from duo.report import render_report
from duo.verdicts import validate_verdict
from duo.workflow import Reviewer

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "examples" / "check_verdict.py"
ACCEPT = "Assessment: accept\n\n# Diff review\n\nThe change adds subtract with a test.\n"
REJECT = "Assessment: changes requested\n\n# Diff review\n\nsubtract has no test.\n"


def load_gate():
    spec = importlib.util.spec_from_file_location("check_verdict", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DiffReviewTests(Fixture):
    def setUp(self):
        super().setUp()
        self.repo = self.repo.resolve()
        self.git("init", "-q")
        (self.repo / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        self.commit("base")
        self.base = self.rev("HEAD")
        (self.repo / "calc.py").write_text(
            "def add(a, b):\n    return a + b\n\n\ndef subtract(a, b):\n    return a - b\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_calc.py").write_text(
            "from calc import subtract\n\n\ndef test_subtract():\n    assert subtract(3, 1) == 2\n")
        self.commit("add subtract")
        self.head = self.rev("HEAD")
        self.document = self.repo / "diff-review.md"

    def git(self, *args, check=True):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True,
                              env=env, check=check).stdout

    def commit(self, message, *paths):
        self.git("add", *(paths or ("-A",)))
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-qm", message)

    def rev(self, name):
        return self.git("rev-parse", name).decode().strip()

    def run_main(self, *extra, replies=None, side_effect=None):
        replies = replies or [response("revise", ACCEPT), response("approve"), response("approve")]
        output = io.StringIO()
        with patch.object(CLIAdapter, "preflight", return_value={}), \
                patch.object(CLIAdapter, "__call__", side_effect=side_effect or replies) as agent, \
                redirect_stdout(output), redirect_stderr(io.StringIO()):
            code = main(["--repo", str(self.repo), "--state-dir", str(self.audit), "--task", "Review it",
                         "--codex-model", "c", "--claude-model", "a", "--json", *extra])
        return code, json.loads(output.getvalue()), [call.args[1] for call in agent.call_args_list]

    def gate(self, run_dir, *args):
        return subprocess.run([sys.executable, str(GATE), "--verdict", str(run_dir / "verdict.json"),
                               "--document", str(self.document), *args], capture_output=True, text=True)

    # Capture

    def test_capture_records_the_exact_diff_and_file_list(self):
        change = capture_change(self.repo, self.base, "HEAD", self.document)
        expected = self.git(*diffs.DIFF_ARGS, self.base, self.head)
        self.assertEqual((change.base, change.head), (self.base, self.head))
        self.assertEqual(change.data, expected)
        self.assertIn("+def subtract(a, b):", change.text)
        self.assertEqual([item["path"] for item in change.files], ["calc.py", "tests/test_calc.py"])
        self.assertEqual([item["status"] for item in change.files], ["M", "A"])
        record = change.record()
        self.assertEqual(record["kind"], "git-diff")
        self.assertEqual(record["files"], 2)
        self.assertEqual(record["diff_bytes"], len(expected))

    def test_git_configuration_does_not_change_the_diff(self):
        before = capture_change(self.repo, self.base, self.head, self.document).sha256
        (self.repo / "order").write_text("tests/*\n")
        self.git("add", "order")  # untracked files must not matter; keep the tree clean
        self.git("rm", "-q", "--cached", "order")
        for key, value in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                           ("color.ui", "always"), ("diff.renames", "copies"),
                           ("diff.orderFile", str(self.repo / "order")), ("diff.algorithm", "patience"),
                           ("diff.context", "10"), ("core.quotePath", "true")):
            self.git("config", key, value)
        self.assertEqual(capture_change(self.repo, self.base, self.head, self.document).sha256, before)

    def test_unsupported_or_inconsistent_changes_are_refused_before_any_call(self):
        cases = []
        cases.append(("empty", lambda: None, self.head, "HEAD", "is empty"))
        cases.append(("bad revision", lambda: None, "no-such-ref", "HEAD", "is not a commit"))
        cases.append(("option", lambda: None, "--output=x", "HEAD", "must name a commit"))
        cases.append(("head not checked out", lambda: None, self.base, self.base, "is not the reviewed head"))

        def dirty():
            (self.repo / "calc.py").write_text("changed\n")
        cases.append(("dirty", dirty, self.base, "HEAD", "Tracked files differ"))
        for name, prepare, base, head, message in cases:
            with self.subTest(case=name):
                prepare()
                with self.assertRaisesRegex(RunError, message):
                    capture_change(self.repo, base, head, self.document)
                self.git("checkout", "-q", "--", ".")

    def test_binary_submodule_non_utf8_and_credentials_are_refused(self):
        def binary():
            (self.repo / "blob.bin").write_bytes(b"\0\1\2")
            self.git("add", "blob.bin")

        def submodule():
            nested = self.repo / "vendor" / "lib"
            nested.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "lib"]):
                subprocess.run(["git", "-C", str(nested), "-c", "user.name=t", "-c",
                                "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                               env=env, check=True, capture_output=True)
            self.git("add", "vendor/lib")  # a gitlink: the nested repository's commit

        def latin1():
            (self.repo / "names.txt").write_bytes("caf\xe9\n".encode("latin-1"))
            self.git("add", "names.txt")

        def credential():
            (self.repo / "config.py").write_text("TOKEN = '" + "ghp_" + "a1" * 18 + "'\n")
            self.git("add", "config.py")
        for name, make, message in (("binary", binary, "binary changes"),
                                    ("submodule", submodule, "submodule changes"),
                                    ("non-UTF-8", latin1, "not valid UTF-8"),
                                    ("credential", credential, "recognized credential")):
            with self.subTest(case=name):
                make()
                self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "-qm", name)
                with self.assertRaisesRegex(RunError, message):
                    capture_change(self.repo, self.head, "HEAD", self.document)
                self.git("reset", "-q", "--hard", self.head)

    def test_binary_placeholder_in_the_diff_is_refused_without_numstat(self):
        (self.repo / "blob.bin").write_bytes(b"\0\1\2")
        self.commit("binary", "blob.bin")
        with patch("duo.diffs.binary_paths", return_value=[]), \
                self.assertRaisesRegex(RunError, "binary changes"):
            capture_change(self.repo, self.head, "HEAD", self.document)

    def test_ignored_submodule_change_is_refused(self):
        # diff-tree itself honors "ignore = all" and would omit the change.
        nested = self.repo / "lib"
        nested.mkdir()

        def lib(*args):
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            subprocess.run(["git", "-C", str(nested), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *args], env=env, check=True, capture_output=True)
        lib("init", "-q")
        lib("commit", "-q", "--allow-empty", "-m", "one")
        (self.repo / ".gitmodules").write_text(
            '[submodule "lib"]\n\tpath = lib\n\turl = ./lib\n\tignore = all\n')
        self.commit("add submodule", "lib", ".gitmodules")
        base = self.rev("HEAD")
        lib("commit", "-q", "--allow-empty", "-m", "two")
        (self.repo / "calc.py").write_text("x = 1\n")
        # Newer git needs --force to stage an ignored submodule.
        self.commit("move submodule and edit", "--force", "lib", "calc.py")
        with self.assertRaisesRegex(RunError, "submodule changes: lib"):
            capture_change(self.repo, base, "HEAD", self.document)
        # The gate's own file list sees it too, so its hashes cannot match a diff without it.
        gate = load_gate()
        self.assertIn(b"\0lib\0", gate.git(self.repo, *gate.FILES_ARGS, base, "HEAD"))

    def test_base_must_be_an_ancestor_of_the_head(self):
        self.git("checkout", "-q", "-b", "trunk", self.base)
        (self.repo / "fix.py").write_text("fixed = True\n")
        self.commit("fix on trunk only", "fix.py")
        self.git("checkout", "-q", self.head)
        with self.assertRaisesRegex(RunError, f"not an ancestor of the head.*--base {self.base}$"):
            capture_change(self.repo, "trunk", "HEAD", self.document)
        change = capture_change(self.repo, self.base, "HEAD", self.document)
        self.assertEqual([item["path"] for item in change.files], ["calc.py", "tests/test_calc.py"])
        self.git("checkout", "-q", "--orphan", "unrelated")
        self.commit("unrelated")
        with self.assertRaisesRegex(RunError, "no common ancestor"):
            capture_change(self.repo, self.base, "HEAD", self.document)

    def test_repository_must_be_the_top_level(self):
        with self.assertRaisesRegex(RunError, "top level"):
            capture_change(self.repo / "tests", self.base, "HEAD", self.document)

    def test_own_document_may_differ_but_nothing_else(self):
        self.document.write_text("draft\n")
        self.git("add", "diff-review.md")
        self.commit("tracked review")
        self.document.write_text("edited by Duo\n")
        check_repository(self.repo, self.rev("HEAD"), self.document)
        (self.repo / "calc.py").write_text("edited\n")
        with self.assertRaisesRegex(RunError, "calc.py"):
            check_repository(self.repo, self.rev("HEAD"), self.document)

    def test_recapture_refuses_a_different_diff(self):
        change = capture_change(self.repo, self.base, self.head, self.document)
        self.assertEqual(recapture(self.repo, self.base, self.head, self.document, change.sha256), change)
        with self.assertRaisesRegex(RunError, "does not match the recorded change"):
            recapture(self.repo, self.base, self.head, self.document, "0" * 64)

    # CLI

    def test_options_are_checked_before_any_call(self):
        for args, message in ((("--base", self.base), "apply only to --mode diff-review"),
                              (("--head", "HEAD"), "apply only to --mode diff-review"),
                              (("--mode", "diff-review"), "requires --base"),
                              (("--mode", "diff-review", "--base", self.base, "--skip-git-repo-check"),
                               "does not support --skip-git-repo-check"),
                              (("--mode", "diff-review", "--base", self.base, "--answer", "yes",
                                "--source-run", str(self.root)), "does not support --answer")):
            with self.subTest(args=args):
                code, summary, prompts = self.run_main(*args)
                self.assertEqual(code, 1)
                self.assertIn(message, summary["message"])
                self.assertEqual(prompts, [])
        output = io.StringIO()
        with patch.object(CLIAdapter, "__call__") as agent, redirect_stdout(output), \
                redirect_stderr(io.StringIO()):
            code = main(["--repo", str(self.repo), "--state-dir", str(self.audit), "--task", "t",
                         "--mode", "diff-review", "--base", self.base, "--json",
                         "--reviewer", "a:codex:native:c", "--reviewer", "b:claude:native:a"])
        self.assertEqual(code, 1)
        self.assertIn("does not support --reviewer", json.loads(output.getvalue())["message"])
        agent.assert_not_called()

    def test_accepted_change_records_the_change_and_passes_the_gate(self):
        code, summary, prompts = self.run_main("--mode", "diff-review", "--base", "HEAD~1")
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["assessment"], "accept")
        self.assertEqual(self.document.read_text(), ACCEPT)
        change = capture_change(self.repo, self.base, self.head, self.document)
        for prompt in prompts:
            self.assertIn(change.text, prompt)
            self.assertIn(f"Base commit: {self.base}", prompt)
            self.assertIn("A 000000->100644 tests/test_calc.py", prompt)
            self.assertIn("Assessment: changes requested", " ".join(prompt.split()))
        run = Path(summary["run_dir"])
        self.assertEqual((run / "change.diff").read_bytes(), change.data)
        self.assertEqual(json.loads((run / "change.json").read_text())["files"], list(change.files))
        manifest = json.loads((run / "manifest.json").read_text())
        self.assertEqual(manifest["change"], change.record())
        self.assertEqual(manifest["config"]["diff_sha256"], change.sha256)
        verdict = validate_verdict(json.loads((run / "verdict.json").read_text()))
        self.assertEqual((verdict["schema_version"], verdict["mode"]), ("1.3", "diff-review"))
        self.assertEqual(verdict["change"], change.record())
        self.assertEqual(verdict["assessment"], "accept")
        self.assertIn("Assessment of the change", render_report(run))

        passed = self.gate(run, "--diff-base", self.base, "--diff-head", self.head)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        by_name = self.gate(run, "--diff-base", "HEAD~1", "--diff-head", "HEAD", "--repo", str(self.repo))
        self.assertEqual(by_name.returncode, 0, by_name.stderr)
        for args, message in (((), "pass --diff-base and --diff-head"),
                              (("--diff-base", self.base, "--diff-head", self.base), "head does not match"),
                              (("--diff-base", "HEAD~1", "--diff-head", "HEAD"), "base does not match")):
            with self.subTest(args=args):
                failed = self.gate(run, *args)
                self.assertEqual(failed.returncode, 2)
                self.assertIn(message, failed.stderr)
        tampered = copy.deepcopy(verdict)
        tampered["change"]["diff_sha256"] = "1" * 64
        (run / "verdict.json").write_text(json.dumps(tampered))
        failed = self.gate(run, "--diff-base", self.base, "--diff-head", self.head, "--repo", str(self.repo))
        self.assertEqual(failed.returncode, 2)
        self.assertIn("diff SHA-256 does not match", failed.stderr)

    def test_requested_changes_fail_the_gate_and_document_gates_refuse_flags(self):
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base,
                                         replies=[response("revise", REJECT), response("approve"),
                                                  response("approve")])
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["assessment"], "changes-requested")
        failed = self.gate(Path(summary["run_dir"]), "--diff-base", self.base, "--diff-head", self.head)
        self.assertEqual(failed.returncode, 2)
        self.assertIn("did not accept the change (assessment: changes-requested)", failed.stderr)
        self.document = self.repo / "plan.md"
        code, summary, _ = self.run_main(replies=[response("revise", "# Plan\n"), response("approve"),
                                                  response("approve")])
        self.assertEqual(code, 0, summary)
        self.assertNotIn("assessment", summary)
        failed = self.gate(Path(summary["run_dir"]), "--diff-base", self.base, "--diff-head", self.head)
        self.assertEqual(failed.returncode, 2)
        self.assertIn("require a diff-review verdict", failed.stderr)

    def test_assessment_line_is_required_to_revise_or_approve(self):
        code, summary, prompts = self.run_main(
            "--mode", "diff-review", "--base", self.base, "--max-attempts", "3",
            replies=[response("revise", "# Review\nFine.\n"),
                     response("revise", ACCEPT), response("approve"), response("approve")])
        self.assertEqual(code, 0, summary)
        events = [json.loads(line) for line in
                  (Path(summary["run_dir"]) / "events.jsonl").read_text().splitlines()]
        failures = [event for event in events if event["event"] == "attempt_failed"]
        self.assertEqual([event["category"] for event in failures], ["reply"])
        self.assertIn("Its first line must be exactly", failures[0]["error"])
        self.assertIn("first line must be exactly", prompts[1])
        # Approval is checked too, whatever the document's origin.
        config = Config(self.repo, "c", "a", mode="diff-review", diff_base=self.base,
                        diff_head=self.head, diff_sha256="a" * 64)
        reviewer = Reviewer(config, None, None, None)
        with self.assertRaisesRegex(AgentError, "Revise it so that its first line must be exactly"):
            reviewer.check_assessment({"plan": "# Review\n"}, response("approve"))

    def test_an_existing_review_is_refused_before_any_call(self):
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base)
        self.assertEqual(code, 0, summary)
        (self.repo / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        self.commit("another change", "calc.py")
        code, summary, prompts = self.run_main("--mode", "diff-review", "--base", "HEAD~1",
                                               replies=[response("approve"), response("approve")])
        self.assertEqual((code, prompts), (1, []))
        self.assertIn("diff-review.md already exists and may review another change", summary["message"])
        self.assertEqual(self.document.read_text(), ACCEPT)
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", "HEAD~1", "--output", "second.md")
        self.assertEqual(code, 0, summary)
        self.document.write_text("\n")  # a blank file states no assessment
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", "HEAD~1")
        self.assertEqual(code, 0, summary)

    def test_repository_changes_during_the_run_stop_it(self):
        def edit(*args):
            (self.repo / "calc.py").write_text("edited\n")
            return response("revise", ACCEPT)
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base, side_effect=edit)
        self.assertEqual(code, 1)
        self.assertIn("Tracked files differ from the reviewed head: calc.py", summary["message"])
        self.git("checkout", "-q", "--", ".")

        def move_head(*args):
            (self.repo / "more.py").write_text("x = 1\n")
            self.commit("more", "more.py")
            return response("revise", ACCEPT)
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base, side_effect=move_head)
        self.assertEqual(code, 1)
        self.assertIn("is not the reviewed head", summary["message"])

    def test_resume_rebuilds_the_change_and_refuses_a_moved_head(self):
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base,
                                         replies=[response("revise", ACCEPT), KeyboardInterrupt()])
        self.assertEqual(code, 130, summary)
        run = Path(summary["run_dir"])

        def resume(replies):
            output = io.StringIO()
            with patch.object(CLIAdapter, "preflight", return_value={}), \
                    patch.object(CLIAdapter, "__call__", side_effect=replies) as agent, \
                    redirect_stdout(output), redirect_stderr(io.StringIO()):
                code = main(["--resume", str(run), "--json"])
            return code, json.loads(output.getvalue()), [call.args[1] for call in agent.call_args_list]

        (self.repo / "more.py").write_text("x = 1\n")
        self.commit("moved on", "more.py")
        code, summary, prompts = resume([])
        self.assertEqual(code, 1)
        self.assertIn("is not the reviewed head", summary["message"])
        self.assertEqual(prompts, [])
        self.git("reset", "-q", "--hard", self.head)
        # The checkpoint binds the diff's hash: a diff rebuilt differently is refused.
        with patch("duo.diffs.DIFF_ARGS", diffs.DIFF_ARGS[:-1] + ("-U0",)):
            code, summary, prompts = resume([])
        self.assertEqual(code, 1)
        self.assertIn("does not match the recorded change", summary["message"])
        self.assertEqual(prompts, [])
        code, summary, prompts = resume([response("approve"), response("approve")])
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["assessment"], "accept")
        self.assertTrue(all("+def subtract(a, b):" in prompt for prompt in prompts))
        verdict = validate_verdict(json.loads((run / "verdict.json").read_text()))
        self.assertEqual(verdict["assessment"], "accept")

    # Records

    def test_other_modes_keep_their_config_payload(self):
        payload = config_payload(Config(self.repo, "c", "a"))
        self.assertFalse(set(diffs_keys()) & set(payload))
        self.assertEqual(config_from(payload), Config(self.repo, "c", "a"))
        diff = Config(self.repo, "c", "a", mode="diff-review", diff_base=self.base,
                      diff_head=self.head, diff_sha256="a" * 64)
        self.assertEqual(config_from(config_payload(diff)), diff)
        with self.assertRaisesRegex(ValueError, "apply only to diff review"):
            Config(self.repo, "c", "a", diff_base=self.base)
        with self.assertRaisesRegex(ValueError, "full base and head"):
            Config(self.repo, "c", "a", mode="diff-review")

    def test_verdict_1_3_rules(self):
        code, summary, _ = self.run_main("--mode", "diff-review", "--base", self.base)
        verdict = json.loads((Path(summary["run_dir"]) / "verdict.json").read_text())
        cases = {
            "1.3 for another mode": {**verdict, "mode": "plan"},
            "diff review as 1.0": {**verdict, "schema_version": "1.0"},
            "missing change": {k: v for k, v in verdict.items() if k != "change"},
            "agreed without assessment": {**verdict, "assessment": None},
            "unknown assessment": {**verdict, "assessment": "maybe"},
            "short commit": {**verdict, "change": {**verdict["change"], "head": self.head[:12]}},
            "extra change field": {**verdict, "change": {**verdict["change"], "note": "x"}},
        }
        for name, value in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                validate_verdict(value)
        blocked = {**verdict, "completion": "blocked", "approved_subject_sha256": None}
        with self.assertRaisesRegex(ValueError, "assessment must be stated exactly"):
            validate_verdict(blocked)
        schema = json.loads((ROOT / "src" / "duo" / "schemas" / "verdict-1.3.json").read_text())
        self.assertEqual(set(schema["required"]), set(verdict))
        self.assertEqual(set(schema["properties"]["change"]["required"]), set(verdict["change"]))

    def test_gate_uses_the_same_git_command(self):
        gate = load_gate()
        self.assertEqual(gate.DIFF_ARGS, diffs.DIFF_ARGS)
        self.assertEqual(gate.FILES_ARGS, diffs.FILES_ARGS)
        change = capture_change(self.repo, self.base, self.head, self.document)
        self.assertEqual(gate.change_hashes(self.repo, self.base, self.head),
                         (change.sha256, len(change.data), change.files_sha256))

    def test_assessment_parsing(self):
        self.assertEqual(diff_assessment(ACCEPT), "accept")
        self.assertEqual(diff_assessment(REJECT), "changes-requested")
        for text in ("", "assessment: accept\n", "Assessment: Accept\n", " Assessment: accept\n",
                     "Assessment: accept \n", "# Title\nAssessment: accept\n"):
            with self.subTest(text=text):
                self.assertIsNone(diff_assessment(text))


def diffs_keys():
    return ("diff_base", "diff_head", "diff_sha256")


if __name__ == "__main__":
    import unittest
    unittest.main()
