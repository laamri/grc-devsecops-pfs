# DAST: ephemeral runner and authorized test environment

The baseline scan has two modes. Neither needs AWS credentials or creates AWS
resources. Both archive evidence and fail on Medium/High alerts (risk codes 2/3),
a missing or malformed report, or a technical scanner failure. No rule exclusion
or severity reduction is applied. ZAP baseline spiders GET links and passively
analyses responses; it does not run the active attack scanner. This is not a
complete authenticated/API audit or a browser-based functional test.

## Validate a branch using the local mode

Updating a PR targeting `develop` or `main` runs `.github/workflows/dast.yml` in
**local** mode, including draft PRs. For PR #31, push the feature branch yourself:

```powershell
git push origin feature/SCRUM-45-fiabiliser-pipeline
gh pr checks 31 --repo laamri/grc-devsecops-pfs
gh run list --repo laamri/grc-devsecops-pfs --workflow dast.yml --branch feature/SCRUM-45-fiabiliser-pipeline --limit 5
```

The `pull_request` event loads the PR workflow and checks out its test merge
commit. `run.json` records the tested SHA/ref/event. CI, Gitleaks, Trivy and the
existing gates remain required independent controls; DAST does not bypass them.
Only read permission is requested, checkout does not persist credentials, and
PR runs always select the ephemeral stack, regardless of `DAST_TARGET_URL`.

A manual dispatch requires a workflow supporting `workflow_dispatch` on the
repository's default branch. A `--ref` alone cannot register a missing workflow.
Once available, select **local** in the Actions UI or run:

```powershell
gh workflow run dast.yml --repo laamri/grc-devsecops-pfs --ref feature/SCRUM-45-fiabiliser-pipeline -f mode=local
```

The PR event is the validation route before a default-branch update; do not use
`pull_request_target`, grant write permissions or disable gates to force a run.
GitHub references: [events and workflow_dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).

## Local lifecycle and isolation

1. Allocate `pfs-dast-<run_id>-<run_attempt>` as the Compose project and image tag.
   Ignore local `.env` files and override MongoDB configuration with the disposable
   Compose MongoDB service. The frontend uses an automatically allocated loopback
   port so another project on port 3000 does not interfere.
2. Pull the pinned MongoDB image and build Auth/shared-backend and frontend before
   startup. Task has `pull_policy: never` and reuses that backend image.
3. Run `compose up --wait` with a 180-second health deadline. MongoDB must be
   healthy before Task; both API healthchecks must pass before frontend starts.
   Then check `/`, `/api/auth/health` and `/api/task/health` over the frontend's
   published port. An HTTP 200 and the expected service health payload are required.
4. Attach ZAP to `<project>_application`, targeting `http://frontend:3000`.
   Docker service DNS works on Linux runners without a permanent public URL.
   The five-minute spider bound and Medium/High gate remain active.
   `HOME=/tmp` and an explicit ZAP data directory (`-z '-dir /tmp/zap'`)
   allow the runner UID to write its configuration even when that UID has no
   passwd entry inside the scanner image. HOME alone does not set Java's home.
5. With `always()`, collect Compose state/logs and remove only the scanner bearing
   this run's `pfs.dast.project` label, then `compose down --volumes
   --remove-orphans` with this exact project and file. No host-wide prune or
   command against other Docker projects is used. Cleanup errors remain failures.
6. Upload JSON/HTML ZAP reports, `run.json`, `readiness.json`, Compose state/logs
   when available, including when a scan or gate fails. A successful upload alone
   does not validate the scan. GitHub's runner is ephemeral; forced runner loss
   can prevent an `always()` step from finishing.

The helper can also be run locally from a clean checkout (Docker/Compose and
Python required). Choose a new project name and keep the environment for all
commands. In PowerShell:

```powershell
$env:COMPOSE_PROJECT_NAME = 'pfs-dast-local-' + (Get-Random -Maximum 99999999)
$env:SCAN_MODE = 'local'
try {
    python scripts/dast_compose.py up
    if ($LASTEXITCODE -ne 0) { throw 'DAST stack startup failed' }
    # Run baseline on this project's application network as in dast.yml.
} finally {
    python scripts/dast_compose.py logs
    python scripts/dast_compose.py down
}
```

Do not launch a second test using the same project name. Test volumes are
explicitly disposable; production Compose configuration/volumes are unchanged.

## Authorized external URL (existing mode)

Manual mode defaults to **external** to preserve the existing URL procedure.
Provide `target_url`, or configure repository variable `DAST_TARGET_URL` with an
explicitly authorized test URL. The weekly schedule remains external and is
skipped when that variable is absent. Scheduled workflows use the default branch.

```powershell
gh workflow run dast.yml --repo laamri/grc-devsecops-pfs --ref feature/SCRUM-45-fiabiliser-pipeline -f mode=external -f target_url=https://authorized-test.example.invalid
```

The example URL must be replaced with your approved environment. Missing,
non-HTTP(S) and whitespace-containing targets fail validation. No external scan
is authorized merely by accepting the URL syntax. Do not scan production or a
third-party system without explicit authorization. External scans retain host
network access on the Linux runner; Compose is not started for this mode.

## Evidence and remaining GitHub checks

Download `dast-reports-<run_id>-<run_attempt>` and check the JSON findings, HTML, readiness and
run metadata. Record low findings for triage. A false positive needs a documented
review and evidence; do not hide an entire rule or lower the gate.

After the branch push, verify the PR DAST actually ran, built the branch images,
passed readiness, produced a real ZAP report and applied the Medium/High gate.
Check cleanup and the artifact even on failure. External URL scanning and the
weekly schedule need separate validation under their authorized conditions.
Local test results do not prove a GitHub run succeeded.

## Frontend fixes required by the first real local scan

The first successful baseline process returned 0 with `-I`, but the independent
JSON gate correctly failed on two Medium alert types: missing CSP (10038) and
missing anti-clickjacking protection (10020). Low alerts identified the
X-Powered-By header (10037) and missing nosniff (10021).

The frontend now sends a nonce-based CSP, frame-ancestors 'none', X-Frame-Options
DENY and nosniff, and disables X-Powered-By. A fresh cryptographic nonce is
forwarded to Next.js rendering on every HTML request. Cached component/PPR shell
configuration was removed and the root layout waits for a request: static/PPR
scripts cannot receive a per-request nonce. HTML therefore uses dynamic rendering
and private/no-store caching; consider this performance tradeoff before deployment.

Application inline styles were moved to a CSS module, preserving their values
without allowing unsafe-inline in production. The browser regression checks
functional task creation/reload, CSP violations and nonce renewal. Framework
development mode alone allows unsafe-eval for debugging, as Next.js requires;
the production image does not. No scanner rule is ignored to accept this policy.

Local validation on 2026-12-12: four healthy Compose services, nine workflow
tests, four lifecycle/readiness tests, three Next runtime tests, actionlint and
Semgrep passed. The real browser created/reloaded a task without CSP violations
and confirmed fresh nonces. Final ZAP 2.17.1 and the Medium/High gate both exited
0: only informational rule 10109 remained (no Low/Medium/High alerts).
Cleanup removed all containers, networks and volumes of each dedicated test
project, including the failed scanner attempt. See the
[metadata-only validation evidence](evidence/scrum45/dast-local-validation.json).
Raw local JSON/HTML reports and diagnostics remain outside Git in
`%TEMP%/scrum45-local-dast`. No external URL scan or GitHub DAST run was performed.

ZAP reference: [baseline scan and exit codes](https://www.zaproxy.org/docs/docker/baseline-scan/).
