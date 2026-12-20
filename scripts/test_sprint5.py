import re
from pathlib import Path
import yaml

ROOT = Path(__file__).parents[1]

def main():
    values = yaml.safe_load((ROOT / 'k8s/monitoring/values.yaml').read_text())
    assert values['alertmanager']['enabled'] is True
    rules = values['additionalPrometheusRulesMap']['pfs-sprint5-alerts']['groups']
    names = {r['alert'] for g in rules for r in g['rules']}
    assert {'PfsWorkloadUnavailable', 'PfsServiceDown', 'PfsContainerCpuHigh', 'PfsContainerMemoryHigh', 'PfsPersistentVolumeSpaceLow'} <= names
    for group in rules:
        for rule in group['rules']:
            assert rule['for'] in {'5m', '10m', '15m'}
            assert rule['labels']['severity'] in {'warning', 'critical'}
            assert 'summary' in rule['annotations'] and 'description' in rule['annotations']
    workload = next(r for g in rules for r in g['rules'] if r['alert'] == 'PfsWorkloadUnavailable')
    assert 'kube_deployment_status_replicas_available' in workload['expr']
    ci = (ROOT / '.github/workflows/ci.yml').read_text()
    assert "refs/heads/main" in ci and "refs/heads/develop" in ci
    assert 'stable-' in ci
    assert not re.search(r'https?://[^\s]+webhook', (ROOT / 'k8s/monitoring/values.yaml').read_text())
    print('sprint5 static checks: PASS')

if __name__ == '__main__':
    main()
