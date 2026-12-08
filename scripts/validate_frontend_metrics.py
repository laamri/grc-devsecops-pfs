"""Validate a built standalone frontend using isolated Docker containers only.

Usage: python scripts/validate_frontend_metrics.py IMAGE [REPORT.json]
No image build, Kubernetes deployment, backend or database access is performed.
"""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8").strip()


def request(url, method="GET"):
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, method=method), timeout=3
        ) as response:
            return response.status, response.headers, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read().decode()


def main(image, report_path=None):
    prefix = "pfs-frontend-metrics-" + uuid.uuid4().hex[:10]
    containers = []
    volume = prefix + "-runtime"
    run("docker", "volume", "create", volume)
    try:
        # Model the writable .next volume and fsGroup ownership used by kind.
        run("docker", "run", "--rm", "--user", "0:0", "--network", "none",
            "--mount", f"type=volume,source={volume},target=/runtime",
            "--entrypoint", "sh", image, "-c",
            "cp -R /app/.next/. /runtime/ && chown -R 10001:10001 /runtime")

        for enabled in (True, False):
            name = prefix + ("-enabled" if enabled else "-disabled")
            containers.append(name)
            args = ["docker", "run", "-d", "--name", name,
                    "-p", "127.0.0.1::3000", "-p", "127.0.0.1::9464"]
            if enabled:
                args += ["--user", "10001:10001", "--read-only", "--cap-drop", "ALL",
                         "--security-opt", "no-new-privileges",
                         "--mount", f"type=volume,source={volume},target=/app/.next",
                         "-e", "PFS_METRICS_ENABLED=true"]
            run(*args, image)
            app = "http://" + run("docker", "port", name, "3000/tcp")
            metrics = "http://" + run("docker", "port", name, "9464/tcp")
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                try:
                    if request(app + "/")[0] == 200:
                        break
                except (OSError, urllib.error.URLError):
                    pass
                if run("docker", "inspect", "--format", "{{.State.Running}}", name) != "true":
                    raise RuntimeError(run("docker", "logs", "--tail", "20", name))
                time.sleep(1)
            else:
                raise RuntimeError("Frontend did not become ready")

            assert request(app + "/metrics")[0] == 404
            if enabled:
                assert run("docker", "exec", name, "id", "-u") == "10001"
                for _ in range(2):
                    status, headers, body = request(metrics + "/metrics")
                    assert status == 200 and "text/plain" in headers["Content-Type"]
                    for metric in ("process_cpu_seconds_total",
                                   "process_resident_memory_bytes",
                                   "nodejs_heap_size_used_bytes",
                                   "nodejs_eventloop_lag_seconds",
                                   "nodejs_gc_duration_seconds",
                                   "process_start_time_seconds"):
                        assert metric in body, metric
                assert request(metrics + "/")[0] == 404
                assert request(metrics + "/metrics", method="POST")[0] == 404
                # Assert consistency without printing cryptographic material.
                check = """
const fs=require('node:fs'),assert=require('node:assert/strict');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const p=read('.next/server/preview-props.json');
assert.deepEqual(p,read('.next/prerender-manifest.json').preview);
assert.equal(Buffer.from(read('.next/server/server-reference-manifest.json')
  .encryptionKey,'base64').length,32);
for(const field of ['previewModeSigningKey','previewModeEncryptionKey'])
  assert.equal(p[field].length,64);
for(const file of ['.next/server/preview-props.json','.next/prerender-manifest.json',
  '.next/server/server-reference-manifest.json','.next/server/server-reference-manifest.js'])
  assert.equal(fs.statSync(file).mode & 0o777,0o600);
console.log('Runtime keys valid, consistent and mode 0600');
"""
                run("docker", "exec", name, "node", "-e", check)
                print("Enabled: metrics verified on 9464, hardened UID 10001, runtime keys OK", flush=True)
            else:
                try:
                    request(metrics + "/metrics")
                except (OSError, urllib.error.URLError):
                    pass
                else:
                    raise AssertionError("Metrics port is available without enabling metrics")
                print("Disabled: application available, metrics listener absent", flush=True)

        result = {"image": image, "imageId": run("docker", "image", "inspect",
                  "--format", "{{.Id}}", image), "metricsPort": 9464,
                  "metricsEnabledAndDisabledVerified": True,
                  "applicationPortMetricsStatus": 404,
                  "hardenedRuntimeVerified": True, "runtimeKeysVerified": True}
        if report_path:
            output = Path(report_path)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
    finally:
        for name in reversed(containers):
            subprocess.run(["docker", "rm", "-f", name], check=False,
                           stdout=subprocess.DEVNULL)
        subprocess.run(["docker", "volume", "rm", volume], check=True,
                       stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main(*sys.argv[1:])
