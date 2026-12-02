#!/usr/bin/env python3
"""Run the real Postgres image, the role scripts, and the migrate image, and
check what each database role can and cannot do. Needs a Docker daemon; the
containers, network, and image it makes are removed at the end.

    python3 infra/tests/test-database-permissions.py
"""
import os
from pathlib import Path
import re
import subprocess
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[2]
DATABASE_APPS = {'sprinter': 'sprinter'}
# A table of each schema, to read as each role.
TABLES = {'sprinter': 'sprinter.guards', 'private': 'private.secret'}
OWNER_PASSWORD = 'owner' + uuid.uuid4().hex
PASSWORDS = {f'{app.upper()}_DB_PASSWORD': f'{app}{uuid.uuid4().hex}' for app in DATABASE_APPS}


def docker(*args, check=True, input=None):
    return subprocess.run(['docker', *args], capture_output=True, text=True, check=check,
                          input=input)


def docker_available():
    try:
        return docker('info', check=False).returncode == 0
    except FileNotFoundError:
        return False


def postgres_image():
    compose = (ROOT / 'infra/database/compose.yml').read_text()
    return re.search(r'image: (postgres:\S+)', compose).group(1)


@unittest.skipUnless(docker_available(), 'needs a Docker daemon')
class DatabaseRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = 'biotron-roles-test-' + uuid.uuid4().hex[:8]
        cls.image = postgres_image()
        # BIOTRON_MIGRATE_IMAGE names an image built already, such as CI's.
        cls.prebuilt = os.environ.get('BIOTRON_MIGRATE_IMAGE', '')
        cls.migrate_image = cls.prebuilt or f'{cls.name}-migrate'
        cls.env = {'POSTGRES_USER': 'biotron', 'POSTGRES_DB': 'biotron',
                   'POSTGRES_PASSWORD': OWNER_PASSWORD, **PASSWORDS}
        docker('network', 'create', cls.name)
        try:
            cls.start_postgres()
            cls.run_roles()
            cls.sql("biotron", OWNER_PASSWORD, "CREATE SCHEMA private; CREATE TABLE private.secret (x int)")
            if not cls.prebuilt:
                docker('build', '-q', '-t', cls.migrate_image, '-f', str(ROOT / 'infra/database/migration-runner/Dockerfile'),
                       str(ROOT))
            for app in DATABASE_APPS:
                cls.migrate(app)
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        docker('rm', '-f', '-v', f'{cls.name}-pg', check=False)
        docker('network', 'rm', cls.name, check=False)
        if not cls.prebuilt:
            docker('image', 'rm', '-f', cls.migrate_image, check=False)

    @classmethod
    def env_args(cls, **extra):
        args = []
        for key, value in {**cls.env, **extra}.items():
            args += ['-e', f'{key}={value}']
        return args

    @classmethod
    def copy_role_initializer(cls, container, destination):
        # Copied rather than bind-mounted, so the test also works when the
        # Docker daemon cannot see this checkout's path.
        docker('cp', str(ROOT / 'infra/database/initialize-roles.sh'), f'{container}:{destination}')

    @classmethod
    def start_postgres(cls):
        container = f'{cls.name}-pg'
        docker('create', '--name', container, '--network', cls.name, '--network-alias', 'postgres',
               *cls.env_args(), cls.image)
        cls.copy_role_initializer(container, '/docker-entrypoint-initdb.d/initialize-roles.sh')
        docker('start', container)
        cls.address = docker('inspect', '--format',
                             '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',
                             container).stdout.strip()
        # Ready over TCP only once the init scripts are done, as the
        # healthcheck in infra/database/compose.yml asks.
        for _ in range(120):
            if docker('exec', container, 'pg_isready', '-q', '-h', '127.0.0.1', '-U', 'biotron',
                      check=False).returncode == 0:
                return
            subprocess.run(['sleep', '1'], check=True)
        raise AssertionError(docker('logs', container, check=False).stderr)

    @classmethod
    def run_roles(cls, **extra):
        """What the postgres-roles service does on every start."""
        container = f'{cls.name}-roles-{uuid.uuid4().hex[:6]}'
        docker('create', '--name', container, '--network', cls.name,
               *cls.env_args(PGHOST='postgres', PGPASSWORD=OWNER_PASSWORD, **extra),
               '--entrypoint', 'bash', cls.image, '-ec',
               'bash /initialize-roles.sh')
        try:
            cls.copy_role_initializer(container, '/initialize-roles.sh')
            result = docker('start', '-a', container, check=False)
            if result.returncode != 0:
                raise AssertionError(result.stdout + result.stderr)
        finally:
            docker('rm', '-f', '-v', container, check=False)

    @classmethod
    def migrate(cls, app, *args, check=True):
        url = f'postgresql://biotron:{OWNER_PASSWORD}@postgres:5432/biotron?schema={DATABASE_APPS.get(app, "x")}'
        return docker('run', '--rm', '--network', cls.name, '-e', f'DATABASE_URL={url}',
                      cls.migrate_image, app, *args, check=check)

    @classmethod
    def sql(cls, role, password, statement):
        """Runs one statement as a role, with password auth. The image trusts
        connections from 127.0.0.1, so it connects to the container's own
        address on the test network, as an app does."""
        return docker('exec', '-e', f'PGPASSWORD={password}', f'{cls.name}-pg', 'psql', '-h',
                      cls.address, '-U', role, '-d', 'biotron', '-v', 'ON_ERROR_STOP=1', '-XAtc',
                      statement, check=False)

    def as_app(self, app, statement):
        return self.sql(f'{app}_app', PASSWORDS[f'{app.upper()}_DB_PASSWORD'], statement)

    def assertAllowed(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)

    def assertRefused(self, result, reason='permission denied'):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(reason, result.stderr)

    def test_each_app_reads_and_writes_only_its_own_schema(self):
        for app, schema in DATABASE_APPS.items():
            with self.subTest(app=app):
                self.assertAllowed(self.as_app(app, f'SELECT count(*) FROM {TABLES[schema]}'))
                for other, table in TABLES.items():
                    if other != schema:
                        self.assertRefused(self.as_app(app, f'SELECT count(*) FROM {table}'))

    def test_an_app_writes_rows_but_changes_no_schema(self):
        self.assertAllowed(self.as_app(
            'sprinter', "INSERT INTO sprinter.guards (subject, guild_id, updated_at) "
                        "VALUES ('roles-test', '0', now()) RETURNING 1"))
        self.assertAllowed(self.as_app('sprinter', "DELETE FROM sprinter.guards "
                                                   "WHERE subject = 'roles-test'"))
        self.assertRefused(self.as_app('sprinter', 'CREATE TABLE sprinter.extra (x int)'))
        self.assertRefused(self.as_app('sprinter', 'DROP TABLE sprinter.guards'),
                           'must be owner')
        self.assertRefused(self.as_app('sprinter', 'UPDATE sprinter._prisma_migrations SET logs = NULL'))
        self.assertRefused(self.as_app('sprinter', 'CREATE TEMP TABLE t (x int)'))

    def test_no_app_role_is_a_superuser_or_runs_programs(self):
        for app in DATABASE_APPS:
            with self.subTest(app=app):
                result = self.as_app(app, f"SELECT rolsuper OR rolcreaterole OR rolcreatedb "
                                          f"FROM pg_roles WHERE rolname = '{app}_app'")
                self.assertEqual(result.stdout.strip(), 'f', result.stderr)
                self.assertRefused(self.as_app(app, "COPY (SELECT 1) TO PROGRAM 'id'"))

    def test_rerunning_the_roles_is_idempotent_and_rotates_passwords(self):
        rotated = 'sprinter' + uuid.uuid4().hex
        self.run_roles(SPRINTER_DB_PASSWORD=rotated)
        try:
            self.assertAllowed(self.sql('sprinter_app', rotated, 'SELECT 1'))
            self.assertRefused(self.as_app('sprinter', 'SELECT 1'), 'password authentication failed')
        finally:
            self.run_roles()
        self.assertAllowed(self.as_app('sprinter', 'SELECT count(*) FROM sprinter.guards'))

    def test_a_migration_rerun_keeps_every_grant(self):
        self.migrate('sprinter')
        self.assertAllowed(self.as_app('sprinter', 'SELECT count(*) FROM sprinter.guards'))

    def test_migrate_refuses_a_bad_app_name(self):
        for app, message in (('../x', 'usage: migrate'), ('nope', 'has no prisma/schema.prisma')):
            result = self.migrate(app, check=False)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn(message, result.stderr)


class DatabaseGrantTests(unittest.TestCase):
    """The role scripts and the grants the migrate image makes agree."""

    def test_retired_services_have_no_source_or_reader_role(self):
        for name in ('auth', 'calendar'):
            self.assertFalse((ROOT / 'apps' / name).exists())
        self.assertFalse((ROOT / 'infra/database/initialize-reader.sh').exists())

    def test_every_app_with_a_schema_has_its_grants_file(self):
        for app in DATABASE_APPS:
            sql = (ROOT / f'infra/database/migration-runner/grants/{app}.sql').read_text()
            self.assertIn(f"rolname = '{app}_app'", sql)


if __name__ == '__main__':
    unittest.main()
