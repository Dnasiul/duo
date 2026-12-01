"""Copilot-specific command and inspection configuration (no model calls here)."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

from .models import Config, ReviewerSpec, RunError
from .policy import preferences_domain_absent, reviewer_environment, verify_version
from .storage import atomic_write

SETTINGS = {
    'disableAllHooks': True, 'connectors': False, 'memory': False,
    'autoUpdate': False, 'continueOnAutoMode': False,
    'customAgents': {'defaultLocalOnly': True}, 'ide': {'autoConnect': False},
}
AUTH_VARIABLES = ('COPILOT_GITHUB_TOKEN', 'GH_TOKEN', 'GITHUB_TOKEN')
FLAGS = ('--no-auto-update', '--silent', '--stream', '--output-format', '--model',
         '--available-tools', '--deny-tool', '--disable-builtin-mcps',
         '--disable-mcp-server', '--no-ask-user', '--no-custom-instructions',
         '--disallow-temp-dir', '--no-experimental', '--mode', '--log-dir')
# Keeping the session off GitHub web and mobile: Copilot 1.0.103 replaced
# --no-remote and --no-remote-export with --sync-session[=on|off].
LEGACY_SESSION_FLAGS = ('--no-remote', '--no-remote-export')
SESSION_FLAG = '--sync-session'
# Web search (plan §7.4): Copilot's comes from its built-in GitHub MCP server.
# Selecting any of that server's tools or toolsets moves it to a read-write
# endpoint, so Duo keeps the default read-only one and lets the model see only
# web_search. The other built-in servers seen in recorded streams are disabled
# by name, since --disable-builtin-mcps would also disable the search server.
SEARCH_SERVER = 'github-mcp-server'
SEARCH_TOOL = 'web_search'
SEARCH_RULE = f'{SEARCH_SERVER}({SEARCH_TOOL})'
READ_ONLY_PATH = '/mcp/readonly'
OTHER_BUILTIN_SERVERS = ('githubiq', 'WorkIQ', 'browser-use', 'github-copilot-browser')
WEB_FLAGS = ('--allow-all-urls', '--allow-tool')


def options(help_text: str) -> set[str]:
    """Option names in help output, matched whole (``--mode`` is not ``--model``)."""
    return set(re.findall(r'--[a-z][a-z0-9-]*', help_text))


def session_flags(help_text: str) -> list[str]:
    """Advertised options requesting no session sharing/control; not a service test."""
    available = options(help_text)
    if available.issuperset(LEGACY_SESSION_FLAGS):
        return list(LEGACY_SESSION_FLAGS)
    if SESSION_FLAG in available:
        return [f'{SESSION_FLAG}=off']
    raise RunError('Installed Copilot lacks required inspection options')


def workspace_roots(repo: Path) -> list[Path]:
    """The repository and its parents up to the Git root, or only the repository.

    Stopping there keeps user-level files such as ~/.claude/settings.json out of
    the repository policy check.
    """
    roots = []
    for root in (repo, *repo.parents):
        roots.append(root)
        if (root / '.git').exists():
            return roots
    return [repo]


def check_sources(repo: Path) -> None:
    """Refuse executable policy and project overrides that could broaden inspection."""
    system = Path('/Library/Application Support/GitHubCopilot/managed-settings.json') if sys.platform == 'darwin' else Path('/etc/github-copilot/managed-settings.json')
    for path in (system, Path('/etc/github-copilot/policy.d')):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise RunError('Copilot managed settings or policy hooks detected; cannot establish inspection restrictions')
    if sys.platform == 'darwin':
        try:
            result = subprocess.run(['/usr/bin/defaults', 'read', 'com.github.copilot'],
                                    capture_output=True, text=True, timeout=15)
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            raise RunError('Cannot verify Copilot managed preferences') from exc
        if not preferences_domain_absent(result, 'com.github.copilot'):
            raise RunError('Copilot managed preferences detected or unreadable')
    # An isolated home is never trusted, and prompt-mode extensions are off.
    # Still reject configuration that could override our hook/plugin policy.
    for root in workspace_roots(repo):
        for name in ('.github/copilot/settings.json', '.github/copilot/settings.local.json',
                     '.claude/settings.json', '.claude/settings.local.json'):
            path = root / name
            try:
                raw = path.read_bytes()
            except FileNotFoundError:
                continue
            try:
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise ValueError()
            except (ValueError, UnicodeError) as exc:
                raise RunError(f'Cannot verify Copilot repository settings in {path}; this policy requires plain JSON') from exc
            if (value.get('disableAllHooks') is False or value.get('enabledPlugins') or
                    value.get('extraKnownMarketplaces') or value.get('statusLine') or
                    value.get('env') or value.get('policyHelper')):
                raise RunError(f'Copilot repository settings conflict with inspection policy: {path}')


def token_variable() -> str | None:
    """The variable holding the token Copilot uses: the first set of AUTH_VARIABLES."""
    return next((key for key in AUTH_VARIABLES if os.environ.get(key, '').strip()), None)


def environment(directory: Path, extra: tuple[str, ...] = ()) -> dict[str, str]:
    """Fresh config/cache per invocation, the reviewer environment, and one token.

    Only the token Copilot would use (first of AUTH_VARIABLES) is passed, under its
    own name; other COPILOT_* settings and provider overrides are dropped.
    """
    home = directory / 'copilot-home'
    home.mkdir(mode=0o700)
    atomic_write(home / 'settings.json', (json.dumps(SETTINGS) + '\n').encode())
    env = reviewer_environment('copilot', extra)
    token = token_variable()
    if token:
        env[token] = os.environ[token]
    env.update(COPILOT_HOME=str(home), COPILOT_CACHE_HOME=str(directory / 'copilot-cache'),
               COPILOT_AUTO_UPDATE='false', COPILOT_ALLOW_ALL='false',
               GITHUB_COPILOT_PROMPT_MODE_EXTENSIONS='false',
               GITHUB_COPILOT_PROMPT_MODE_REPO_HOOKS='false',
               COPILOT_MCP_TOOL_CACHE='false', USE_TGREP='false', USE_BUILTIN_RIPGREP='true')
    return env


def require_auth(env: dict[str, str]) -> None:
    if not any(env.get(key, '').strip() for key in AUTH_VARIABLES):
        raise RunError('Copilot inspection mode uses an isolated configuration. Set COPILOT_GITHUB_TOKEN, '
                       'GH_TOKEN, or GITHUB_TOKEN to a token with Copilot access; saved interactive login is not copied')


def mcp_names(repo: Path) -> list[str]:
    names = set()
    for root in workspace_roots(repo):
        for name in ('.mcp.json', '.github/mcp.json'):
            try:
                data = (root / name).read_bytes()
            except FileNotFoundError:
                continue
            try:
                value = json.loads(data)
                servers = value.get('mcpServers', {})
                if not isinstance(servers, dict):
                    raise ValueError()
                names.update(servers)
            except (ValueError, AttributeError) as exc:
                raise RunError('Cannot verify Copilot repository MCP configuration') from exc
    return sorted(names)


def discard_runtime(directory: Path) -> None:
    """Delete the runtime Copilot unpacks into each fresh cache (about 165 MiB).

    It is the CLI's own program, not review output; keeping a copy per attempt
    filled the audit directory.
    """
    cache = directory / 'copilot-cache'
    # Never traverse a linked attempt or cache into files outside this run.
    if any(path.is_symlink() or not path.is_dir() for path in (directory, cache)):
        return
    runtime = cache / 'pkg'
    if runtime.is_symlink():
        runtime.unlink()
    elif runtime.is_dir():
        shutil.rmtree(runtime, ignore_errors=True)


def tools(allow_web: bool = False) -> list[str]:
    return ['view', 'glob', 'grep', *(['web_fetch', SEARCH_TOOL] if allow_web else [])]


def search_endpoint(text: str) -> str:
    """The search server's URL from `copilot mcp get`, if it is read-only and built in.

    Each field must appear once: enabled, built in, HTTP, and an HTTPS URL on a
    githubcopilot.com host whose path is the read-only endpoint.
    """
    fields: dict[str, list[str]] = {}
    lines = text.splitlines()
    for line in lines[1:]:
        # Field lines are indented once; header lines below "Headers:" twice.
        if line.startswith('  ') and not line.startswith('    '):
            key, sep, value = line.strip().partition(': ')
            if sep:
                fields.setdefault(key, []).append(value.strip())
    def field(key: str) -> str | None:
        values = fields.get(key, [])
        return values[0] if len(values) == 1 else None
    url = field('URL') or ''
    parts = urlsplit(url)
    host = parts.hostname or ''
    if not (lines and lines[0].strip() == SEARCH_SERVER and field('Status') == 'Enabled'
            and field('Source') == 'Builtin' and field('Type') == 'http'
            and parts.scheme == 'https' and host.endswith('.githubcopilot.com')
            and parts.path == READ_ONLY_PATH and not parts.query):
        raise RunError('Copilot web search needs the built-in GitHub MCP server on its read-only '
                       'endpoint; `copilot mcp get github-mcp-server` reported otherwise')
    return url


def command(config: Config, member: ReviewerSpec, directory: Path, session: list[str]) -> list[str]:
    """The review argv; ``session`` comes from preflight's ``session_flags``."""
    # With --allow-web, URL access is allowed rather than denied (it applies to
    # web_fetch and the shell, which stays denied), and web_search is the one MCP
    # tool, explicitly allowed because an unattended run denies MCP calls that
    # would ask; the search server stays on and the other built-in servers are
    # disabled by name.
    web = ['--allow-all-urls', '--allow-tool', SEARCH_RULE] if config.allow_web else ['--disable-builtin-mcps']
    argv = [config.copilot_bin, '--no-auto-update', '--silent', '--stream', 'off',
            '--output-format', 'json', '--model', member.model,
            # List options take separate values; read-only access needs no allow rule.
            '--available-tools', *tools(config.allow_web),
            '--deny-tool', 'write', 'shell', *([] if config.allow_web else ['url']), *web,
            '--no-ask-user',
            '--no-custom-instructions', *session,
            '--disallow-temp-dir', '--no-experimental', '--mode', 'interactive',
            '--log-dir', str(directory / 'copilot-logs')]
    disabled = [*(OTHER_BUILTIN_SERVERS if config.allow_web else ()), *mcp_names(config.repo)]
    argv += [f'--disable-mcp-server={name}' for name in disabled]
    if member.effort is not None:
        argv += ['--reasoning-effort', member.effort]
    # Copilot supports piped stdin as a programmatic prompt. No prompt in argv.
    return argv


