"""Offline failure and isolation checks for the DAST Compose lifecycle."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import dast_compose as dast


class DastCompose(unittest.TestCase):
    def test_rejects_unscoped_project_and_ignores_external_compose_environment(self):
        for project in ['', 'production', 'pfs-dast-', 'pfs-dast-test;bad']:
            with mock.patch.dict(os.environ, {'COMPOSE_PROJECT_NAME': project}):
                with self.assertRaises(ValueError):
                    dast.context()
        with mock.patch.dict(os.environ, {'COMPOSE_PROJECT_NAME': 'pfs-dast-123-1',
                                         'COMPOSE_FILE': '/other/compose.yml',
                                         'COMPOSE_MONGO_URI': 'mongodb://external/',
                                         'FRONTEND_PORT': '3000'}):
            project, env, command = dast.context()
        self.assertNotIn('COMPOSE_FILE', env)
        self.assertEqual(env['COMPOSE_IMAGE_TAG'], project)
        self.assertEqual(env['FRONTEND_PORT'], '0')
        self.assertEqual(env['COMPOSE_MONGO_URI'], 'mongodb://mongo:27017/')
        self.assertEqual(command[-2:], ['--env-file', os.devnull])

    def test_build_before_task_and_verify_frontend_proxy_readiness(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(dast, 'ROOT', Path(directory)), \
                mock.patch.dict(os.environ, {'COMPOSE_PROJECT_NAME': 'pfs-dast-test-1'}), \
                mock.patch.object(dast, 'run') as run, \
                mock.patch.object(dast, 'wait_frontend', return_value=['/']) as ready:
            run.return_value.stdout = '127.0.0.1:49152\n'
            dast.execute('up')
            commands = [c.args[0] for c in run.call_args_list]
            self.assertEqual(commands[0][-2:], ['pull', 'mongo'])
            self.assertEqual(commands[1][-3:], ['build', 'auth', 'frontend'])
            self.assertIn('--wait', commands[2])
            self.assertIn('--no-build', commands[2])
            ready.assert_called_once_with('http://127.0.0.1:49152')
            self.assertTrue((Path(directory) / 'dast-report/readiness.json').is_file())

    def test_cleanup_is_scoped_and_still_runs_after_scanner_cleanup_error(self):
        for broken in [False, True]:
            with tempfile.TemporaryDirectory() as directory, \
                    mock.patch.object(dast, 'ROOT', Path(directory)), \
                    mock.patch.dict(os.environ, {'COMPOSE_PROJECT_NAME': 'pfs-dast-test-1',
                                                 'SCAN_MODE': 'local'}), \
                    mock.patch.object(dast, 'run') as run:
                if broken:
                    run.side_effect = [subprocess.CalledProcessError(1, ['docker', 'ps']), None]
                    with self.assertRaises(subprocess.CalledProcessError):
                        dast.execute('down')
                else:
                    run.return_value.stdout = 'only-our-labelled-scanner\n'
                    dast.execute('down')
                commands = [c.args[0] for c in run.call_args_list]
                self.assertEqual(commands[0][-1], 'label=pfs.dast.project=pfs-dast-test-1')
                self.assertIn('--project-name', commands[-1])
                self.assertIn('pfs-dast-test-1', commands[-1])
                self.assertIn('--volumes', commands[-1])
                self.assertNotIn('prune', ' '.join(commands[-1]))

    def test_readiness_checks_both_apis_through_frontend_and_fails_closed(self):
        responses = [b'<html>frontend</html>',
                     json.dumps({'status': 'ok', 'service': 'auth_service'}).encode(),
                     json.dumps({'status': 'ok', 'service': 'task_service'}).encode()]

        def response(*_args, **_kwargs):
            result = io.BytesIO(responses.pop(0))
            result.status = 200
            return result

        with mock.patch.object(dast.urllib.request, 'urlopen', side_effect=response) as fetch:
            dast.wait_frontend('http://127.0.0.1:49152')
        self.assertEqual([c.args[0] for c in fetch.call_args_list],
                         ['http://127.0.0.1:49152/', 'http://127.0.0.1:49152/api/auth/health',
                          'http://127.0.0.1:49152/api/task/health'])
        with mock.patch.object(dast.urllib.request, 'urlopen', side_effect=OSError('not ready')), \
                mock.patch.object(dast.time, 'monotonic', side_effect=[0, 0, 61]), \
                mock.patch.object(dast.time, 'sleep'):
            with self.assertRaises(RuntimeError):
                dast.wait_frontend('http://127.0.0.1:49152')


if __name__ == '__main__':
    unittest.main(verbosity=2)
