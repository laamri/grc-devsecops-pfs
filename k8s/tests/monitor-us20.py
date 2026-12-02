"""Read-only US20 evidence capture. Stop with OUTPUT/STOP; only kind test context.

HTTP probes run inside an existing auth Pod through the frontend Service.
No credentials, response bodies, environment variables or Secrets are logged.
"""
import datetime
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
stop = output / 'STOP'
if stop.exists() or any((output / name).exists() for name in
                        ['http.jsonl', 'http.jsonl.gz', 'cluster.jsonl', 'cluster.jsonl.gz']):
    raise SystemExit('Choose a new output directory; preserve previous captures')
context = ['kubectl', '--context', 'kind-pfs-scrum30', '--request-timeout=10s']


def get(namespace, *args):
    return json.loads(subprocess.check_output(
        context + ['-n', namespace, 'get', *args, '-o', 'json'],
        text=True, timeout=20))


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


probe = '''import urllib.request,urllib.error,http.client,socket,time,json,datetime
row={}
class TracedConnection(http.client.HTTPConnection):
 def connect(self):
  row['stage']='dns'; start=time.monotonic()
  address=socket.getaddrinfo(self.host,self.port,socket.AF_INET,socket.SOCK_STREAM)[0][4]
  row['dns_ms']=round((time.monotonic()-start)*1000,2)
  self.sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM); self.sock.settimeout(self.timeout)
  self.sock.bind(('',0)); row['sourcePort']=self.sock.getsockname()[1]; row['serviceIP']=address[0]
  row['stage']='connect'; start=time.monotonic(); self.sock.connect(address)
  row['connect_ms']=round((time.monotonic()-start)*1000,2); row['stage']='request'
 def getresponse(self):
  row['stage']='response'; response=super().getresponse(); row['stage']='body'; return response
class TracedHandler(urllib.request.HTTPHandler):
 def http_open(self,req): return self.do_open(TracedConnection,req)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),TracedHandler())
while True:
 start=time.monotonic(); row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 try:
  req=urllib.request.Request('http://frontend.pfs.svc.cluster.local:3000/',headers={'Cache-Control':'no-cache','Connection':'close'})
  with opener.open(req,timeout=2) as r:
   body=r.read(); row.update(status=r.status,html=b'<html' in body,stage='complete')
 except Exception as e: row.update(error=type(e).__name__+': '+str(e))
 row['duration_ms']=round((time.monotonic()-start)*1000,2)
 print(json.dumps(row),flush=True)
 time.sleep(max(0,0.5-(time.monotonic()-start)))
'''
interval = 0.1 if '--fast' in sys.argv else 0.5
probe = probe.replace('0.5-(time.monotonic()-start)',
                      str(interval) + '-(time.monotonic()-start)')
if '--plain' in sys.argv:
    # Same urllib transport as the original US20 measurement, without port binding.
    probe = '''import urllib.request,time,json,datetime
while True:
 start=time.monotonic(); row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 try:
  req=urllib.request.Request('http://frontend.pfs.svc.cluster.local:3000/',headers={'Cache-Control':'no-cache','Connection':'close'})
  with urllib.request.urlopen(req,timeout=2) as r:
   body=r.read(); row.update(status=r.status,html=b'<html' in body)
 except Exception as e: row.update(error=type(e).__name__+': '+str(e))
 row['duration_ms']=round((time.monotonic()-start)*1000,2)
 print(json.dumps(row),flush=True)
 time.sleep(max(0,0.5-(time.monotonic()-start)))
'''
    interval = 0.5
pods = get('pfs', 'pods', '-l', 'app=auth-service')['items']
source = next(p['metadata']['name'] for p in pods
              if any(c['type'] == 'Ready' and c['status'] == 'True'
                     for c in p['status'].get('conditions', [])))
(output / 'measurement.json').write_text(json.dumps({
    'startedAt': now(), 'context': 'kind-pfs-scrum30', 'sourcePod': source,
    'url': 'http://frontend.pfs.svc.cluster.local:3000/',
    'interval_seconds': interval, 'timeout_seconds': 2,
    'traceConnect': '--plain' not in sys.argv, 'networkEvents': '--network' in sys.argv,
    'cluster_sample_seconds': 2, 'externalIngressTested': False}, indent=2))


def http():
    with (output / 'http.jsonl').open('w', encoding='utf-8') as log, \
            (output / 'http-transport.log').open('w', encoding='utf-8') as err:
        proc = subprocess.Popen(context + ['-n', 'pfs', 'exec', source,
                                '-c', 'auth', '--', 'python', '-u', '-c', probe],
                                stdout=log, stderr=err)
        while not stop.exists() and proc.poll() is None:
            time.sleep(0.2)
        if proc.poll() is not None:
            log.write(json.dumps({'utc': now(), 'error': 'probe transport ended',
                                  'returncode': proc.returncode}) + '\n')
        else:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


thread = threading.Thread(target=http)
thread.start()
network = None
if '--network' in sys.argv:
    network_log = (output / 'conntrack.log').open('w', encoding='utf-8')
    network_err = (output / 'conntrack-stderr.log').open('w', encoding='utf-8')
    network = subprocess.Popen(['docker', 'exec', 'pfs-scrum30-control-plane',
        'conntrack', '-E', '-p', 'tcp', '--dport', '3000', '-o', 'timestamp,extended'],
        stdout=network_log, stderr=network_err)
try:
    with (output / 'cluster.jsonl').open('w', encoding='utf-8') as log:
        while not stop.exists():
            row = {'utc': now()}
            try:
                app = get('argocd', 'application', 'pfs-test')
                dep = get('pfs', 'deployment', 'frontend')
                pods = get('pfs', 'pods', '-l', 'app=frontend')['items']
                rs = get('pfs', 'replicasets', '-l', 'app=frontend')['items']
                endpoints = get('pfs', 'endpointslices', '-l',
                                'kubernetes.io/service-name=frontend')['items']
                row.update(source=app['spec']['source'],
                           sync=app.get('status', {}).get('sync'),
                           health=app.get('status', {}).get('health'),
                           operation=app.get('status', {}).get('operationState'),
                           conditions=app.get('status', {}).get('conditions', []),
                           endpoints=[{'endpoints': e.get('endpoints', []),
                                       'ports': e.get('ports', [])} for e in endpoints],
                           deployment={'spec': dep['spec'], 'status': dep['status'],
                                       'revision': dep['metadata'].get('annotations', {}).get('deployment.kubernetes.io/revision')},
                           pods=[{'name': p['metadata']['name'], 'uid': p['metadata']['uid'],
                                  'deletionTimestamp': p['metadata'].get('deletionTimestamp'),
                                  'status': p['status']} for p in pods],
                           replicasets=[{'name': r['metadata']['name'],
                                         'revision': r['metadata'].get('annotations', {}).get('deployment.kubernetes.io/revision'),
                                         'spec': r['spec'], 'status': r['status']} for r in rs])
            except Exception as exc:
                row['error'] = str(exc)
            log.write(json.dumps(row) + '\n')
            log.flush()
            time.sleep(2)
finally:
    stop.touch()
    thread.join()
    if network:
        if network.poll() is not None:
            network_err.write('Unexpected transport exit: ' + str(network.returncode) + '\n')
        else:
            network.terminate()
            try:
                network.wait(timeout=5)
            except subprocess.TimeoutExpired:
                network.kill()
        network_log.close()
        network_err.close()
print('Capture stopped:', output)
