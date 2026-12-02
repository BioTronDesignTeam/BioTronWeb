#!/usr/bin/env python3
"""Exercise Infisical delegation and app mapping without any real credentials."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SecretInjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'scripts').mkdir()
        shutil.copy2(ROOT / 'scripts/with-secrets', self.root / 'scripts/with-secrets')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        cli = self.bin / 'infisical'
        cli.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
Path(os.environ['CLI_ARGS']).write_text(json.dumps(sys.argv[1:]))
if os.environ.get('FETCH_FAIL'):
    sys.exit(42)
args = sys.argv[sys.argv.index('--') + 1:]
os.environ.update(EXOGUI_FRONTEND_URL='https://exo.example.test',
                 EXOGUI_GITHUB_APP_PRIVATE_KEY='fixture-line1\\nfixture-line2',
                 SPRINTER_FRONTEND_URL='https://sprinter.example.test',
                 INFISICAL_TOKEN='fixture-token')
os.execvpe(args[0], args, os.environ)
''')
        cli.chmod(0o755)
        self.env = {'PATH': f'{self.bin}:{os.environ["PATH"]}',
                    'INFISICAL_API_URL': 'https://secrets.example.test',
                    'INFISICAL_PROJECT_ID': 'fixture-project',
                    'INFISICAL_ENVIRONMENT': 'dev',
                    'CLI_ARGS': str(self.root / 'cli-args.json')}

    def run_command(self, scope, *command):
        return subprocess.run([str(self.root / 'scripts/with-secrets'), scope, *command],
                              env=self.env, cwd=self.root, capture_output=True, text=True)

    def test_fetch_uses_explicit_selectors_and_preserves_arguments(self):
        result = self.run_command('exogui', 'python3', '-c',
                                  'import json,os,sys; print(json.dumps([os.environ["FRONTEND_URL"],'
                                  'os.environ["GITHUB_APP_PRIVATE_KEY"],'
                                  'os.environ.get("INFISICAL_TOKEN"),sys.argv[1:]]))',
                                  'one argument', '$(touch unwanted)', 'literal; argument')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), ['https://exo.example.test',
                         'fixture-line1\nfixture-line2', None,
                         ['one argument', '$(touch unwanted)', 'literal; argument']])
        self.assertFalse((self.root / 'unwanted').exists())
        args = json.loads((self.root / 'cli-args.json').read_text())
        self.assertEqual(args[:6], ['--silent', '--telemetry=false', '--domain',
                         'https://secrets.example.test', 'secrets-manager', 'run'])
        self.assertIn('fixture-project', args)
        self.assertIn('dev', args)
        self.assertNotIn('fixture-token', args)

    def test_stack_keeps_scopes_separate(self):
        result = self.run_command('stack', 'python3', '-c',
                                  'import os; assert "FRONTEND_URL" not in os.environ; '
                                  'assert os.environ["EXOGUI_FRONTEND_URL"] != '
                                  'os.environ["SPRINTER_FRONTEND_URL"]; '
                                  'assert os.environ["COMPOSE_DISABLE_ENV_FILE"] == "true"')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fetch_failure_never_starts_command(self):
        self.env['FETCH_FAIL'] = 'true'
        result = self.run_command('sprinter', 'touch', 'must-not-exist')
        self.assertEqual(result.returncode, 42)
        self.assertFalse((self.root / 'must-not-exist').exists())

    def test_missing_selector_does_not_contact_cli(self):
        del self.env['INFISICAL_ENVIRONMENT']
        result = self.run_command('stack', 'true')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'cli-args.json').exists())

    def test_missing_cli_fails_closed(self):
        (self.bin / 'infisical').unlink()
        self.env['PATH'] = str(self.bin)
        # Supply Bash and the dirname utility the wrapper uses to locate itself.
        for name in ('bash', 'dirname'):
            (self.bin / name).symlink_to(shutil.which(name))
        result = self.run_command('stack', 'touch', 'must-not-exist')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'must-not-exist').exists())


if __name__ == '__main__':
    unittest.main()
