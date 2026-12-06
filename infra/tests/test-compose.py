#!/usr/bin/env python3
"""Exercise real Compose interpolation and launch selection, without a daemon."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
APPS = ('exogui', 'biotron', 'sprinter')
# The apps that own a database schema, each with its own DATABASE_URL.
DATABASE_APPS = ('sprinter',)
# Each app role's password, and every database password an instance needs.
ROLE_PASSWORDS = {f'{app.upper()}_DB_PASSWORD': f'pw-{app}' for app in DATABASE_APPS}
DATABASE_PASSWORDS = dict(POSTGRES_PASSWORD='fixture-db', SPRINTER_DB_PASSWORD='fixture-sprinter')


def database_url_parts(url):
    """Split a database URL, so that no test spells out one with a password,
    which secret scanners report."""
    parts = urlsplit(url)
    return (parts.scheme, parts.username, parts.password, f'{parts.hostname}:{parts.port}',
            parts.path, parts.query)


class RuntimeConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        paths = ['scripts/launch', 'scripts/with-env', '.env.example', 'docker-compose.yml', 'infra/database/compose.yml',
                 'infra/proxy/compose.yml',
                 'infra/no-host-ports.yml']
        paths += [f'apps/{app}/docker-compose.yml' for app in APPS]
        for path in paths:
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / path, dest)
        # Don't inherit user configuration or credentials into fixtures.
        self.env = {k: v for k, v in os.environ.items()
                    if k in ('PATH', 'HOME', 'DOCKER_CONFIG')}
        self.env.update(COMPOSE_DISABLE_ENV_FILE='true')

    def run_command(self, *args, success=True):
        result = subprocess.run(args, cwd=self.root, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def config(self, *args):
        return json.loads(self.run_command('docker', 'compose', *args,
                                          'config', '--format', 'json').stdout)

    def secrets(self):
        for app in DATABASE_APPS:
            self.env[f'{app.upper()}_DATABASE_URL'] = f'fixture-{app}'
        self.env.update(DATABASE_PASSWORDS)

    def test_no_env_files_required_to_parse_or_stop_web(self):
        services = self.config()['services']
        self.assertEqual(len(services), 8)
        # Canonical host ports differ from the containers' fixed listeners.
        ports = {'biotron-web': (5173, 80), 'exogui-web': (5174, 80),
                 'sprinter-web': (5175, 80), 'exogui-api': (8081, 8080),
                 'sprinter-bot': (8082, 8080)}
        for name, (host, target) in ports.items():
            binding = services[name]['ports'][0]
            self.assertEqual((binding['host_ip'], int(binding['published']), binding['target']),
                             ('127.0.0.1', host, target), name)
        self.assertNotIn(8080, [int(port['published']) for service in services.values()
                               for port in service.get('ports', [])])
        self.run_command('./scripts/launch', 'stop', 'web', '--dry-run')

    def test_database_and_public_config_are_isolated(self):
        self.secrets()
        self.env.update(EXOGUI_FRONTEND_URL='https://exogui.example.test',
                        SPRINTER_FRONTEND_URL='https://sprinter.example.test',
                        EXOGUI_WEB_PORT='15173', SPRINTER_WEB_PORT='15178')
        services = self.config()['services']
        for app in DATABASE_APPS:
            self.assertEqual(services[f'{app}-migrate']['environment']['DATABASE_URL'],
                             f'fixture-{app}')
        self.assertEqual(services['exogui-api']['environment']['FRONTEND_URL'],
                         'https://exogui.example.test')
        self.assertEqual(services['sprinter-bot']['environment']['FRONTEND_URL'],
                         'https://sprinter.example.test')
        self.assertEqual(services['exogui-web']['ports'][0]['published'], '15173')
        self.assertEqual(services['sprinter-web']['ports'][0]['published'], '15178')

    def test_every_frontend_and_postgres_has_a_health_check(self):
        # A deploy waits for health checks; the Go APIs, whose images have no
        # shell to probe with, must instead stay up unrestarted.
        services = self.config()['services']
        for name, service in services.items():
            if name.endswith('-web') or name == 'postgres':
                self.assertIn('healthcheck', service, name)

    def test_sprinter_log_level_uses_app_setting_then_shared_fallback(self):
        self.env.update(SPRINTER_LOG_LEVEL='debug', LOG_LEVEL='warn')
        self.assertEqual(self.config()['services']['sprinter-bot']['environment']['LOG_LEVEL'],
                         'debug')
        self.env['SPRINTER_LOG_LEVEL'] = ''
        self.assertEqual(self.config()['services']['sprinter-bot']['environment']['LOG_LEVEL'],
                         'warn')

    def test_shared_telemetry_and_literal_dollars_match_native_commands(self):
        file = self.root / '.env'
        file.write_text('GRAFANA_OTLP_ENDPOINT=https://shared.example.test\n'
                        "POSTHOG_API_KEY='fixture-$literal # value'\n"
                        'BIOTRON_ENV=staging\nLOG_LEVEL=debug\n'
                        'EXOGUI_GRAFANA_OTLP_ENDPOINT=\nSPRINTER_LOG_LEVEL=warn\n')
        services = self.config('--env-file', str(file))['services']
        names = ('GRAFANA_OTLP_ENDPOINT', 'POSTHOG_API_KEY', 'BIOTRON_ENV', 'LOG_LEVEL')
        for app, service in [('exogui', 'exogui-api'), ('sprinter', 'sprinter-bot')]:
            result = self.run_command('./scripts/with-env', app, 'python3', '-c',
                                      'import json,os; print(json.dumps(dict(os.environ)))')
            native = json.loads(result.stdout)
            for name in names:
                # Compose escapes literal dollars when serializing its model;
                # the running container receives the unescaped value.
                rendered = services[service]['environment'][name].replace('$$', '$')
                self.assertEqual(native[name], rendered,
                                 (app, name))

    def test_launch_accepts_injected_values(self):
        self.secrets()
        result = self.run_command('./scripts/launch', 'web', '--dry-run')
        self.assertIn('sprinter-migrate', result.stdout)
        self.assertNotIn('fixture-', result.stdout)

    def test_launch_fails_for_missing_selected_credentials(self):
        self.run_command('./scripts/launch', 'web', '--dry-run', success=False)
        self.secrets()
        del self.env['SPRINTER_DATABASE_URL']
        self.run_command('./scripts/launch', 'web', '--dry-run', success=False)

    def test_every_app_migrates_through_the_one_migrate_image(self):
        services = self.config()['services']
        migrates = sorted(name for name in services if name.endswith('-migrate'))
        self.assertEqual(migrates, sorted(f'{app}-migrate' for app in DATABASE_APPS))
        for app in DATABASE_APPS:
            service = services[f'{app}-migrate']
            self.assertEqual(service['image'], 'biotron-migrate:local')
            self.assertEqual(service['build']['dockerfile'], 'infra/database/migration-runner/Dockerfile')
            self.assertEqual(service['command'], [app])

    def test_exogui_needs_no_database(self):
        services = self.config()['services']
        self.assertNotIn('exogui-migrate', services)
        self.assertNotIn('DATABASE_URL', services['exogui-api']['environment'])
        args = [f'--no-{app}' for app in APPS if app != 'exogui']
        result = self.run_command('./scripts/launch', 'web', '--dry-run', *args)
        self.assertIn('exogui-api', result.stdout)

    def test_excluded_apps_do_not_need_secrets(self):
        args = [f'--no-{app}' for app in APPS if app != 'biotron']
        result = self.run_command('./scripts/launch', 'web', '--dry-run', *args)
        self.assertIn('biotron-web', result.stdout)
        self.assertNotIn('sprinter-bot', result.stdout)

    def test_only_root_file_is_loaded_and_exported_values_win(self):
        for path in ('infra/.env', 'apps/sprinter/.env'):
            (self.root / path).write_text('DATABASE_URL=fixture-local\nSPRINTER_DATABASE_URL=fixture-local\n')
        (self.root / '.env').write_text('SPRINTER_DATABASE_URL=fixture-root\n')
        self.env.pop('COMPOSE_DISABLE_ENV_FILE')
        self.env['SPRINTER_ENV_FILE'] = str(self.root / 'apps/sprinter/.env')
        args = [f'--no-{app}' for app in APPS if app != 'sprinter']
        self.run_command('./scripts/launch', 'web', '--dry-run', *args)
        services = self.config('--env-file', str(self.root / '.env'))['services']
        self.assertEqual(services['sprinter-bot']['environment']['DATABASE_URL'], 'fixture-root')
        self.env['SPRINTER_DATABASE_URL'] = 'fixture-injected'
        services = self.config('--env-file', str(self.root / '.env'))['services']
        self.assertEqual(services['sprinter-bot']['environment']['DATABASE_URL'], 'fixture-injected')
        result = self.run_command('./scripts/launch', 'web', '--dry-run', *args)
        self.assertNotIn('fixture-', result.stdout)

    def test_edge_uses_environment_backed_tunnel_secret(self):
        self.env.update(EDGE_SITES='prod=example.test', CLOUDFLARE_TUNNEL_TOKEN='fixture-tunnel')
        config = self.config('-f', 'infra/proxy/compose.yml', '--env-file', '/dev/null')
        self.assertEqual(config['secrets']['cloudflare_tunnel_token']['environment'],
                         'CLOUDFLARE_TUNNEL_TOKEN')
        self.assertNotIn('CLOUDFLARE_TUNNEL_TOKEN',
                         config['services']['cloudflared'].get('environment', {}))

    def test_edge_ignores_legacy_env_files(self):
        path = self.root / 'infra/proxy/.env'
        path.write_text('EDGE_SITES=prod=must-not-load.example.test\n')
        self.env['EDGE_ENV_FILE'] = str(path)
        self.env['EDGE_SITES'] = 'staging=staging.example.test'
        result = self.run_command('./scripts/launch', 'edge', '--no-tunnel', '--dry-run')
        self.assertIn('biotron-staging', result.stdout)
        self.assertNotIn('biotron-prod', result.stdout)

    def test_edge_is_its_own_project(self):
        self.env.update(POSTGRES_PASSWORD='fixture-db', SPRINTER_READER_PASSWORD='fixture-reader')
        infra = self.config('-f', 'infra/database/compose.yml', '--env-file', '/dev/null')
        self.assertEqual(sorted(infra['services']), ['postgres', 'postgres-roles'])
        self.env['EDGE_SITES'] = 'local=localhost'
        result = self.run_command('./scripts/launch', 'edge', '--no-tunnel', '--dry-run')
        self.assertIn('infra/proxy/compose.yml', result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith('up -d nginx'), result.stdout)
        self.run_command('./scripts/launch', 'infra', '--no-tunnel', '--dry-run', success=False)

    def test_edge_joins_each_instance_network_and_no_other(self):
        self.env['EDGE_SITES'] = 'staging=staging.example.test prod=example.test'
        result = self.run_command('./scripts/launch', 'edge', '--dry-run')
        # Each instance network has a fixed subnet, with the edge at .2.
        self.assertIn('docker network create biotron-staging --subnet 10.213.1.0/24 '
                      '--ip-range 10.213.1.128/25 --gateway 10.213.1.1', result.stdout)
        self.assertIn('docker network create biotron-prod --subnet 10.213.2.0/24', result.stdout)
        self.assertNotIn('create biotron ', result.stdout)
        self.assertIn('# override:         ipv4_address: 10.213.1.2', result.stdout)
        self.assertIn('# override:         ipv4_address: 10.213.2.2', result.stdout)
        self.env['EDGE_SITES'] = 'Prod=example.test'
        self.run_command('./scripts/launch', 'edge', '--dry-run', success=False)

    def test_backends_trust_only_the_edge_to_name_the_client(self):
        # ./scripts/launch sets BIOTRON_EDGE_ADDRESS to the edge's address on the instance's
        # network, the one in the edge override above; a laptop's is the default.
        for address in (None, '10.213.2.2'):
            if address:
                self.env['BIOTRON_EDGE_ADDRESS'] = address
            services = self.config()['services']
            for service in ('sprinter-bot',):
                self.assertNotIn('TRUSTED_PROXIES', services[service]['environment'])
        for path in ('apps/exogui/docker-compose.yml', 'apps/sprinter/docker-compose.yml'):
            self.assertNotIn('172.16.0.0/12', (ROOT / path).read_text(), path)
        self.env['EDGE_SITES'] = 'prod=example.test'
        edge = self.config('-f', 'infra/proxy/compose.yml', '--env-file', '/dev/null')
        self.assertEqual(edge['networks']['edge']['ipam']['config'], [{'subnet': '10.213.255.0/29'}])
        self.assertEqual(edge['services']['nginx']['environment']['EDGE_SUBNET'], '10.213.255.0/29')

    def test_apps_carry_instance_qualified_aliases_for_the_edge(self):
        edge_targets = {'biotron-web', 'exogui-api', 'exogui-web', 'sprinter', 'sprinter-web'}
        for instance in (None, 'staging'):
            if instance:
                self.env['BIOTRON_INSTANCE'] = instance
            prefix = instance or 'local'
            aliases = set()
            for service in self.config()['services'].values():
                for net in (service.get('networks') or {}).values():
                    aliases.update((net or {}).get('aliases') or [])
            self.assertTrue({f'{prefix}-{name}' for name in edge_targets} <= aliases)
        # Every upstream the edge names is one of those aliases.
        template = (ROOT / 'infra/proxy/routes.conf.template').read_text()
        upstreams = set(re.findall(r'http://\$\{INSTANCE\}-([a-z-]+):', template))
        self.assertEqual(upstreams, edge_targets)

    def test_every_server_of_an_instance_can_turn_crawlers_away(self):
        template = (ROOT / 'infra/proxy/routes.conf.template').read_text()
        servers = template.count('\nserver {')
        self.assertEqual(template.count('    ${ROBOTS}\n'), servers)
        nginx_conf = (ROOT / 'infra/proxy/nginx.conf').read_text()
        self.assertIn('add_header X-Robots-Tag $robots_tag always;', nginx_conf)
        snippet = (ROOT / 'infra/proxy/includes/robots-noindex.conf').read_text()
        self.assertIn('Disallow: /', snippet)

    def test_local_project_keeps_its_names(self):
        config = self.config()
        self.assertEqual(config['name'], 'biotron')
        self.assertEqual(config['networks']['biotron']['name'], 'biotron')
        self.assertEqual(config['volumes']['postgres-data']['name'],
                         'biotron-infrastructure_postgres-data')

    def test_instances_get_their_own_project_network_and_volumes(self):
        self.env.update(BIOTRON_INSTANCE='staging', BIOTRON_NETWORK='biotron-staging')
        config = self.config('-p', 'biotron-staging')
        self.assertEqual(config['name'], 'biotron-staging')
        self.assertEqual({net['name'] for net in config['networks'].values()},
                         {'biotron-staging'})
        self.assertEqual({vol['name'] for vol in config['volumes'].values()},
                         {'biotron-staging_postgres-data'})
        for service in config['services'].values():
            self.assertNotIn('container_name', service)

    def test_launch_runs_an_instance_as_its_own_project(self):
        self.secrets()
        result = self.run_command('./scripts/launch', 'all', '--instance', 'prod', '--dry-run')
        self.assertIn('docker network create biotron-prod', result.stdout)
        ups = [line for line in result.stdout.splitlines() if ' up ' in line]
        self.assertEqual(len(ups), 2, result.stdout)
        self.assertTrue(all('-p biotron-prod' in line for line in ups), result.stdout)
        self.assertTrue(ups[0].endswith('up -d postgres postgres-roles'), ups[0])
        self.assertNotIn('postgres', ups[1])

    def test_named_instances_publish_no_host_ports(self):
        local = self.config()['services']
        self.assertTrue(any(service.get('ports') for service in local.values()))
        self.env.update(BIOTRON_INSTANCE='staging', BIOTRON_NETWORK='biotron-staging')
        config = self.config('-p', 'biotron-staging', '-f', 'docker-compose.yml',
                             '-f', 'infra/no-host-ports.yml')
        self.assertEqual(sorted(config['services']), sorted(local))
        for name, service in config['services'].items():
            self.assertFalse(service.get('ports'), name)
        self.secrets()
        result = self.run_command('./scripts/launch', 'web', '--instance', 'staging', '--dry-run')
        self.assertIn('-f infra/no-host-ports.yml', result.stdout)

    def test_pull_deploys_tagged_images_without_building(self):
        self.secrets()
        args = ('./scripts/launch', 'all', '--instance', 'staging', '--pull', '--dry-run')
        self.run_command(*args, success=False)
        self.env.update(IMAGE_REGISTRY='ghcr.io/biotrondesignteam/', IMAGE_TAG='0' * 40)
        lines = self.run_command(*args).stdout.splitlines()
        pulls = [line for line in lines if ' pull ' in line]
        ups = [line for line in lines if ' up ' in line]
        self.assertEqual(len(pulls), 2)
        self.assertEqual(len(ups), 2)
        for line in ups:
            self.assertIn('--no-build', line)
            self.assertIn('--remove-orphans', line)
            self.assertNotIn('--build ', line)
        self.assertLess(lines.index(pulls[0]), lines.index(ups[0]))
        self.run_command('./scripts/launch', 'web', '--pull', '--build', '--dry-run', success=False)

    def test_launch_rejects_bad_or_shared_instance_names(self):
        for name in ('Prod', 'edge', 'secrets', 'a-b', ''):
            self.run_command('./scripts/launch', 'web', '--instance', name, '--dry-run', success=False)
        self.run_command('./scripts/launch', 'edge', '--instance', 'prod', '--dry-run', success=False)

    def test_infra_needs_database_passwords(self):
        self.run_command('./scripts/launch', 'infra', '--dry-run', success=False)
        self.env.update(POSTGRES_PASSWORD='fixture-db', SPRINTER_READER_PASSWORD='fixture-reader')
        # Every environment must supply the app role's password.
        self.run_command('./scripts/launch', 'infra', '--dry-run', success=False)
        self.run_command('./scripts/launch', 'infra', '--dry-run', success=False)
        self.env.update(DATABASE_PASSWORDS)
        self.run_command('./scripts/launch', 'infra', '--dry-run')

    def test_migrations_run_as_the_owner_after_the_roles(self):
        self.env.update(SPRINTER_DATABASE_URL='fixture-app', SPRINTER_MIGRATE_DATABASE_URL='fixture-owner')
        services = self.config()['services']
        self.assertEqual(services['sprinter-migrate']['environment']['DATABASE_URL'], 'fixture-owner')
        self.assertEqual(services['sprinter-bot']['environment']['DATABASE_URL'], 'fixture-app')
        for app in DATABASE_APPS:
            self.assertEqual(services[f'{app}-migrate']['depends_on']['postgres-roles']['condition'],
                             'service_completed_successfully')
        self.assertEqual(services['postgres-roles']['depends_on']['postgres']['condition'],
                         'service_healthy')
        # Without a separate owner URL, a laptop's single DATABASE_URL serves both.
        del self.env['SPRINTER_MIGRATE_DATABASE_URL']
        services = self.config()['services']
        self.assertEqual(services['sprinter-migrate']['environment']['DATABASE_URL'], 'fixture-app')

    def test_external_file_supplies_pull_and_edge_configuration(self):
        file = self.root / 'external.env'
        file.write_text('POSTGRES_PASSWORD=fixture-owner\n'
                        'SPRINTER_DB_PASSWORD=fixture-app\n'
                        'SPRINTER_DATABASE_URL=fixture-url\n'
                        'IMAGE_REGISTRY=example.test/biotron-\nIMAGE_TAG=fixture-build\n'
                        "EDGE_SITES='staging=staging.example.test:noindex'\n")
        self.env['BIOTRON_ENV_FILE'] = str(file)
        result = self.run_command('./scripts/launch', 'all', '--pull', '--dry-run')
        self.assertIn('--no-build', result.stdout)
        self.assertNotIn('fixture-', result.stdout)
        result = self.run_command('./scripts/launch', 'edge', '--no-tunnel', '--dry-run')
        self.assertIn('biotron-staging', result.stdout)
        self.run_command('./scripts/launch', 'status', '--env-file', 'missing.env',
                         '--dry-run', success=False)
        self.run_command('./scripts/launch', 'web', '--env-file', str(file), '--dry-run')

    def test_template_covers_primary_compose_settings(self):
        template = (ROOT / '.env.example').read_text()
        keys = set(re.findall(r'^([A-Z][A-Z0-9_]*)=', template, re.MULTILINE))
        automatic = {'BIOTRON_NETWORK', 'BIOTRON_INSTANCE'}
        for path in ['infra/database/compose.yml', 'infra/proxy/compose.yml',
                     *(f'apps/{app}/docker-compose.yml' for app in APPS)]:
            for line in (ROOT / path).read_text().splitlines():
                if line.lstrip().startswith('#'):
                    continue
                match = re.search(r'(?<!\$)\$\{([A-Z][A-Z0-9_]*)', line)
                if match:
                    self.assertIn(match[1], keys | automatic, (path, match[1]))

if __name__ == '__main__':
    unittest.main()
