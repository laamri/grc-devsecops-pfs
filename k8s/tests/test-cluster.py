"""Smoke test an explicitly selected test cluster. Requires an existing deployment.

Usage: python k8s/tests/test-cluster.py kind-pfs-scrum30
Does not create secrets or print environment variables.
"""
import json
import subprocess
import sys
import time

context = sys.argv[1]
if context != 'kind-pfs-scrum30':
    raise SystemExit('This smoke test is restricted to kind-pfs-scrum30')


def kubectl(*args):
    return subprocess.check_output(
        ['kubectl', '--context', context, '--request-timeout=15s',
         '-n', 'pfs', *args], text=True, timeout=270)


for resource in ['deployment/frontend', 'deployment/auth-service',
                 'deployment/task-service', 'statefulset/mongodb']:
    print(kubectl('rollout', 'status', resource, '--timeout=240s'), flush=True)


def snapshot():
    pods = json.loads(kubectl('get', 'pods', '-o', 'json'))['items']
    counts = {}
    restarts = {}
    for pod in pods:
        if pod['metadata'].get('deletionTimestamp'):
            continue
        name = pod['metadata']['name']
        app = pod['metadata']['labels']['app']
        assert pod['status']['phase'] == 'Running', name
        assert any(c['type'] == 'Ready' and c['status'] == 'True'
                   for c in pod['status']['conditions']), name
        statuses = pod['status']['containerStatuses']
        assert all(c['ready'] for c in statuses), name
        counts[app] = counts.get(app, 0) + 1
        restarts[pod['metadata']['uid']] = {
            c['name']: c['restartCount'] for c in
            statuses + pod['status'].get('initContainerStatuses', [])}
        print(name, 'Running Ready', restarts[pod['metadata']['uid']], flush=True)
    assert counts.pop('mongodb-exporter', 1) == 1, counts
    assert counts == {'frontend': 2, 'auth-service': 2,
                      'task-service': 2, 'mongodb': 1}, counts
    return restarts


before = snapshot()
time.sleep(30)
assert snapshot() == before, 'Pod identities or restart counters changed'
pvc = json.loads(kubectl('get', 'pvc', 'data-mongodb-0', '-o', 'json'))
assert pvc['status']['phase'] == 'Bound'
assert pvc['spec']['resources']['requests']['storage'] == '10Gi'
print('PASS PVC data-mongodb-0 Bound 10Gi; stable restart counters over 30s')

# Execute from a real application Pod, exercising Service DNS and endpoints.
script = """(async () => {
  for (const [url, service] of [
    ['http://127.0.0.1:3000/', null],
    ['http://auth-service:8001/health', 'auth_service'],
    ['http://task-service:8002/health', 'task_service']]) {
    const r = await fetch(url, {signal: AbortSignal.timeout(10000)});
    if (r.status !== 200) throw Error(url + ': HTTP ' + r.status);
    if (service) {
      const body = await r.json();
      if (body.status !== 'ok' || body.service !== service) throw Error(url);
    }
    console.log('PASS HTTP 200 ' + url);
  }
})().catch(e => {console.error(e.message); process.exit(1)})"""
print(kubectl('exec', 'deployment/frontend', '-c', 'frontend', '--',
              'node', '-e', script))

# Use stdin so Windows shell argument quoting cannot alter JavaScript literals.
def mongo(script):
    return subprocess.check_output(
        ['kubectl', '--context', context, '--request-timeout=15s', '-n', 'pfs',
         'exec', '-i', 'mongodb-0', '--', 'mongosh', '--quiet'],
        input=script, text=True, timeout=30)


print(mongo('db.getSiblingDB("us17_validation").proof.updateOne('
            '{_id:"scrum30"},{$set:{persisted:true}},{upsert:true});\n'))
old_uid = json.loads(kubectl('get', 'pod', 'mongodb-0', '-o', 'json'))['metadata']['uid']
print(kubectl('delete', 'pod', 'mongodb-0', '--wait=true', '--timeout=60s'))
deadline = time.monotonic() + 120
while time.monotonic() < deadline:
    pods = json.loads(kubectl('get', 'pods', '-l', 'app=mongodb', '-o', 'json'))['items']
    if pods and pods[0]['metadata']['uid'] != old_uid and any(
            c['type'] == 'Ready' and c['status'] == 'True'
            for c in pods[0]['status'].get('conditions', [])):
        break
    time.sleep(2)
else:
    raise AssertionError('Replacement MongoDB Pod did not become Ready')
result = mongo('if (db.getSiblingDB("us17_validation").proof.findOne('
               '{_id:"scrum30"})?.persisted !== true) { quit(1); }\n'
               'print("PASS MongoDB persistence after Pod recreation");\n')
assert 'PASS MongoDB persistence' in result, result
print(result)
# Verify the final Pod set also remains stable after the persistence test.
before = snapshot()
time.sleep(30)
assert snapshot() == before
print('PASS cluster smoke test')
