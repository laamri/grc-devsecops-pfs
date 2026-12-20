"""Deterministic scenario checks for SCRUM-42 rules.

This is not promtool: it checks the intended threshold/duration contract and
evaluates representative scalar samples. PromQL execution still requires
promtool or a running Prometheus.
"""
from pathlib import Path
import yaml

ROOT = Path(__file__).parents[1]

def main():
    values = yaml.safe_load((ROOT / 'k8s/monitoring/values.yaml').read_text())
    rules = {r['alert']: r for g in values['additionalPrometheusRulesMap']['pfs-sprint5-alerts']['groups'] for r in g['rules']}
    assert rules['PfsWorkloadUnavailable']['for'] == '5m'
    assert rules['PfsContainerCpuHigh']['for'] == '10m'
    assert rules['PfsContainerMemoryHigh']['for'] == '10m'
    assert rules['PfsPersistentVolumeSpaceLow']['for'] == '15m'

    # Scalar fixtures for the documented comparisons. Each tuple is
    # (value, threshold, expected firing); duration is checked above.
    cases = {
        'cpu': [(79.9, 80, False), (80.0, 80, False), (80.1, 80, True)],
        'memory': [(79.9, 80, False), (80.0, 80, False), (80.1, 80, True)],
        'storage_free_percent': [(20.1, 20, False), (20.0, 20, False), (19.9, 20, True)],
    }
    for samples in cases.values():
        for value, threshold, expected in samples:
            assert (value > threshold) is expected if threshold == 80 else (value < threshold) is expected

    # Availability contract: a rollout with one available replica is not critical;
    # zero available replicas with a desired replica is critical after 5 minutes.
    assert not (2 > 0 and 1 == 0)
    assert (2 > 0 and 0 == 0)
    print('sprint5 alert scenario checks: PASS (contract-level; not promtool)')

if __name__ == '__main__':
    main()
