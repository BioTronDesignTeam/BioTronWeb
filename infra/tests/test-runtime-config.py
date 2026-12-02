#!/usr/bin/env python3
"""Exercise real Compose interpolation and launch selection, without a daemon."""
import base64
import hashlib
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
        paths = ['scripts/launch', 'scripts/with-secrets', 'docker-compose.yml', 'infra/docker-compose.yml',
                 'infra/edge/docker-compose.yml', 'infra/infisical/docker-compose.yml',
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
            self.assertEqual(service['build']['dockerfile'], 'infra/migrate/Dockerfile')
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

    def test_dotenv_files_and_legacy_file_selectors_are_ignored(self):
        for path in ('.env', 'infra/.env', 'apps/sprinter/.env'):
            (self.root / path).write_text('DATABASE_URL=fixture-local\nSPRINTER_DATABASE_URL=fixture-local\n')
        self.env.pop('COMPOSE_DISABLE_ENV_FILE')
        self.env['SPRINTER_ENV_FILE'] = str(self.root / 'apps/sprinter/.env')
        args = [f'--no-{app}' for app in APPS if app != 'sprinter']
        self.run_command('./scripts/launch', 'web', '--dry-run', *args,
                         success=False)
        self.env['SPRINTER_DATABASE_URL'] = 'fixture-injected'
        result = self.run_command('./scripts/launch', 'web', '--dry-run', *args)
        self.assertNotIn('fixture-', result.stdout)

    def test_edge_uses_environment_backed_tunnel_secret(self):
        self.env.update(EDGE_SITES='prod=example.test', CLOUDFLARE_TUNNEL_TOKEN='fixture-tunnel')
        config = self.config('-f', 'infra/edge/docker-compose.yml', '--env-file', '/dev/null')
        self.assertEqual(config['secrets']['cloudflare_tunnel_token']['environment'],
                         'CLOUDFLARE_TUNNEL_TOKEN')
        self.assertNotIn('CLOUDFLARE_TUNNEL_TOKEN',
                         config['services']['cloudflared'].get('environment', {}))

    def test_edge_ignores_legacy_env_files(self):
        path = self.root / 'infra/edge/.env'
        path.write_text('EDGE_SITES=prod=must-not-load.example.test\n')
        self.env['EDGE_ENV_FILE'] = str(path)
        self.env['EDGE_SITES'] = 'staging=staging.example.test'
        result = self.run_command('./scripts/launch', 'edge', '--no-tunnel', '--dry-run')
        self.assertIn('biotron-staging', result.stdout)
        self.assertNotIn('biotron-prod', result.stdout)

    def test_edge_is_its_own_project(self):
        self.env.update(POSTGRES_PASSWORD='fixture-db', SPRINTER_READER_PASSWORD='fixture-reader')
        infra = self.config('-f', 'infra/docker-compose.yml', '--env-file', '/dev/null')
        self.assertEqual(sorted(infra['services']), ['postgres', 'postgres-roles'])
        self.env['EDGE_SITES'] = 'local=localhost'
        result = self.run_command('./scripts/launch', 'edge', '--no-tunnel', '--dry-run')
        self.assertIn('infra/edge/docker-compose.yml', result.stdout)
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
        edge = self.config('-f', 'infra/edge/docker-compose.yml', '--env-file', '/dev/null')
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
        template = (ROOT / 'infra/nginx/sites/site.conf.template').read_text()
        upstreams = set(re.findall(r'http://\$\{INSTANCE\}-([a-z-]+):', template))
        self.assertEqual(upstreams, edge_targets)

    def test_every_server_of_an_instance_can_turn_crawlers_away(self):
        template = (ROOT / 'infra/nginx/sites/site.conf.template').read_text()
        servers = template.count('\nserver {')
        self.assertEqual(template.count('    ${ROBOTS}\n'), servers)
        nginx_conf = (ROOT / 'infra/nginx/nginx.conf').read_text()
        self.assertIn('add_header X-Robots-Tag $robots_tag always;', nginx_conf)
        snippet = (ROOT / 'infra/nginx/snippets/robots-noindex.conf').read_text()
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

    def test_infisical_is_independent_and_loopback_only(self):
        self.env.update(ENCRYPTION_KEY='fixture-key', AUTH_SECRET='fixture-auth',
                        INFISICAL_DB_PASSWORD='fixture-db')
        config = self.config('-f', 'infra/infisical/docker-compose.yml',
                             '--env-file', '/dev/null')
        self.assertEqual(config['name'], 'biotron-secrets')
        self.assertNotIn('biotron', config['networks'])
        self.assertEqual(config['services']['infisical']['ports'][0]['host_ip'],
                         '127.0.0.1')
        self.assertNotIn('ports', config['services']['db'])
        self.assertNotIn('ports', config['services']['redis'])
        self.assertEqual(config['volumes']['postgres-data']['name'],
                         'biotron-secrets_postgres-data')
        self.assertNotIn('infisical', self.config()['services'])
        (self.root / 'bootstrap.env').write_text(
            'ENCRYPTION_KEY=fixture-key\nAUTH_SECRET=fixture-auth\n'
            'INFISICAL_DB_PASSWORD=fixture-db\n')
        self.env['INFISICAL_BOOTSTRAP_FILE'] = str(self.root / 'bootstrap.env')
        result = self.run_command('./scripts/launch', 'secrets', '--dry-run')
        self.assertIn('infra/infisical/docker-compose.yml', result.stdout)
        self.run_command('./scripts/launch', 'stop', 'secrets', '--dry-run')


class DatabaseGrantTests(unittest.TestCase):
    """The role scripts and the grants the migrate image makes agree."""

    def test_retired_services_have_no_source_or_reader_role(self):
        for name in ('auth', 'calendar'):
            self.assertFalse((ROOT / 'apps' / name).exists())
        self.assertFalse((ROOT / 'infra/postgres/init/10-sprinter-reader.sh').exists())

    def test_every_app_with_a_schema_has_its_grants_file(self):
        for app in DATABASE_APPS:
            sql = (ROOT / f'infra/migrate/grants/{app}.sql').read_text()
            self.assertIn(f"rolname = '{app}_app'", sql)


class ContentSecurityPolicyTests(unittest.TestCase):
    """The edge's enforced CSP allows exactly the inline scripts the apps ship."""

    def policy(self):
        template = (ROOT / 'infra/nginx/sites/csp.template').read_text()
        line = '\n'.join(l for l in template.splitlines() if l and not l.startswith('#'))
        return dict((d.split()[0], d.split()[1:]) for d in line.split('; '))

    def test_every_inline_script_matches_a_hash_in_the_policy(self):
        script_src = self.policy()['script-src']
        self.assertNotIn("'unsafe-inline'", script_src)
        allowed = {s[len("'sha256-"):-1] for s in script_src if s.startswith("'sha256-")}
        pages = sorted(ROOT.glob('apps/*/frontend/index.html'))
        self.assertEqual(len(pages), 3)
        found = set()
        for page in pages:
            html = page.read_bytes()
            for attributes, body in re.findall(rb'<script([^>]*)>(.*?)</script>', html, re.S):
                if b'src=' in attributes:
                    continue
                digest = base64.b64encode(hashlib.sha256(body).digest()).decode()
                self.assertIn(digest, allowed, f'{page.relative_to(ROOT)}: an inline script '
                              'whose hash is not in infra/nginx/sites/csp.template')
                found.add(digest)
        # No stale hash stays behind to allow a script nobody ships.
        self.assertEqual(found, allowed)

    def test_violations_are_reported_to_the_edge(self):
        policy = self.policy()
        self.assertEqual(policy['report-uri'], ['/_edge/csp-report'])
        self.assertEqual(policy['report-to'], ['csp'])
        nginx_conf = (ROOT / 'infra/nginx/nginx.conf').read_text()
        self.assertIn("add_header Content-Security-Policy $csp_policy always;", nginx_conf)
        self.assertIn('Reporting-Endpoints \'csp="/_edge/csp-report"\'', nginx_conf)
        self.assertNotIn('Report-Only $', nginx_conf)


class LineEndingTests(unittest.TestCase):
    """Scripts and the files hashed or copied into images stay LF."""

    def tracked(self):
        result = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True,
                                check=True)
        return [name for name in result.stdout.decode().split('\0') if name]

    def eol(self, paths):
        result = subprocess.run(['git', 'check-attr', '-z', 'eol', '--stdin'], cwd=ROOT,
                                input='\0'.join(paths).encode(), capture_output=True,
                                check=True)
        fields = result.stdout.decode().split('\0')
        return {fields[i]: fields[i + 2] for i in range(0, len(fields) - 2, 3)}

    @unittest.skipUnless(shutil.which('git') and (ROOT / '.git').exists(), 'not a git checkout')
    def test_every_script_and_html_file_is_lf(self):
        wanted = []
        for name in self.tracked():
            path = ROOT / name
            if path.is_symlink() or not path.is_file():
                continue
            if name.endswith(('.sh', '.html', '.conf', '.template')):
                wanted.append(name)
                continue
            with path.open('rb') as handle:
                if handle.read(2) == b'#!':
                    wanted.append(name)
        self.assertIn('scripts/launch', wanted)
        eol = self.eol(wanted)
        self.assertEqual([name for name in wanted if eol.get(name) != 'lf'], [])


if __name__ == '__main__':
    unittest.main()
