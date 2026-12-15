"""Validate Grafana provisioning; optional read-only PromQL checks on local kind.

python scripts/validate_grafana_dashboards.py
python scripts/validate_grafana_dashboards.py --context kind-pfs-scrum30 --report reports/grafana-validation.json
Requires PyYAML and kubectl. Does not apply manifests, create pods or restart Grafana.
"""
import argparse
from contextlib import contextmanager
import datetime
import json
import math
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOGGING = ROOT / "k8s/logging"
UID = "pfs-prometheus"
URL = "http://monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090"
PROXY = "/api/v1/namespaces/monitoring/services/http:monitoring-kube-prometheus-prometheus:9090/proxy"


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, encoding="utf-8")


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, f"Duplicate JSON key: {key}"
        result[key] = value
    return result


def read_dashboard(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_json)


def queries(dashboard):
    for panel in dashboard["panels"]:
        for target in panel.get("targets", []):
            yield panel, target


def expand(expr, **variables):
    values = {"namespace": "pfs", "node": ".*", "pod": ".*",
              "service": "auth-service|task-service", **variables}
    for name, value in values.items():
        expr = expr.replace("${" + name + ":regex}", value)
    expr = expr.replace("$__rate_interval", "5m").replace("$__range", "1h")
    assert not re.search(r"\$(?:__|\{)", expr), "Unexpanded template variable"
    return expr


