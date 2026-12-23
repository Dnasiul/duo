from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from duo.adapters import CLIAdapter, classify_failure
from duo.models import Config, ReviewerSpec, RunError
from duo.policy import (CLAUDE_SETTINGS, CODEX_DISABLED, check_claude_managed_files,
                        claude_options, codex_options, parse_version,
                        verify_claude_remote, verify_controls, verify_version)
from duo.storage import RunStore

HELP = ('--sandbox --ephemeral --json --output-schema --ignore-rules --ignore-user-config --strict-config '
        '--safe-mode --restricted --setting-sources --settings --strict-mcp-config '
        '--no-chrome --disable-slash-commands --tools --allowedTools --output-format stream-json --verbose --json-schema')


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.store = RunStore(self.root / 'audit')
        self.config = Config(self.repo, 'codex-test', 'claude-test', skip_git_repo_check=True)
        patcher = patch('duo.policy.sys.platform', 'linux')
        patcher.start()
        self.addCleanup(patcher.stop)

    def probe(self, argv, env=None):
        if '--help' in argv:
            return HELP
        if 'features' in argv:
            return '\n'.join(name + ' stable false' for name in CODEX_DISABLED)
        if 'mcp' in argv:
            return '[]'
        if 'doctor' in argv:
            self.assertIn('--safe-mode', argv)
            self.assertIn('--restricted', argv)
            self.assertEqual(argv[argv.index('--setting-sources') + 1], '')
            return 'Managed settings (remote): none configured for this organization\n'
        self.fail(f'Unexpected probe {argv}')

    def test_versions_must_be_in_tested_ranges(self):
        for agent, version in [('codex', 'codex-cli 0.162.1'), ('codex', 'codex-cli 0.162.9'), ('codex', 'codex-cli 0.163.0'),
                               ('codex', 'codex-cli 0.164.0'), ('codex', 'codex-cli 0.164.9'), ('codex', 'codex-cli 0.165.0'), ('codex', 'codex-cli 0.166.0'),
                               ('codex', 'codex-cli 0.167.0'), ('codex', 'codex-cli 0.168.0'), ('codex', 'codex-cli 0.169.1'),
                               ('codex', 'codex-cli 0.170.0'), ('codex', 'codex-cli 0.171.0'), ('codex', 'codex-cli 0.172.0'),
                               ('codex', 'codex-cli 0.173.0'), ('codex', 'codex-cli 0.176.1'), ('codex', 'codex-cli 0.179.0'), ('codex', 'codex-cli 0.179.9'),
                               ('claude', '2.1.296 (Claude Code)'), ('claude', '2.1.400 (Claude Code)'),
                               ('copilot', 'GitHub Copilot CLI 1.0.95.'), ('copilot', 'GitHub Copilot CLI 1.0.120.')]:
            with self.subTest(agent=agent, version=version):
                self.assertEqual(verify_version(agent, version), 'tested')
        # Codex 0.x minor releases may break compatibility; each needs evidence.
        for agent, version in [('codex', 'codex-cli 0.180.0'), ('codex', 'codex-cli 0.162.0'),
                               ('codex', 'codex-cli 1.0.0'), ('claude', '2.2.0 (Claude Code)'),
                               ('claude', '2.1.295 (Claude Code)'), ('claude', '3.0.0 (Claude Code)'),
                               ('copilot', 'GitHub Copilot CLI 1.1.0.'), ('copilot', 'GitHub Copilot CLI 1.0.94.'),
                               ('copilot', 'GitHub Copilot CLI 2.0.0.')]:
            with self.subTest(agent=agent, version=version):
                with self.assertRaisesRegex(RunError, 'outside the tested range.*--allow-untested-cli'):
                    verify_version(agent, version)
                self.assertEqual(verify_version(agent, version, allow_untested=True), 'untested')
        # An unparseable version cannot be recorded, so the opt-in does not cover it.
        for allow in (False, True):
            with self.subTest(allow=allow), self.assertRaisesRegex(RunError, 'Cannot parse'):
                verify_version('claude', 'unrecognized', allow)

    def test_version_parser_rejects_ambiguous_distinct_versions(self):
        text = ('GitHub Copilot CLI 1.0.95.\n'
                'Update available: 1.0.120\n')
        with self.assertRaisesRegex(RunError, 'Cannot parse.*ambiguous'):
            verify_version('copilot', text)
        # Codex and Claude output is checked whole, not just its first line.
        with self.assertRaisesRegex(RunError, 'Cannot parse.*ambiguous'):
            verify_version('codex', 'codex-cli 0.172.0\n' + 'x' * 300 + ' 0.180.0\n')
        # A version line that is not first is not the CLI's version line.
        with self.assertRaisesRegex(RunError, 'Cannot parse.*unrecognized'):
            verify_version('copilot', '\n'.join(reversed(text.splitlines())))

    def test_version_parser_accepts_single_distinct_triple_with_prose(self):
        self.assertEqual(verify_version(
            'copilot',
            'GitHub Copilot CLI 1.0.95.\n(official build, release channel)\n'),
            'tested')
        self.assertEqual(verify_version(
            'copilot',
            'GitHub Copilot CLI 1.0.95.\nLatest installed: 1.0.95\n'),
            'tested')

    def test_version_parser_requires_each_clis_own_format(self):
        recorded = {'codex': 'codex-cli 0.172.0\n', 'claude': '2.1.332 (Claude Code)\n',
                    'copilot': "GitHub Copilot CLI 1.0.116.\nRun 'copilot update' to check for updates.\n"}
        expected = {'codex': (0, 172, 0), 'claude': (2, 1, 332), 'copilot': (1, 0, 116)}
        for agent, text in recorded.items():
            with self.subTest(agent=agent):
                self.assertEqual(parse_version(agent, text), expected[agent])
                self.assertEqual(parse_version(agent, '\n  ' + text), expected[agent])
        refused = [
            # Another CLI's format, or a bare or foreign version.
            ('codex', '2.1.332 (Claude Code)'), ('claude', 'codex-cli 0.172.0'),
            ('copilot', 'codex-cli 0.172.0'), ('codex', '0.172.0'), ('claude', '2.1.332'),
            ('copilot', '1.0.116'), ('claude', 'Claude Code 2.1.332'),
            ('codex', 'node v22.1.0'),
            # Prefixes, suffixes and pre-release or build tags.
            ('codex', 'warning: codex-cli 0.172.0'), ('codex', 'codex-cli 0.172.0 (beta)'),
            ('codex', 'codex-cli 0.173.0-alpha.1'), ('claude', '2.1.332 (Claude Code) extra'),
            ('copilot', 'GitHub Copilot CLI 1.0.116+build.'), ('copilot', 'GitHub Copilot CLI 1.0.116..'),
            ('codex', 'codex-cli 0.172'), ('codex', 'codex-cli 0.172.0.1'),
            # A banner before the version line.
            ('codex', 'Update available!\ncodex-cli 0.172.0'),
            ('codex', ''), ('codex', '\n\n'),
        ]
        for agent, text in refused:
            with self.subTest(agent=agent, text=text):
                with self.assertRaisesRegex(RunError, 'Cannot parse'):
                    parse_version(agent, text)
                for allow in (False, True):
                    with self.assertRaisesRegex(RunError, 'Cannot parse'):
                        verify_version(agent, text, allow)

    def test_codex_options_disable_login_shell_in_both_web_modes(self):
        for options in (codex_options(), codex_options(allow_web=True)):
            with self.subTest(options=options):
                self.assertIn(('-c', 'allow_login_shell=false'), zip(options, options[1:]))

    def test_codex_options_disable_subagents_in_both_web_modes(self):
        # Newer models select subagent tools themselves, even with
        # features.multi_agent and features.multi_agent_v2 reported false.
        for options in (codex_options(), codex_options(allow_web=True)):
            with self.subTest(options=options):
                pairs = list(zip(options, options[1:]))
                self.assertIn(('-c', 'agents.enabled=false'), pairs)
                # multi_agent_v2 would take precedence over agents.enabled.
                self.assertIn(('-c', 'features.multi_agent_v2=false'), pairs)
                self.assertFalse([item for item in options if item.startswith('agents.')
                                  and item != 'agents.enabled=false'])

    def test_untested_versions_are_recorded_when_allowed(self):
        def run(argv, **kwargs):
            if '--version' in argv:
                version = 'codex-cli 0.180.0' if argv[0] == 'codex' else '2.1.296 (Claude Code)'
                return subprocess.CompletedProcess(argv, 0, version, '')
            return subprocess.CompletedProcess(argv, 0, self.probe(argv), '')
        with patch('duo.adapters.shutil.which', side_effect=lambda name: name), patch('duo.adapters.subprocess.run', side_effect=run), patch('duo.adapters.check_claude_managed_files'), patch('duo.policy.check_claude_managed_files'):
            with self.assertRaisesRegex(RunError, 'codex 0.180.0 is outside'):
                CLIAdapter(self.config, self.store).preflight()
            adapter = CLIAdapter(replace(self.config, allow_untested_cli=True), self.store)
            adapter.preflight()
        self.assertEqual(adapter.untested, {'codex': 'codex-cli 0.180.0'})
        audit = json.loads((self.store.path / 'reviewer-policy.json').read_text())
        self.assertEqual(audit['untested_cli'], {'codex': 'codex-cli 0.180.0'})
        # Every control probe still ran and passed.
        self.assertTrue(adapter.policy_verified)
        self.assertEqual(audit['codex']['verified_mcp_servers'], [])

    def test_policy_audit_distinguishes_configuration_from_behavior(self):
        with patch('duo.policy.check_claude_managed_files'):
            policy = verify_controls('codex', 'claude', self.root / 'settings.json', self.probe)
        self.assertEqual(policy['codex']['verified_mcp_servers'], [])
        self.assertEqual(policy['claude']['settings_sources'], [])
        self.assertEqual(policy['claude']['tools'], ['Read', 'Glob', 'Grep'])
        self.assertEqual(policy['claude']['settings']['disableAllHooks'], True)
        self.assertIn('effective values are not exposed', policy['model_and_effort'])
        self.assertIn('Settings and tool lists describe supplied configuration', policy['assurance'])
        self.assertIn('not behavioral enforcement', policy['assurance'])
        self.assertIn('No per-run write-denial, read-confinement, network-denial or tool-use tests',
                      policy['assurance'])
        self.assertIn('historical behavioral evidence and open gaps are in docs/STATUS.md', policy['assurance'])
        self.assertEqual(policy['codex']['preflight_checks'],
                         'Required exec option names advertised; disabled feature values '
                         'reported false; MCP list empty in the probe context')
        self.assertEqual(policy['codex']['verified_disabled_features'], list(CODEX_DISABLED))
        self.assertEqual(policy['claude']['preflight_checks'],
                         'Required option names advertised; local managed-policy sources '
                         'checked; doctor remote-policy state accepted as recorded. '
                         'Settings and tool restrictions are supplied, not exercised')
        self.assertEqual(policy['claude']['managed_policy_scope'],
                         'An accepted not-fetched state is not an authenticated '
                         'policy check; unavailable authenticated policy is unverified')

    def test_not_fetched_policy_is_recorded_without_claiming_authenticated_check(self):
        for state in ('not fetched — requires an Enterprise or Team subscription',
                      'not fetched — no usable credentials for the settings fetch'):
            def probe(argv, env=None):
                if 'doctor' in argv:
                    return 'Managed settings (remote): ' + state
                return self.probe(argv, env)
            with self.subTest(state=state), patch('duo.policy.check_claude_managed_files'):
                policy = verify_controls('codex', 'claude', self.root / 'settings.json',
                                         probe, agents={'claude'})
            self.assertEqual(policy['claude']['managed_settings'], state)
            self.assertIn('not an authenticated policy check', policy['claude']['managed_policy_scope'])

    def test_mcp_probe_excludes_user_configuration_like_reviews(self):
        # -c mcp_servers={} leaves configured servers listed, so the MCP probe
        # runs against an empty CODEX_HOME, as --ignore-user-config does for reviews.
        homes = []

        def probe(argv, env=None):
            if 'mcp' in argv:
                home = Path(env['CODEX_HOME'])
                self.assertNotEqual(str(home), os.environ.get('CODEX_HOME'))
                self.assertEqual(list(home.iterdir()), [])
                self.assertEqual(env['PATH'], os.environ['PATH'])
                self.assertEqual(env['CODEX_API_KEY'], 'fake-codex-auth')
                self.assertEqual(env['OPENAI_API_KEY'], 'fake-openai-auth')
                self.assertEqual(env['EXPLICIT_AUTH'], 'fake-explicit-auth')
                self.assertNotIn('UNRELATED_SECRET', env)
                homes.append(home)
            else:
                self.assertIsNone(env)
            return self.probe(argv)
        with patch('duo.policy.check_claude_managed_files'), patch.dict(os.environ, {
                'CODEX_API_KEY': 'fake-codex-auth', 'OPENAI_API_KEY': 'fake-openai-auth',
                'EXPLICIT_AUTH': 'fake-explicit-auth', 'UNRELATED_SECRET': 'fake-unrelated-secret'}):
            policy = verify_controls('codex', 'claude', self.root / 'settings.json', probe,
                                     pass_env=('EXPLICIT_AUTH',))
        self.assertEqual(len(homes), 1)
        self.assertFalse(homes[0].exists())
        self.assertIn('without user configuration', policy['codex']['probe_settings_sources'])
        self.assertEqual(policy['codex']['probe_authentication'],
                         'Empty CODEX_HOME removes the usual stored-login location; '
                         'allowed authentication variables (including CODEX_API_KEY and '
                         'OPENAI_API_KEY) and explicit --pass-env additions remain. '
                         'Login-fetched managed MCP policy is unverified')
        for value in ('fake-codex-auth', 'fake-openai-auth', 'fake-explicit-auth', 'fake-unrelated-secret'):
            self.assertNotIn(value, json.dumps(policy))

    def test_rejects_missing_or_ineffective_controls(self):
        for failure in ('help', 'feature_true', 'feature_missing', 'mcp', 'mcp_invalid', 'doctor'):
            def probe(argv, env=None):
                if '--help' in argv and failure == 'help':
                    return ''
                if 'features' in argv and failure.startswith('feature_'):
                    text = self.probe(argv)
                    return text.replace('hooks stable false', 'hooks stable true' if failure == 'feature_true' else '')
                if 'mcp' in argv and failure.startswith('mcp'):
                    return 'invalid' if failure == 'mcp_invalid' else '[{"name":"SECRET", "enabled":true}]'
                if 'doctor' in argv and failure == 'doctor':
                    return 'Managed settings (remote): loaded'
                return self.probe(argv)
            with self.subTest(failure=failure), patch('duo.policy.check_claude_managed_files'), self.assertRaises(RunError) as caught:
                verify_controls('codex', 'claude', self.root / 'settings.json', probe)
            self.assertNotIn('SECRET', str(caught.exception))

    def test_rejects_duplicate_codex_feature_rows(self):
        def probe(argv, env=None):
            if 'features' in argv:
                # Chain (2): an earlier "true" row must not be silently
                # overridden by a later duplicate "false" row.
                return (self.probe(argv).replace('hooks stable false', 'hooks stable true')
                        + '\nhooks stable false\n')
            return self.probe(argv)
        with patch('duo.policy.check_claude_managed_files'), \
                self.assertRaisesRegex(RunError, r'duplicate feature row: hooks'):
            verify_controls('codex', 'claude', self.root / 'settings.json', probe)

    def test_rejects_unknown_codex_feature_state(self):
        def probe(argv, env=None):
            if 'features' in argv:
                return self.probe(argv).replace('hooks stable false', 'hooks stable unknown')
            return self.probe(argv)
        with patch('duo.policy.check_claude_managed_files'), \
                self.assertRaisesRegex(RunError, 'feature states'):
            verify_controls('codex', 'claude', self.root / 'settings.json', probe)

    def test_rejects_unexpected_codex_feature_layout(self):
        def probe(argv, env=None):
            if 'features' in argv:
                return self.probe(argv).replace('hooks stable false', 'hooks stable true false')
            return self.probe(argv)
        with patch('duo.policy.check_claude_managed_files'), \
                self.assertRaisesRegex(RunError, 'feature layout'):
            verify_controls('codex', 'claude', self.root / 'settings.json', probe)

    def test_stream_json_must_be_an_output_format_value(self):
        for output_help in ('--output-format json --input-format stream-json',
                            '--output-format <format>  Output format: "text", "json"\n'
                            '  --input-format <format>  Input format:\n'
                            '                                        "text", "stream-json"'):
            def probe(argv, env=None):
                text = self.probe(argv, env)
                if argv[0] == 'claude' and '--help' in argv:
                    return text.replace('--output-format stream-json', '') + '\n  ' + output_help
                return text
            with self.subTest(help=output_help), patch('duo.policy.check_claude_managed_files'), \
                    self.assertRaisesRegex(RunError, 'required stream-json output'):
                verify_controls('codex', 'claude', self.root / 'settings.json', probe)

    def test_remote_policy_unknown_stale_and_loaded_fail_closed(self):
        for report in ('', 'Managed settings (remote): loaded',
                       'Managed settings (remote): fetch failed — using stale cache',
                       'Managed settings (remote): checking…',
                       'Managed settings (remote): fetch failed — no policy applied'):
            with self.subTest(report=report), self.assertRaises(RunError):
                verify_claude_remote(report)
        for state in ('none configured for this organization',
                      'not fetched — requires an Enterprise or Team subscription',
                      'not fetched — no usable credentials for the settings fetch'):
            self.assertEqual(verify_claude_remote('Managed settings (remote): ' + state), state)

    def test_managed_files_and_unreadable_policy_rejected(self):
        for failure in (None, PermissionError('private')):
            with self.subTest(failure=failure), patch.object(Path, 'lstat', return_value=Mock(), side_effect=failure), self.assertRaises(RunError):
                check_claude_managed_files()
        for contents in (b'{"hooks":{"SessionStart":[]}}', b'invalid', b'{"settings":{}}'):
            with self.subTest(contents=contents), patch.object(Path, 'lstat', side_effect=FileNotFoundError), patch.object(Path, 'read_bytes', return_value=contents), self.assertRaises(RunError):
                check_claude_managed_files()
        with patch.object(Path, 'lstat', side_effect=FileNotFoundError), patch.object(Path, 'read_bytes', side_effect=FileNotFoundError):
            check_claude_managed_files()

    def test_mac_preferences_must_be_absent(self):
        for code, stderr, valid in ((0, '', False), (1, 'Permission denied', False),
                                    (1, 'Domain com.anthropic.claudecode does not exist', True),
                                    # macOS 27 wording
                                    (1, "Error: Domain 'com.anthropic.claudecode' not found.", True),
                                    (0, "Error: Domain 'com.anthropic.claudecode' not found.", False),
                                    (1, "Error: Domain 'com.anthropic.other' not found.", False)):
            with self.subTest(code=code, stderr=stderr), patch('duo.policy.sys.platform', 'darwin'), patch.object(Path, 'lstat', side_effect=FileNotFoundError), patch.object(Path, 'read_bytes', side_effect=FileNotFoundError), patch('duo.policy.subprocess.run', return_value=subprocess.CompletedProcess([], code, '', stderr)):
                if valid:
                    check_claude_managed_files()
                else:
                    with self.assertRaises(RunError):
                        check_claude_managed_files()

    def test_preflight_records_policy_and_versions(self):
        def run(argv, **kwargs):
            if '--version' in argv:
                version = 'codex-cli 0.162.1' if argv[0] == 'codex' else '2.1.296 (Claude Code)'
                return subprocess.CompletedProcess(argv, 0, version, '')
            return subprocess.CompletedProcess(argv, 0, self.probe(argv), '')
        adapter = CLIAdapter(self.config, self.store)
        with patch('duo.adapters.shutil.which', side_effect=lambda name: name), patch('duo.adapters.subprocess.run', side_effect=run), patch('duo.adapters.check_claude_managed_files'), patch('duo.policy.check_claude_managed_files'):
            versions = adapter.preflight()
        audit = json.loads((self.store.path / 'reviewer-policy.json').read_text())
        self.assertEqual(audit['versions'], versions)
        self.assertEqual(json.loads(adapter.settings_path.read_text()), CLAUDE_SETTINGS)
        self.assertEqual(adapter.settings_path.stat().st_mode & 0o777, 0o600)
        self.assertTrue(adapter.policy_verified)
        for agent in ('codex', 'claude'):
            argv = adapter.command(agent, self.store.attempt_dir())
            self.assertNotIn('--resume', argv)
            self.assertNotIn('--dangerously-skip-permissions', argv)
            if agent == 'codex':
                self.assertIn('--ignore-user-config', argv)
                self.assertIn('--ignore-rules', argv)
                self.assertIn('--no-daemon', argv)
                self.assertIn('notify=[]', argv)
                self.assertIn(('-c', 'allow_login_shell=false'), zip(argv, argv[1:]))
                self.assertIn(('-c', 'agents.enabled=false'), zip(argv, argv[1:]))
                self.assertNotIn('--subagents', argv)
                # Codex 0.169+ --trust persists project trust (including MCP
                # commands outside the sandbox) even with --ephemeral; 0.171+
                # --remote attaches to another app server; 0.175+ --cloud and --env
                # run the session on Codex Cloud. Duo passes none of them.
                for flag in ('--trust', '--remote', '--remote-auth-token-env', '--cloud', '--env'):
                    self.assertFalse(any(arg == flag or arg.startswith(flag + '=') for arg in argv), flag)
                for flag in codex_options():
                    self.assertIn(flag, argv)
            else:
                for flag in claude_options(adapter.settings_path):
                    self.assertIn(flag, argv)
                self.assertEqual(argv[argv.index('--tools') + 1], 'Read,Glob,Grep')

    def test_panel_preflight_records_member_reviewers_and_diversity(self):
        config = Config(
            self.repo, '', '', start='codex', skip_git_repo_check=True,
            reviewers=(
                ReviewerSpec('codex', 'codex', 'native', 'gpt-5', 'high'),
                ReviewerSpec('claude', 'claude', 'native', 'claude-sonnet-5.5', 'max'),
                ReviewerSpec('gptx', 'codex', 'copilot', 'gpt-5.6', 'medium'),
            ))

        def run(argv, **kwargs):
            if '--version' in argv:
                return subprocess.CompletedProcess(
                    argv, 0, 'codex-cli 0.162.1' if argv[0] == 'codex' else '2.1.296 (Claude Code)', '')
            return subprocess.CompletedProcess(argv, 0, self.probe(argv), '')

        adapter = CLIAdapter(config, self.store)
        with patch('duo.adapters.shutil.which', side_effect=lambda name: name), \
                patch('duo.adapters.subprocess.run', side_effect=run), \
                patch('duo.adapters.check_claude_managed_files'), \
                patch('duo.policy.check_claude_managed_files'), \
                patch('duo.adapters.copilot.require_auth'), \
                patch('duo.adapters.copilot.preflight', return_value=('GitHub Copilot CLI 1.0.95.', {
                    'session_flags': [], 'version_status': 'tested',
                })), \
                patch('duo.adapters.copilot.environment', return_value={'PATH': '/usr/bin'}), \
                patch('duo.adapters.copilot.command', return_value=['copilot']):
            adapter.preflight()
        policy = json.loads((self.store.path / 'reviewer-policy.json').read_text())
        self.assertEqual(set(policy['reviewers']), {'codex', 'claude', 'gptx'})
        self.assertEqual(policy['reviewers']['codex']['kind'], 'codex')
        self.assertEqual(policy['reviewers']['claude']['kind'], 'claude')
        self.assertEqual(policy['reviewers']['gptx']['backend'], 'copilot')
        self.assertIn('members', policy['diversity'])
        self.assertIn('pairs', policy['diversity'])

    def test_setup_failure_prevents_any_review_invocation(self):
        adapter = CLIAdapter(self.config, self.store)
        with patch.object(adapter, 'preflight', side_effect=RunError('Unsupported policy')), patch('duo.adapters.run_process') as run:
            with self.assertRaises(RunError):
                adapter('codex', 'Review', 5)
        run.assert_not_called()
        self.assertFalse(list(self.store.path.glob('attempt-*')))

    def test_probe_failure_is_sanitized(self):
        adapter = CLIAdapter(self.config, self.store)
        for failure in (subprocess.CompletedProcess(['agent'], 1, 'secret', 'SECRET'),
                        subprocess.TimeoutExpired(['agent'], 30)):
            kwargs = {'side_effect': failure} if isinstance(failure, Exception) else {'return_value': failure}
            with patch('duo.adapters.subprocess.run', **kwargs), self.assertRaises(RunError) as caught:
                adapter.probe(['agent'])
            self.assertNotIn('SECRET', str(caught.exception))
        self.assertFalse(classify_failure('Error loading config: requirements.toml SECRET').retryable)
        env = {'CODEX_HOME': str(self.root)}
        with patch('duo.adapters.subprocess.run',
                   return_value=subprocess.CompletedProcess(['agent'], 0, 'out', '')) as run:
            self.assertEqual(adapter.probe(['agent'], env=env), 'out')
        self.assertIs(run.call_args.kwargs['env'], env)
