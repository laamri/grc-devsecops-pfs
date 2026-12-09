"""Validate and save a compact live US20 checkpoint; read-only on kind."""
import datetime
import json
from pathlib import Path
import subprocess
import sys

output, revision, image = sys.argv[1:4]


def get(namespace, *args):
    return json.loads(subprocess.check_output(
        ['kubectl', '--context', 'kind-pfs-scrum30', '--request-timeout=10s',
         '-n', namespace, 'get', *args, '-o', 'json'], text=True, timeout=20))


app = get('argocd', 'application', 'pfs-test')
dep = get('pfs', 'deployment', 'frontend')
pods = get('pfs', 'pods', '-l', 'app=frontend')['items']
pvc = get('pfs', 'pvc', 'data-mongodb-0')
status = app['status']
assert status['sync']['revision'] == revision, status['sync']
assert status['sync']['status'] == 'Synced', status['sync']
assert status['health']['status'] == 'Healthy', status['health']
assert dep['status']['availableReplicas'] == dep['status']['updatedReplicas'] == 2
assert len(pods) == 2 and all(not p['metadata'].get('deletionTimestamp') for p in pods)
assert all(c['image'] == image for key in ['containers', 'initContainers']
           for c in dep['spec']['template']['spec'][key])
assert all(p['status']['containerStatuses'][0]['ready'] for p in pods)
assert all(p['status']['containerStatuses'][0]['image'].endswith(image) for p in pods)
assert pvc['status']['phase'] == 'Bound'
operation = status.get('operationState', {})
result = {
    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'source': app['spec']['source'], 'sync': status['sync'], 'health': status['health'],
    'conditions': status.get('conditions', []),
    'operation': {key: operation.get(key) for key in
                  ['phase', 'startedAt', 'finishedAt', 'operation']},
    'deploymentRevision': dep['metadata']['annotations']['deployment.kubernetes.io/revision'],
    'strategy': dep['spec']['strategy'], 'deploymentStatus': dep['status'],
    'terminationGracePeriodSeconds': dep['spec']['template']['spec'].get('terminationGracePeriodSeconds'),
    'lifecycle': dep['spec']['template']['spec']['containers'][0].get('lifecycle'),
    'pods': [{'name': p['metadata']['name'], 'ip': p['status']['podIP'],
              'containers': p['status']['containerStatuses'],
              'initContainers': p['status'].get('initContainerStatuses')} for p in pods],
    'pvc': {'uid': pvc['metadata']['uid'], 'volume': pvc['spec']['volumeName'],
            'phase': pvc['status']['phase']}}
Path(output).write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print('PASS', revision, image, 'Synced / Healthy, 2 Ready; deployment revision',
      result['deploymentRevision'])