def validate_static():
    # Syntax-check all logging YAML, including the source provisioning documents.
    for path in LOGGING.glob("*.yaml"):
        list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    resources = [r for r in yaml.safe_load_all(command("kubectl", "kustomize", "k8s/logging")) if r]
    grafanas = [r for r in resources if r["kind"] == "Deployment" and r["metadata"]["name"] == "pfs-grafana"]
    assert len(grafanas) == 1
    deployment = grafanas[0]
    spec = deployment["spec"]["template"]["spec"]
    container = spec["containers"][0]
    env = {e["name"]: e for e in container["env"]}
    assert env["GF_AUTH_ANONYMOUS_ENABLED"]["value"] == "false"
    assert env["GF_USERS_ALLOW_SIGN_UP"]["value"] == "false"
    assert env["GF_SECURITY_ADMIN_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
        "name": "pfs-grafana-admin", "key": "password"}
    assert spec["automountServiceAccountToken"] is False
    assert spec["securityContext"]["runAsUser"] == 472
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert container["securityContext"]["allowPrivilegeEscalation"] is False
    assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert not any(r["kind"] == "PersistentVolumeClaim" and "grafana" in r["metadata"]["name"] for r in resources)
    mounts = {m["name"]: m for m in container["volumeMounts"]}
    volumes = {v["name"]: v for v in spec["volumes"]}
    configmaps = {r["metadata"]["name"]: r for r in resources if r["kind"] == "ConfigMap"}

    def mounted_config(name, path):
        assert mounts[name]["mountPath"] == path and mounts[name]["readOnly"] is True
        assert "subPath" not in mounts[name], "subPath prevents ConfigMap updates"
        cm_name = volumes[name]["configMap"]["name"]
        assert cm_name in configmaps
        cm_base = {"datasource": "pfs-grafana-datasources",
                   "dashboard-providers": "pfs-grafana-dashboard-providers",
                   "dashboards": "pfs-grafana-dashboards"}[name]
        assert re.fullmatch(re.escape(cm_base) + r"-[a-z0-9]{10}", cm_name), "Keep Kustomize name hashes enabled"
        return configmaps[cm_name]["data"]

    datasources = yaml.safe_load(mounted_config("datasource", "/etc/grafana/provisioning/datasources")["datasources.yaml"])
    by_uid = {s["uid"]: s for s in datasources["datasources"]}
    assert len(by_uid) == len(datasources["datasources"]) == 2
    assert by_uid[UID]["type"] == "prometheus" and by_uid[UID]["url"] == URL
    assert by_uid[UID]["access"] == "proxy" and by_uid[UID]["editable"] is False
    baseline = yaml.safe_load(command("git", "show", "HEAD:k8s/logging/datasources.yaml"))
    assert by_uid["pfs-loki"] == next(s for s in baseline["datasources"] if s["uid"] == "pfs-loki")
    assert by_uid["pfs-loki"]["isDefault"] is True and by_uid[UID]["isDefault"] is False

    providers = yaml.safe_load(mounted_config("dashboard-providers", "/etc/grafana/provisioning/dashboards")["dashboards.yaml"])
    assert len(providers["providers"]) == 1
    provider = providers["providers"][0]
    assert provider["type"] == "file" and provider["folderUid"] == "pfs-observability"
    assert provider["updateIntervalSeconds"] > 10 and provider["allowUiUpdates"] is False
    files = mounted_config("dashboards", provider["options"]["path"])
    assert set(files) == {"infrastructure.json", "application-red.json"}
    dashboards = [read_dashboard(LOGGING / "dashboards" / name) for name in sorted(files)]
    assert {d["uid"] for d in dashboards} == {"pfs-infrastructure", "pfs-application-red"}
    for dashboard in dashboards:
        assert dashboard["id"] is None and dashboard["editable"] is False
        assert any(json.loads(data) == dashboard for data in files.values())
        variables = {v["name"] for v in dashboard["templating"]["list"]}
        required = {"service"} if dashboard["uid"] == "pfs-application-red" else {"namespace", "node", "pod"}
        assert variables == required
        for variable in dashboard["templating"]["list"]:
            assert variable["datasource"]["uid"] == UID
        ids = [p["id"] for p in dashboard["panels"]]
        assert len(ids) == len(set(ids))
        assert set(ids) == set(range(1, 13 if dashboard["uid"] == "pfs-application-red" else 14))
        for i, panel in enumerate(dashboard["panels"]):
            a = panel["gridPos"]
            for other in dashboard["panels"][i + 1:]:
                b = other["gridPos"]
                assert not (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
                            and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]), "Overlapping panels"
        for panel in dashboard["panels"]:
            pos = panel["gridPos"]
            assert 0 <= pos["x"] < 24 and pos["x"] + pos["w"] <= 24
            targets = panel.get("targets", [])
            assert len({t["refId"] for t in targets}) == len(targets)
            if panel["type"] == "stat":
                assert panel["options"]["reduceOptions"]["values"] is False
                assert all(t["instant"] and not t["range"] for t in targets), "Stats must not show old non-null values as current"
                assert all(t.get("legendFormat") for t in targets), "KPI labels must not fall back to raw PromQL"
            if panel["type"] == "text":
                assert panel["gridPos"]["h"] >= 5 and "\n- " in panel["options"]["content"]
        for panel, target in queries(dashboard):
            assert target["datasource"]["uid"] == panel["datasource"]["uid"] == UID
            expr = expand(target["expr"])
            if dashboard["uid"] == "pfs-application-red":
                assert 'namespace="pfs"' in expr and "service=~" in expr
                assert 'status="500"' not in expr and 'status="400"' not in expr
                if "histogram_quantile" in expr:
                    assert "by(service,le)" in expr
                    assert "http_request_duration_seconds_count" in expr
                if panel["id"] != 5:
                    assert "count_over_time(http_requests_total" in expr
                    assert "min by(service) (up{" in expr, "Known DOWN replicas must not look complete"
            assert "or vector(0)" not in expr, "Unconditional zero-fill hides missing telemetry"
    # Compare the original Deployment/Service/NetworkPolicy after removing only the new mounts.
    old = list(yaml.safe_load_all(command("git", "show", "HEAD:k8s/logging/grafana.yaml")))
    new = list(yaml.safe_load_all((LOGGING / "grafana.yaml").read_text(encoding="utf-8")))
    for document in old + new:
        if document["kind"] != "Deployment":
            continue
        pod = document["spec"]["template"]["spec"]
        pod["volumes"] = [v for v in pod["volumes"] if v["name"] not in ["dashboards", "dashboard-providers"]]
        pod["containers"][0]["volumeMounts"] = [m for m in pod["containers"][0]["volumeMounts"] if m["name"] not in ["dashboards", "dashboard-providers"]]
    assert old == new, "Unexpected Grafana auth/security/resource/Service/NetworkPolicy change"
    for name in ["loki.yaml", "loki-config.yaml", "fluent-bit.yaml", "fluent-bit.conf", "sanitize.lua", "namespaces.yaml"]:
        assert (LOGGING / name).read_text(encoding="utf-8") == command("git", "show", "HEAD:k8s/logging/" + name)
    assert all(len(json.dumps(c.get("data", {})).encode()) < 1024 * 1024 for c in configmaps.values())
    print("PASS: JSON/YAML, Kustomize, UID/provider/mount wiring, security and Loki preservation", flush=True)
    return dashboards, {"renderedResources": len(resources), "dashboards": {d["uid"]: len(d["panels"]) for d in dashboards}, "lokiPreserved": True, "grafanaSecurityPreserved": True}


