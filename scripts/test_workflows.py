"""Offline workflow regression checks. Requires PyYAML, bash and jq in PATH."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import yaml


ROOT = Path(__file__).resolve().parents[1]
CI = yaml.load((ROOT / '.github/workflows/ci.yml').read_text(), Loader=yaml.BaseLoader)
DAST = yaml.load((ROOT / '.github/workflows/dast.yml').read_text(), Loader=yaml.BaseLoader)


def step(workflow, job, name):
    return next(s for s in workflow['jobs'][job]['steps'] if s.get('name') == name)


class Workflows(unittest.TestCase):
    def shell(self, script, directory, **env):
        # Execute versioned workflow snippets, never a shell selected by BASH.
        # Only inherit tool lookup and the Windows runtime requirement; in
        # particular BASH_ENV/ENV must not inject startup code into these tests.
        executable = 'C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else '/bin/bash'
        environment = {'PATH': os.environ.get('PATH', os.defpath)}
        if os.name == 'nt':
            environment['SystemRoot'] = os.environ.get('SystemRoot', 'C:/Windows')
        environment.update(env)
        return subprocess.run([executable, '-e', '-c', script],
                              cwd=directory, env=environment,
                              capture_output=True, text=True)

    def test_shell_ignores_inherited_startup_code(self):
        with tempfile.TemporaryDirectory() as directory:
            startup = Path(directory) / 'startup.sh'
            startup.write_text('exit 97\n')
            with mock.patch.dict(os.environ, {'BASH': '/untrusted/not-a-shell',
                                             'BASH_ENV': startup.as_posix(),
                                             'ENV': startup.as_posix()}):
                result = self.shell('printf safe', directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'safe')

    def test_dependency_graph(self):
        jobs = CI['jobs']

        def ancestors(name, trail=()):
            self.assertNotIn(name, trail, 'dependency cycle')
            needs = jobs[name].get('needs', [])
            if isinstance(needs, str):
                needs = [needs]
            result = set(needs)
            for parent in needs:
                self.assertIn(parent, jobs)
                result |= ancestors(parent, (*trail, name))
            return result

        gates = {'backend-ci', 'frontend-ci', 'security-scan', 'sast-scan',
                 'iac-scan', 'terraform-checks', 'kubernetes-manifests', 'workflow-checks'}
        for job in ['docker-images', 'publish-images']:
            self.assertTrue(gates <= ancestors(job))
            self.assertNotIn('always()', jobs[job].get('if', ''))
        self.assertEqual(jobs['security-evidence']['if'], 'always()')
        self.assertTrue(gates <= ancestors('security-evidence'))
        archive = step(CI, 'security-evidence', 'Upload centralized evidence archive')
        self.assertEqual(archive['with']['include-hidden-files'], 'true')

    def test_triggers_and_thresholds(self):
        self.assertEqual(set(CI['on']), {'push', 'pull_request', 'workflow_dispatch'})
        self.assertEqual(CI['on']['pull_request']['branches'], ['main', 'develop'])
        self.assertEqual(set(DAST['on']), {'pull_request', 'workflow_dispatch', 'schedule'})
        self.assertEqual(DAST['on']['pull_request']['branches'], ['main', 'develop'])
        self.assertIn("github.ref == 'refs/heads/develop'", CI['jobs']['publish-images']['if'])
        for name in ['Scan backend Docker image', 'Scan frontend Docker image']:
            settings = step(CI, 'docker-images', name)['with']
            self.assertEqual(settings['severity'], 'HIGH,CRITICAL')
            self.assertEqual(settings['exit-code'], '1')
            self.assertNotIn('ignore-unfixed', settings)

    def test_image_gate_outcomes(self):
        script = step(CI, 'docker-images', 'Enforce Docker image security gate')['run']
        with tempfile.TemporaryDirectory() as directory:
            for backend in ['success', 'failure', 'skipped', 'cancelled']:
                for frontend in ['success', 'failure', 'skipped', 'cancelled']:
                    r = self.shell(script, directory, BACKEND_OUTCOME=backend,
                                   FRONTEND_OUTCOME=frontend)
                    self.assertEqual(r.returncode == 0,
                                     backend == frontend == 'success', r.stderr)

    def test_secrets_dependency_gate_outcomes(self):
        job = CI['jobs']['security-scan']
        for name in ['Detect secrets with Gitleaks',
                     'Scan dependencies and filesystem with Trivy']:
            self.assertEqual(step(CI, 'security-scan', name)['continue-on-error'], 'true')
        gate = step(CI, 'security-scan', 'Enforce secrets and dependency security gate')
        self.assertEqual(gate['if'], 'always()')
        self.assertEqual(job['steps'][-1], gate)
        with tempfile.TemporaryDirectory() as directory:
            for secrets in ['success', 'failure', 'skipped', 'cancelled']:
                for dependencies in ['success', 'failure', 'skipped', 'cancelled']:
                    result = self.shell(gate['run'], directory,
                                        GITLEAKS_OUTCOME=secrets,
                                        DEPENDENCY_OUTCOME=dependencies)
                    self.assertEqual(result.returncode == 0,
                                     secrets == dependencies == 'success', result.stderr)

    def test_security_evidence_paths_and_skipped_jobs(self):
        upload = step(CI, 'security-scan', 'Upload security scan reports')
        self.assertEqual(set(upload['with']['path'].split()),
                         {'results.sarif', 'trivy-results.sarif'})
        self.assertEqual(upload['if'], 'always()')
        self.assertEqual(upload['with']['if-no-files-found'], 'error')
        download = step(CI, 'security-evidence', 'Download Docker image security evidence')
        skipped = step(CI, 'security-evidence', 'Record skipped Docker image security evidence')
        self.assertEqual(download['if'], "always() && needs.docker-images.result != 'skipped'")
        self.assertEqual(skipped['if'], "always() && needs.docker-images.result == 'skipped'")
        with tempfile.TemporaryDirectory() as directory:
            result = self.shell(skipped['run'], directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            marker = Path(directory) / 'evidence/security/docker-images/NOT-RUN.txt'
            self.assertTrue(marker.read_text().startswith('NOT RUN:'))

    def test_dast_report_gate(self):
        self.assertIsNotNone(shutil.which('jq'))
        script = step(DAST, 'dast', 'Enforce medium and high findings gate')['run']
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'dast-report'
            folder.mkdir()
            report = folder / 'dast-report.json'
            self.assertNotEqual(self.shell(script, directory).returncode, 0)

            for data, success in [({}, False), ({'site': []}, False),
                                  ({'site': [{}]}, False)]:
                report.write_text(json.dumps(data))
                self.assertEqual(self.shell(script, directory).returncode == 0, success)
            for risk, success in [('0', True), ('1', True), ('2', False),
                                  ('3', False), ('invalid', False)]:
                report.write_text(json.dumps({'site': [{'alerts': [
                    {'riskcode': risk, 'name': 'synthetic regression fixture'}]}]}))
                r = self.shell(script, directory)
                self.assertEqual(r.returncode == 0, success, r.stderr)
            report.write_text('{broken')
            self.assertNotEqual(self.shell(script, directory).returncode, 0)

    def test_dast_local_isolation_and_cleanup(self):
        job = DAST['jobs']['dast']
        self.assertIn("github.event_name == 'pull_request' && 'local'", job['env']['SCAN_MODE'])
        self.assertEqual(DAST['on']['workflow_dispatch']['inputs']['mode']['options'],
                         ['local', 'external'])
        checkout = step(DAST, 'dast', 'Checkout tested application and workflow helpers')
        self.assertEqual(checkout['with']['persist-credentials'], 'false')
        external = step(DAST, 'dast', 'Validate authorized target')
        self.assertEqual(external['if'], "env.SCAN_MODE == 'external'")
        start = step(DAST, 'dast', 'Start and verify dedicated local application')
        self.assertEqual(start['if'], "env.SCAN_MODE == 'local'")
        scan = step(DAST, 'dast', 'Run non-destructive OWASP ZAP baseline scan')
        self.assertNotIn('continue-on-error', scan)
        self.assertIn('--label "pfs.dast.project=$COMPOSE_PROJECT_NAME"', scan['run'])
        self.assertIn("-z '-dir /tmp/zap'", scan['run'])
        cleanup = step(DAST, 'dast', 'Clean up only this DAST project')
        self.assertIn('always()', cleanup['if'])
        self.assertEqual(cleanup['run'], 'python scripts/dast_compose.py down')
        self.assertEqual(step(DAST, 'dast', 'Upload DAST evidence')['if'], 'always()')
        self.assertIn('github.run_attempt',
                      step(DAST, 'dast', 'Upload DAST evidence')['with']['name'])

    def test_dast_target_environment_file(self):
        script = step(DAST, 'dast', 'Validate authorized target')['run']
        with tempfile.TemporaryDirectory() as directory:
            envfile = Path(directory) / 'env'
            for target, valid in [('', False), ('file:///tmp/no', False),
                                  ('https://example.test/\nINJECTED=1', False),
                                  ('https://example.test/', True)]:
                envfile.write_text('')
                r = self.shell(script, directory, REQUESTED_TARGET=target,
                               GITHUB_ENV=envfile.as_posix())
                self.assertEqual(r.returncode == 0, valid, r.stderr)
                if valid:
                    self.assertEqual(envfile.read_text(), f'TARGET_URL={target}\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
