#!/usr/bin/env python3
"""Exercise real dotenv parsing and native app isolation without credentials."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'scripts').mkdir()
        shutil.copy2(ROOT / 'scripts/with-env', self.root / 'scripts/with-env')
        self.env = {'PATH': os.environ['PATH']}
        self.file = self.root / '.env'
        self.file.write_text("EXOGUI_FRONTEND_URL=https://exo.example.test\n"
                             "EXOGUI_BIOTRON_ENV=fixture-environment\n"
                             "EXOGUI_GITHUB_APP_PRIVATE_KEY='line1\\nline2'\n"
                             "SPRINTER_DISCORD_ENABLED=false\n"
                             "SPRINTER_SESSION_SIGNING_KEY=fixture-other-app\n"
                             "POSTGRES_PASSWORD=fixture-owner\n")

    def run_command(self, scope, *command):
        return subprocess.run([str(self.root / 'scripts/with-env'), scope, *command],
                              env=self.env, cwd=self.root, capture_output=True, text=True)

    def inspect(self, scope, *keys):
        result = self.run_command(scope, 'python3', '-c',
                                  'import json,os,sys; print(json.dumps('
                                  '{k:os.environ.get(k) for k in sys.argv[1:]}))', *keys)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_app_mapping_preserves_literals_and_isolates_other_secrets(self):
        self.env['SPRINTER_DISCORD_TOKEN'] = 'fixture-inherited-other-app'
        self.assertEqual(self.inspect('exogui', 'FRONTEND_URL', 'GITHUB_APP_PRIVATE_KEY', 'BIOTRON_ENV',
                                     'SPRINTER_SESSION_SIGNING_KEY', 'SPRINTER_DISCORD_TOKEN',
                                     'POSTGRES_PASSWORD'),
                         {'FRONTEND_URL': 'https://exo.example.test',
                          'GITHUB_APP_PRIVATE_KEY': 'line1\\nline2',
                          'BIOTRON_ENV': 'fixture-environment',
                          'SPRINTER_SESSION_SIGNING_KEY': None,
                          'SPRINTER_DISCORD_TOKEN': None, 'POSTGRES_PASSWORD': None})

    def test_external_file_and_exported_overrides(self):
        file = self.root / 'external.env'
        file.write_text('EXOGUI_FRONTEND_URL=https://external.example.test\n')
        self.env['BIOTRON_ENV_FILE'] = str(file)
        self.assertEqual(self.inspect('exogui', 'FRONTEND_URL')['FRONTEND_URL'],
                         'https://external.example.test')
        self.env['EXOGUI_FRONTEND_URL'] = 'https://override.example.test'
        self.assertEqual(self.inspect('exogui', 'FRONTEND_URL')['FRONTEND_URL'],
                         'https://override.example.test')

    def test_multiline_keys_and_arguments_are_data(self):
        with self.file.open('a') as file:
            file.write("EXOGUI_GITHUB_APP_PRIVATE_KEY='first line\nsecond line'\n"
                       "EXOGUI_GITHUB_APP_CLIENT_SECRET='$(touch unwanted); $literal # value'\n")
        result = self.run_command('exogui', 'python3', '-c',
                                  'import json,os,sys; print(json.dumps(['
                                  'os.environ["GITHUB_APP_PRIVATE_KEY"],'
                                  'os.environ["GITHUB_APP_CLIENT_SECRET"],sys.argv[1:]]))',
                                  'one argument', '$(touch unwanted)', 'literal; argument')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), ['first line\nsecond line',
                         '$(touch unwanted); $literal # value',
                         ['one argument', '$(touch unwanted)', 'literal; argument']])
        self.assertFalse((self.root / 'unwanted').exists())

    def test_exported_native_values_override_file_and_prefixed_exports(self):
        self.env.update(FRONTEND_URL='https://native.example.test',
                        EXOGUI_FRONTEND_URL='https://prefixed.example.test')
        self.assertEqual(self.inspect('exogui', 'FRONTEND_URL')['FRONTEND_URL'],
                         'https://native.example.test')
        del self.env['EXOGUI_FRONTEND_URL']
        self.assertEqual(self.inspect('exogui', 'FRONTEND_URL')['FRONTEND_URL'],
                         'https://native.example.test')

    def test_shared_telemetry_file_and_empty_app_fallbacks(self):
        self.file.write_text('GRAFANA_OTLP_ENDPOINT=https://shared.example.test\n'
                             'GRAFANA_OTLP_USER=fixture-user\n'
                             'GRAFANA_OTLP_TOKEN=fixture-token\n'
                             'POSTHOG_HOST=https://events.example.test\n'
                             'POSTHOG_API_KEY=fixture-events\n'
                             'BIOTRON_ENV=staging\nLOG_LEVEL=debug\n'
                             'EXOGUI_GRAFANA_OTLP_TOKEN=\nEXOGUI_BIOTRON_ENV=\n')
        names = ['GRAFANA_OTLP_ENDPOINT', 'GRAFANA_OTLP_USER', 'GRAFANA_OTLP_TOKEN',
                 'POSTHOG_HOST', 'POSTHOG_API_KEY', 'BIOTRON_ENV', 'LOG_LEVEL']
        self.assertEqual(self.inspect('exogui', *names), dict(zip(names, [
            'https://shared.example.test', 'fixture-user', 'fixture-token',
            'https://events.example.test', 'fixture-events', 'staging', 'debug'])))
        self.env['GRAFANA_OTLP_ENDPOINT'] = 'https://exported.example.test'
        self.assertEqual(self.inspect('exogui', 'GRAFANA_OTLP_ENDPOINT')['GRAFANA_OTLP_ENDPOINT'],
                         'https://exported.example.test')

    def test_shared_shell_environment_and_app_telemetry_override(self):
        self.file.write_text('EXOGUI_BIOTRON_ENV=\n')
        self.env['BIOTRON_ENV'] = 'staging'
        self.assertEqual(self.inspect('exogui', 'BIOTRON_ENV')['BIOTRON_ENV'], 'staging')
        with self.file.open('a') as file:
            file.write('EXOGUI_BIOTRON_ENV=production\n')
        self.assertEqual(self.inspect('exogui', 'BIOTRON_ENV')['BIOTRON_ENV'], 'production')

    def test_native_sprinter_urls_are_selected_without_changing_compose_values(self):
        compose = 'postgresql://postgres:5432/biotron?schema=sprinter'
        native = 'postgresql://localhost:15432/biotron?schema=sprinter'
        self.file.write_text(f'SPRINTER_DATABASE_URL={compose}\n'
                             f'SPRINTER_MIGRATE_DATABASE_URL={compose}\n'
                             f'SPRINTER_NATIVE_DATABASE_URL={native}\n'
                             f'SPRINTER_NATIVE_MIGRATE_DATABASE_URL={native}\n')
        self.assertEqual(self.inspect('sprinter', 'DATABASE_URL', 'MIGRATE_DATABASE_URL',
                                     'SPRINTER_DATABASE_URL'),
                         {'DATABASE_URL': native, 'MIGRATE_DATABASE_URL': native,
                          'SPRINTER_DATABASE_URL': compose})
        self.env['DATABASE_URL'] = 'postgresql://override.example.test/biotron'
        self.assertEqual(self.inspect('sprinter', 'DATABASE_URL')['DATABASE_URL'],
                         self.env['DATABASE_URL'])
        del self.env['DATABASE_URL']
        with self.file.open('a') as file:
            file.write('SPRINTER_NATIVE_DATABASE_URL=\n')
        self.assertEqual(self.inspect('sprinter', 'DATABASE_URL')['DATABASE_URL'], compose)

    def test_sprinter_keeps_discord_flag_prefixed(self):
        self.assertEqual(self.inspect('sprinter', 'SPRINTER_DISCORD_ENABLED', 'DISCORD_ENABLED'),
                         {'SPRINTER_DISCORD_ENABLED': 'false', 'DISCORD_ENABLED': 'false'})

    def test_missing_file_does_not_start_child_or_print_secrets(self):
        self.env['BIOTRON_ENV_FILE'] = str(self.root / 'missing.env')
        result = self.run_command('exogui', 'touch', 'must-not-exist')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'must-not-exist').exists())
        self.assertNotIn('fixture-', result.stdout + result.stderr)

    def test_child_exit_status_is_preserved(self):
        result = self.run_command('biotron', 'python3', '-c', 'raise SystemExit(42)')
        self.assertEqual(result.returncode, 42)


if __name__ == '__main__':
    unittest.main()