def kubectl_json(context, *args):
    return json.loads(command("kubectl", "--context", context, "--request-timeout=15s", *args))


@contextmanager
def prometheus_query_proxy(context):
    """Temporary loopback proxy, restricted to Prometheus's read-only query route.

    POST bodies avoid Windows's command-line length limit for replica fixtures.
    No dashboard, Kubernetes object or Prometheus time series is written.
    """
    path = PROXY + "/api/v1/query"
    process = subprocess.Popen(
        ["kubectl", "--context", context, "proxy", "--address=127.0.0.1", "--port=0",
         "--accept-paths=^" + re.escape(path) + "$"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    try:
        line = process.stdout.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError("Cannot start the local query proxy: " + line)
        yield "http://127.0.0.1:" + match[1] + path
    finally:
        process.terminate()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()


def api_query(query_url, expr, at=None):
    params = {"query": expr}
    if at is not None:
        params["time"] = str(at)
    request = urllib.request.Request(query_url, data=urllib.parse.urlencode(params).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    assert data["status"] == "success", data
    return data["data"]["result"]


def fixture_vector(value, service="auth-service"):
    vector = 'label_replace(vector(' + str(value) + '),"service","' + service + '","",".*")'
    return vector


def synthetic(expr, case):
    """Replace metric inputs by constant vectors. No synthetic series are written."""
    empty = "(vector(0) unless on() vector(0))"
    up, total, err4, err5, present, warm = {
        "no_target": (None, None, None, None, False, False),
        "healthy_no_requests": (1, None, None, None, False, False),
        "healthy_idle": (1, 0, None, None, True, False),
        "traffic_no_errors": (1, 10, None, None, True, False),
        "traffic_errors": (1, 10, 2, 1, True, False),
        "target_down": (0, 10, 2, 1, True, False),
        "warming_up": (1, None, None, None, True, False),
        "error_warming_up": (1, 10, None, None, True, True),
    }[case]

    def vec(value):
        return empty if value is None else fixture_vector(value)

    def rate(match):
        selector = match[1]
        value = err5 if 'status="5xx"' in selector else err4 if 'status="4xx"' in selector else total
        return vec(value)

    def samples(match):
        selector = match[1]
        if 'status="5xx"' in selector:
            return vec(1 if warm else 2 if err5 is not None else None)
        if 'status="4xx"' in selector:
            return vec(2 if err4 is not None else None)
        return vec((1 if total is None else 2) if present else None)
    expr = re.sub(r'count_over_time\(http_requests_total\{([^}]+)\}\[5m\]\)', samples, expr)
    expr = re.sub(r'rate\(http_requests_total\{([^}]+)\}\[5m\]\)', rate, expr)
    def counter(match):
        selector = match[1]
        exists = ((err5 is not None or warm) if 'status="5xx"' in selector
                  else err4 is not None if 'status="4xx"' in selector else present)
        return vec(100 if exists else None)
    expr = re.sub(r'http_requests_total\{([^}]+)\}', counter, expr)
    expr = re.sub(r'up\{[^}]+\}', vec(up), expr)
    return expr


def weighted_fixture(expr, warming=False):
    """Auth=10 req/s, Task=30 req/s. Different weights catch average-of-percentages bugs."""
    def both(auth, task):
        return "(" + fixture_vector(auth) + " or " + fixture_vector(task, "task-service") + ")"
    def rate(match):
        selector = match[1]
        if 'status="5xx"' in selector:
            return fixture_vector(1)  # Task has no error counter, or only a first sample.
        if 'status="4xx"' in selector:
            return both(2, 3)
        return both(10, 30)
    def samples(match):
        if 'status="5xx"' in match[1]:
            return both(2, 1) if warming else fixture_vector(2)
        return both(2, 2)
    expr = re.sub(r'count_over_time\(http_requests_total\{([^}]+)\}\[5m\]\)', samples, expr)
    expr = re.sub(r'rate\(http_requests_total\{([^}]+)\}\[5m\]\)', rate, expr)
    def counter(match):
        if 'status="5xx"' in match[1] and not warming:
            return fixture_vector(100)
        return both(100, 100)
    expr = re.sub(r'http_requests_total\{([^}]+)\}', counter, expr)
    return re.sub(r'up\{[^}]+\}', both(1, 1), expr)


def replica_fixture(expr, replicas, counters):
    """Evaluate real query structure with distinct replica/handler/status label sets."""
    empty = "(vector(0) unless on() vector(0))"

    def vector(value, labels):
        result = "vector(" + str(value) + ")"
        for key, val in labels.items():
            result = "label_replace(" + result + "," + json.dumps(key) + "," + json.dumps(val) + ',"",".*")'
        return result

    def union(items):
        return "(" + " or ".join(items) + ")" if items else empty

    def selected(selector, kind):
        status = re.search(r'status="([^"]+)"', selector)
        values = []
        for counter in counters:
            if status and counter["status"] != status[1]:
                continue
            value = counter[kind]
            if value is not None:
                labels = {"service": counter.get("service", "auth-service"), "pod": counter["pod"],
                          "handler": counter.get("handler", "/api"), "status": counter["status"]}
                values.append(vector(value, labels))
        return union(values)

    expr = re.sub(r'(rate|count_over_time)\(http_requests_total\{([^}]+)\}\[5m\]\)',
                  lambda m: selected(m[2], "rate" if m[1] == "rate" else "samples"), expr)
    expr = re.sub(r'http_requests_total\{([^}]+)\}', lambda m: selected(m[1], "value"), expr)
    return re.sub(r'up\{[^}]+\}', union([vector(up, {"service": "auth-service", "pod": pod})
                                       for pod, up in replicas.items()]), expr)


def replica_cases():
    def counter(pod, rate, status="2xx", samples=2, handler="/api", value=100):
        return dict(pod=pod, rate=rate, status=status, samples=samples, handler=handler, value=value)
    healthy = {"replica-a": 1, "replica-b": 1}
    # Expected tuple: RPS, 4xx percentage, 5xx percentage. None means no measurable value.
    return {
        "both_uninitialized": (healthy, [], (0, None, None)),
        "stable_plus_uninitialized": (healthy, [counter("replica-a", 10)], (10, 0, 0)),
        "both_idle": (healthy, [counter("replica-a", 0), counter("replica-b", 0)], (0, None, None)),
        "both_measurable": (healthy, [counter("replica-a", 10), counter("replica-b", 30)], (40, 0, 0)),
        "total_replica_warming": (healthy, [counter("replica-a", 10), counter("replica-b", None, samples=1)], (None, None, None)),
        "zero_first_sample": (healthy, [counter("replica-a", 10), counter("replica-b", None, samples=1, value=0)], (None, None, None)),
        "error_replica_warming": (healthy, [counter("replica-a", 10), counter("replica-b", 10), counter("replica-a", 0, "5xx"), counter("replica-b", None, "5xx", 1)], (None, None, None)),
        "new_handler_warming": (healthy, [counter("replica-a", 10), counter("replica-b", 10), counter("replica-a", None, samples=1, handler="/new")], (None, None, None)),
        "outside_rate_window": (healthy, [counter("replica-a", 10), counter("replica-b", None, samples=None)], (None, None, None)),
        "replica_down": ({"replica-a": 1, "replica-b": 0}, [counter("replica-a", 10), counter("replica-b", 30)], (None, None, None)),
        "targets_absent": ({}, [], (None, None, None)),
        "weighted_errors": (healthy, [counter("replica-a", 8), counter("replica-a", 2, "4xx"), counter("replica-b", 24), counter("replica-b", 3, "4xx"), counter("replica-b", 3, "5xx")], (40, 12.5, 7.5)),
    }


def regression_queries(red):
    panels = {p["id"]: p for p in red["panels"]}
    jobs = []
    for name, (replicas, counters, expected) in replica_cases().items():
        for pid, target_index, expected_index in [(2, 0, 0), (6, 0, 0), (4, 0, 1), (3, 0, 2), (8, 0, 1), (8, 1, 2)]:
            expr = expand(panels[pid]["targets"][target_index]["expr"])
            jobs.append({"case": name, "panel": pid, "expected": expected[expected_index],
                         "expr": replica_fixture(expr, replicas, counters)})
    return jobs


def latency_fixture(expr, idle=False, warming=None):
    """Independent histogram inputs; never depend on current application traffic."""
    expr = synthetic(expand(expr), "healthy_idle" if idle else "traffic_no_errors")
    buckets = "(" + " or ".join(
        'label_replace(' + fixture_vector(value) + ',"le","' + le + '","",".*")'
        for le, value in [("0.1", 5), ("0.5", 9), ("1", 10), ("+Inf", 10)]
    ) + ")"
    for metric, values in [("http_request_duration_seconds_bucket", buckets),
                           ("http_request_duration_seconds_count", fixture_vector(0 if idle else 10))]:
        samples = re.sub(r'vector\([0-9]+\)', 'vector(2)', values)
        if warming and metric.endswith(warming):
            samples = samples.replace("vector(2)", "vector(1)", 1)
        expr = re.sub(r'count_over_time\(' + metric + r'\{[^}]+\}\[5m\]\)', samples, expr)
        expr = re.sub(r'rate\(' + metric + r'\{[^}]+\}\[5m\]\)', values, expr)
        expr = re.sub(metric + r'\{[^}]+\}', values, expr)
    return expr


def validate_runtime(context, dashboards, query_url):
    service = kubectl_json(context, "-n", "monitoring", "get", "service", "monitoring-kube-prometheus-prometheus", "-o", "json")
    assert any(p["port"] == 9090 for p in service["spec"]["ports"])
    observed = []
    for dashboard in dashboards:
        for panel, target in queries(dashboard):
            expr = expand(target["expr"])
            series = api_query(query_url, expr)
            assert all(math.isfinite(float(s["value"][1])) for s in series), (panel["title"], "NaN/Inf")
            observed.append({"dashboard": dashboard["uid"], "panel": panel["title"], "refId": target["refId"], "series": len(series),
                             "sampleValues": [{"labels": s["metric"], "value": s["value"][1]} for s in series[:3]]})
    infra = next(d for d in dashboards if d["uid"] == "pfs-infrastructure")
    info = api_query(query_url, 'kube_pod_info{namespace="pfs"}')
    if info:
        labels = info[0]["metric"]
        for panel, target in queries(infra):
            if panel["id"] in [9, 10, 11, 12]:
                # Regex escaping is nested inside a PromQL quoted string.
                node_pattern = json.dumps(re.escape(labels["node"]))[1:-1]
                pod_pattern = json.dumps(re.escape(labels["pod"]))[1:-1]
                filtered = api_query(query_url, expand(target["expr"], node=node_pattern, pod=pod_pattern))
                assert filtered, (panel["title"], "Known pod removed by namespace/node/pod filters")
                assert all(s["metric"].get("pod") == labels["pod"] for s in filtered)
    red = next(d for d in dashboards if d["uid"] == "pfs-application-red")
    rate = next(p for p in red["panels"] if p["id"] == 6)["targets"][0]["expr"]
    errors = next(p for p in red["panels"] if p["id"] == 8)["targets"]
    cases = {
        "no_target": (None, None, None), "healthy_no_requests": (0, None, None),
        "healthy_idle": (0, None, None), "traffic_no_errors": (10, 0, 0),
        "traffic_errors": (10, 20, 10), "target_down": (None, None, None),
        "warming_up": (None, None, None), "error_warming_up": (10, 0, None),
    }
    for case, expected in cases.items():
        for expr, value in zip([rate, errors[0]["expr"], errors[1]["expr"]], expected):
            result = api_query(query_url, synthetic(expand(expr), case))
            if value is None:
                assert not result, (case, result)
            else:
                assert len(result) == 1 and math.isclose(float(result[0]["value"][1]), value, abs_tol=1e-8), (case, result)
        print("PASS PromQL fixture:", case, flush=True)
    for status, pid, index in [("4xx", 4, 1), ("5xx", 3, 2)]:
        expression = next(p for p in red["panels"] if p["id"] == pid)["targets"][0]["expr"]
        for case, expected in cases.items():
            result = api_query(query_url, synthetic(expand(expression), case))
            value = expected[index]
            if value is None:
                assert not result, ("aggregate", status, case, result)
            else:
                assert len(result) == 1 and math.isclose(float(result[0]["value"][1]), value, abs_tol=1e-8)
    for pid, expected in [(2, 40), (3, 2.5), (4, 12.5)]:
        expr = next(p for p in red["panels"] if p["id"] == pid)["targets"][0]["expr"]
        result = api_query(query_url, weighted_fixture(expand(expr)))
        assert len(result) == 1 and math.isclose(float(result[0]["value"][1]), expected, abs_tol=1e-8)
    expr = next(p for p in red["panels"] if p["id"] == 3)["targets"][0]["expr"]
    assert not api_query(query_url, weighted_fixture(expand(expr), warming=True))
    print("PASS: traffic-weighted aggregates and partially warming error counters", flush=True)
    regressions = regression_queries(red)
    for job in regressions:
        result = api_query(query_url, job["expr"])
        if job["expected"] is None:
            assert not result, (job["case"], job["panel"], result)
        else:
            assert len(result) == 1 and math.isclose(float(result[0]["value"][1]), job["expected"], abs_tol=1e-8), job
    print(f"PASS: {len(replica_cases())} individual-series/replica cases, {len(regressions)} assertions", flush=True)
    meta = api_query(query_url, 'count by(service,status) (http_requests_total{namespace="pfs"})')
    buckets = api_query(query_url, 'count by(le) (http_request_duration_seconds_bucket{namespace="pfs"})')
    # Latency must remain absent for an idle histogram (not 0 ms).
    latency = next(p for p in red["panels"] if p["id"] == 10)["targets"][0]["expr"]
    assert not api_query(query_url, latency_fixture(latency, idle=True))
    for metric in ["bucket", "count"]:
        assert not api_query(query_url, latency_fixture(latency, warming=metric)), ("Histogram warming", metric)
    for pid, expected in [(10, 100), (11, 750), (12, 950)]:
        expr = latency_fixture(next(p for p in red["panels"] if p["id"] == pid)["targets"][0]["expr"])
        result = api_query(query_url, expr)
        assert len(result) == 1 and math.isclose(float(result[0]["value"][1]), expected, abs_tol=1e-6)
    print("PASS: live panel queries, pod filters, RED synthetic edge cases and idle latency", flush=True)
    return {"context": context, "panelQueries": observed, "syntheticCasesPassed": list(cases), "trafficWeightedAggregatesVerified": True,
            "replicaCasesPassed": list(replica_cases()), "replicaAssertions": len(regressions),
            "quantilesOnSyntheticBucketsVerified": True, "idleLatencyAbsent": True,
            "warmingHistogramAbsent": True,
            "observedHttpLabels": [s["metric"] for s in meta], "observedBucketBounds": [s["metric"]["le"] for s in buckets]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", help="Opt in to read-only Prometheus API checks")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--render-grafana", action="store_true",
                        help="Only emit the existing Grafana resources and its ConfigMaps; no apply")
    args = parser.parse_args()
    if args.render_grafana:
        assert not args.context and not args.report, "Render mode cannot run tests or write a report"
        resources = [d for d in yaml.safe_load_all(command("kubectl", "kustomize", "k8s/logging")) if d]
        selected = [d for d in resources if (
            d["kind"] in ["Deployment", "Service", "NetworkPolicy"]
            and d["metadata"]["name"] == "pfs-grafana"
        ) or (d["kind"] == "ConfigMap" and d["metadata"]["name"].startswith((
            "pfs-grafana-datasources-", "pfs-grafana-dashboard-providers-", "pfs-grafana-dashboards-")))]
        assert len(selected) == 6 and all(d["metadata"]["namespace"] == "pfs-logging" for d in selected)
        print(yaml.safe_dump_all(selected, sort_keys=False))
        return
    dashboards, static = validate_static()
    report = {"checkedAtUtc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "static": static,
              "grafanaAuthenticationTested": False, "grafanaPodReplacementTested": False}
    if args.context:
        with prometheus_query_proxy(args.context) as query_url:
            report["prometheusRuntime"] = validate_runtime(args.context, dashboards, query_url)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"static": static, "runtimeExecuted": bool(args.context), "report": str(args.report) if args.report else None}, indent=2))


if __name__ == "__main__":
    main()