def preflight(config: Config, directory: Path) -> tuple[str, dict]:
    try:
        return _preflight(config, directory)
    finally:
        discard_runtime(directory)


def _preflight(config: Config, directory: Path) -> tuple[str, dict]:
    check_sources(config.repo)
    disabled_servers = mcp_names(config.repo)
    env = environment(directory, config.pass_env)
    def probe(args: list[str]) -> str:
        try:
            result = subprocess.run([config.copilot_bin, '--no-auto-update', *args],
                                    env=env, cwd=config.repo, capture_output=True, text=True,
                                    stdin=subprocess.DEVNULL, timeout=30)
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            raise RunError('Cannot verify Copilot CLI inspection configuration') from exc
        if result.returncode:
            raise RunError('Copilot configuration probe failed')
        return result.stdout
    version_output = probe(['--version']).strip()
    version_lines = version_output.splitlines()
    version = version_lines[0] if version_lines else ''
    status = verify_version('copilot', version_output, config.allow_untested_cli)
    help_text = probe(['--help'])
    available = options(help_text)
    if not available.issuperset(FLAGS):
        raise RunError('Installed Copilot lacks required inspection options')
    session = session_flags(help_text)
    if config.allow_web and not available.issuperset(WEB_FLAGS):
        raise RunError('Installed Copilot lacks the --allow-all-urls and --allow-tool options needed for --allow-web')
    if any(spec.backend == 'copilot' and spec.effort is not None for spec in config.roster()):
        if '--reasoning-effort' not in available:
            raise RunError('Installed Copilot does not support reasoning effort')
    try:
        settings = json.loads(probe(['config', '--list', '--json']))
    except ValueError as exc:
        raise RunError('Copilot returned invalid configuration metadata') from exc
    if not isinstance(settings, dict) or any(settings.get(k) != v for k, v in SETTINGS.items()):
        raise RunError('Copilot inspection settings did not take effect')
    search = None
    if config.allow_web:
        # The same environment a review gets, so the same settings decide the endpoint.
        search = {'server': SEARCH_SERVER, 'tool': SEARCH_TOOL, 'allow_rule': SEARCH_RULE,
                  'endpoint': search_endpoint(probe(['mcp', 'get', SEARCH_SERVER])),
                  'disabled_builtin_servers': list(OTHER_BUILTIN_SERVERS),
                  'assurance': 'The read-only endpoint offers no write tool; the server\'s other '
                               'read tools are hidden by --available-tools, and a reply is refused '
                               'if its stream shows any other MCP tool call or connected MCP server'}
    record = {
        'version_status': status,
        'settings': SETTINGS, 'tools': tools(config.allow_web), 'web': config.allow_web,
        'session_flags': session,
        'preflight_checks': 'Required option names advertised; selected effective config values '
                            'match settings; local managed and repository sources checked'
                            + ('; search server reported on its read-only endpoint' if search else ''),
        'assurance': 'Settings are checked as metadata; tools, session_flags, extensions and '
                     'disabled_workspace_mcp_servers describe supplied restrictions. No per-run '
                     'write-denial, read-confinement, network-denial or tool-use tests; '
                     'service-side session behavior is unverified',
        'configuration': 'fresh isolated home and cache per invocation',
        'authentication': 'environment token; values never included in audit metadata',
        'extensions': 'configured off via fresh configuration, environment and CLI options; '
                      'no inherited plugins, MCP servers or trusted folders requested',
        'disabled_workspace_mcp_servers': disabled_servers,
        'response': 'final answer from the JSONL event stream, validated locally; no native schema-enforcement flag',
    }
    if search:
        record['web_search'] = search
    return version, record
