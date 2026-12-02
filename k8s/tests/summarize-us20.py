"""Summarize complete US20 captures (raw JSONL or gzip); no cluster writes."""
import datetime
import gzip
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])


def read(name):
    path = root / name
    if path.exists():
        text = path.read_text(encoding='utf-8')
    else:
        with gzip.open(str(path) + '.gz', 'rt', encoding='utf-8') as stream:
            text = stream.read()
    return [json.loads(line) for line in text.splitlines()]


http = read('http.jsonl')
cluster = read('cluster.jsonl')
times = [datetime.datetime.fromisoformat(r['utc']) for r in http]
errors = [r for r in http if r.get('status') != 200 or not r.get('html')]
summary = {
    'http': {'first': http[0]['utc'], 'last': http[-1]['utc'],
             'samples': len(http), 'http200html': len(http) - len(errors),
             'errors': errors,
             'maxStartGapSeconds': max((b - a).total_seconds()
                                       for a, b in zip(times, times[1:])),
             'maxDurationMs': max(r.get('duration_ms', 0) for r in http)},
    'clusterSamples': len(cluster),
    'clusterErrors': [r for r in cluster if 'error' in r],
    'minAvailableReplicas': min(r['deployment']['status'].get('availableReplicas', 0)
                               for r in cluster if 'deployment' in r),
    'images': {}, 'transitions': []}
previous = None
for row in cluster:
    if 'deployment' not in row:
        continue
    dep = row['deployment']
    image = dep['spec']['template']['spec']['containers'][0]['image']
    record = summary['images'].setdefault(image, {
        'firstObserved': row['utc'], 'lastObserved': row['utc'],
        'deploymentRevisions': [], 'runtimeImageIDs': [], 'podNames': []})
    record['lastObserved'] = row['utc']
    if dep['revision'] not in record['deploymentRevisions']:
        record['deploymentRevisions'].append(dep['revision'])
    for pod in row['pods']:
        for container in pod['status'].get('containerStatuses', []):
            # Record Pod image independently: old Pods can coexist during rollout.
            if container['image'].endswith(image):
                for key, value in [('runtimeImageIDs', container.get('imageID')),
                                   ('podNames', pod['name'])]:
                    if value and value not in record[key]:
                        record[key].append(value)
    state = (image, dep['revision'], dep['status'].get('updatedReplicas', 0),
             dep['status'].get('readyReplicas', 0),
             dep['status'].get('availableReplicas', 0),
             row.get('sync', {}).get('revision'),
             row.get('sync', {}).get('status'), row.get('health', {}).get('status'))
    if state != previous:
        summary['transitions'].append({'utc': row['utc'], 'image': image,
            'deploymentRevision': state[1], 'updated': state[2],
            'ready': state[3], 'available': state[4], 'gitRevision': state[5],
            'sync': state[6], 'health': state[7]})
        previous = state
(root / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(summary, indent=2))
