"""Manage only the ephemeral Compose project allocated to a DAST run."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]


def context():
    project = os.environ.get('COMPOSE_PROJECT_NAME', '')
    if not re.fullmatch(r'pfs-dast-[a-z0-9]+(?:-[a-z0-9]+)*', project):
        raise ValueError('COMPOSE_PROJECT_NAME must identify a dedicated pfs-dast-* run')
    environment = {k: v for k, v in os.environ.items() if not k.startswith('COMPOSE_')}
    environment.update(COMPOSE_PROJECT_NAME=project, COMPOSE_IMAGE_TAG=project,
                       COMPOSE_DISABLE_ENV_FILE='true', FRONTEND_PORT='0',
                       COMPOSE_MONGO_URI='mongodb://mongo:27017/',
                       CORS_ORIGINS='http://frontend:3000')
    command = ['docker', 'compose', '--project-name', project,
               '--file', str(ROOT / 'docker-compose.yml'), '--env-file', os.devnull]
    return project, environment, command


def run(command, environment, capture=False):
    return subprocess.run(command, cwd=ROOT, env=environment, check=True,
                          stdout=subprocess.PIPE if capture else None, text=True)


def wait_frontend(base, timeout=60):
    expected = {'/': None, '/api/auth/health': 'auth_service',
                '/api/task/health': 'task_service'}
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            for path, service in expected.items():
                with urllib.request.urlopen(base + path, timeout=5) as response:
                    if response.status != 200:
                        raise ValueError('Frontend readiness requires HTTP 200')
                    body = response.read()
                    if service and json.loads(body) != {'status': 'ok', 'service': service}:
                        raise ValueError('Unexpected API health response through frontend')
                    if not body:
                        raise ValueError('Empty frontend response')
            return list(expected)
        except (OSError, ValueError, urllib.error.URLError) as error:
            last_error = error
            time.sleep(1)
    raise RuntimeError('Frontend and both API proxies did not become ready') from last_error


def execute(action):
    project, environment, compose = context()
    report = ROOT / 'dast-report'
    report.mkdir(exist_ok=True)
    if action == 'up':
        # Build the shared backend before task (pull_policy: never) can start.
        run([*compose, 'pull', 'mongo'], environment)
        run([*compose, 'build', 'auth', 'frontend'], environment)
        run([*compose, 'up', '-d', '--no-build', '--pull', 'never', '--wait',
             '--wait-timeout', '180'], environment)
        address = run([*compose, 'port', 'frontend', '3000'], environment, True).stdout.strip()
        if not re.fullmatch(r'127\.0\.0\.1:[0-9]+', address):
            raise ValueError('Expected a dedicated loopback frontend port')
        paths = wait_frontend('http://' + address)
        (report / 'readiness.json').write_text(json.dumps(
            {'project': project, 'target': 'http://frontend:3000',
             'checked_frontend_paths': paths}, indent=2) + '\n', encoding='utf-8')
    elif action == 'logs':
        (report / 'compose-status.json').write_text(
            run([*compose, 'ps', '--all', '--format', 'json'], environment, True).stdout,
            encoding='utf-8')
        (report / 'compose.log').write_text(
            run([*compose, 'logs', '--no-color', '--timestamps'], environment, True).stdout,
            encoding='utf-8')
    elif action == 'down':
        # A cancelled docker client may leave ZAP running. Only our explicit
        # per-run label is eligible for removal; never prune the Docker host.
        try:
            ids = run(['docker', 'ps', '--all', '--quiet', '--filter',
                       'label=pfs.dast.project=' + project], environment, True).stdout.split()
            for identifier in ids:
                run(['docker', 'rm', '--force', identifier], environment)
        finally:
            if os.environ.get('SCAN_MODE') == 'local':
                run([*compose, 'down', '--volumes', '--remove-orphans', '--timeout', '20'],
                    environment)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['up', 'logs', 'down'])
    execute(parser.parse_args().action)
