"""Check application ingress policy enforcement on an existing local kind cluster."""
import argparse
import subprocess


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('context')
args = parser.parse_args()
if not args.context.startswith('kind-'):
    parser.error('select an explicit local kind context')


def run(*command, source=None):
    return subprocess.check_output(
        ['kubectl', '--context', args.context, '-n', 'pfs',
         '--request-timeout=15s', *command],
        input=source, encoding='utf-8', timeout=25,
    )


run('get', 'networkpolicy', 'default-deny-ingress', 'mongodb-ingress')

frontend_check = """
const { lookup } = require('node:dns').promises;
const { createConnection } = require('node:net');
(async () => {
  for (const [service, port] of [['auth-service',8001], ['task-service',8002]]) {
    const response = await fetch('http://' + service + ':' + port + '/health',
      {signal: AbortSignal.timeout(5000)});
    if (response.status !== 200) throw Error(service + ' health failed');
    console.log('PASS frontend -> ' + service + ': HTTP 200');
  }
  const { address } = await lookup('mongodb', {family: 4});
  await new Promise((resolve, reject) => {
    const socket = createConnection({host: address, port: 27017});
    socket.setTimeout(3000);
    socket.once('connect', () => {
      socket.destroy();
      reject(Error('Frontend unexpectedly reached MongoDB'));
    });
    socket.once('timeout', () => {
      socket.destroy();
      resolve();
    });
    socket.once('error', err => {
      if (['ETIMEDOUT', 'ECONNREFUSED', 'EHOSTUNREACH', 'EACCES', 'EPERM'].includes(err.code)) {
        resolve();
      } else {
        reject(err);
      }
    });
  });
  console.log('PASS frontend -> MongoDB: TCP blocked');
})().catch(error => { console.error(error.message); process.exitCode = 1; });
"""
backend_check = """
import socket
with socket.create_connection(('mongodb', 27017), timeout=5):
    print('PASS backend -> MongoDB: TCP connected')
"""
for deployment, container in [('auth-service', 'auth'), ('task-service', 'task')]:
    print(deployment, run('exec', '-i', f'deployment/{deployment}', '-c', container,
                          '--', 'python', '-', source=backend_check).strip())
print(run('exec', '-i', 'deployment/frontend', '-c', 'frontend',
          '--', 'node', '-', source=frontend_check).strip())
print(run('exec', '-i', 'deployment/task-service', '-c', 'task',
          '--', 'python', '-', source=backend_check).strip())
