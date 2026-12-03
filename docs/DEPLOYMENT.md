# Deployment

How to run the detector locally and as a container, and what to configure when
exposing it. The API is a plain FastAPI/uvicorn service; the trained artifact is
mounted at runtime, never baked into the image.

## 1. Local setup

Python **>= 3.11** is required (the current dependency ranges resolve to
pandas 3.x / scikit-learn 1.9, which need 3.11+). The project is developed and
verified on **Python 3.13**. CI runs on 3.11 and 3.12.

```bash
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate

# Runtime dependencies (API, training, and evaluation) in the checkout
pip install -e .

# Test and quality tools for development/CI
pip install -e ".[dev]"

# Existing requirements-file installs remain supported
pip install -r requirements.txt -r requirements-dev.txt

# Optional: replicate the exact tester environment (Python 3.13 pins)
pip install -r requirements.txt -c constraints.txt
```

`constraints.txt` is the tester's `pip freeze` (Python 3.13.3, macOS arm64). It
is a reproduction aid, not a compatibility promise for other platforms; the
bounded ranges in `pyproject.toml` are the package contract. Requirements files
mirror runtime and development dependencies for Docker and existing workflows.
The wheel includes the web UI assets inside the `api` package, so an installed
wheel can serve the complete UI outside the source checkout. Root datasets and
model artifacts are intentionally not packaged; supply a trusted model through
`SMSD_MODEL_PATH` or the documented working-directory model location.

For a reproducible no-corpus demo, `make demo` uses only tracked synthetic CSV
fixtures, writes an ignored candidate at `models/demo_synthetic.pkl`, runs the
internal split and synthetic holdout evaluation, and smoke-tests the API
against that candidate. It does not start a server or replace the configured
serving artifact. Do not interpret its scores as deployment performance
evidence. Override `DEMO_MODEL` and `DEMO_EVALUATION` to direct outputs outside
the checkout during isolated packaging checks.

## 2. Train (artifact required before serving)

```bash
python -m src.train                 # writes models/spam_detector_v1.pkl (+ sidecar .metadata.json)
python -m src.evaluate              # held-out metrics, threshold sweep, synthetic PH holdout
```

- `data/raw/spam.csv` (base corpus) is operator-supplied, required for the
  default full training run, and **not committed**. Its provenance and license
  are unknown until the operator verifies them; do not assume it is UCI data.
  See [data/raw/README.md](../data/raw/README.md) for the verified UCI import
  process. Training can use an imported corpus explicitly with
  `python -m src.train --data data/raw/imported/uci_sms_spam.csv`.
- The synthetic Philippine CSVs are committed and merged automatically.
- The artifact is a joblib-serialized **bundle** (model pipeline + decision
  threshold + label mapping + training config + data-source hashes + version
  metadata + metrics), with a human-readable
  `models/spam_detector_v1.metadata.json` sidecar. After serialization, the
  trainer hashes the exact bundle bytes and writes `artifact_sha256` to that
  sidecar. The loader checks the digest before deserialization and deserializes
  the same bytes it checked. A mismatch fails readiness. Older bundles with a
  missing sidecar or missing hash still load with a warning; malformed sidecars
  and mismatches fail closed. `models/` is git-ignored — artifacts travel
  through a registry/volume, not Git.
- `joblib.load()` can execute code from a malicious pickle. Load artifacts only
  from a trusted build/release process; do not accept model uploads. The
  sidecar is a consistency check, not a trust anchor: an attacker able to
  replace both files can replace the hash too. For an independent pin, set
  `SMSD_MODEL_SHA256` to a trusted 64-character digest (for example,
  `shasum -a 256 models/spam_detector_v1.pkl`). The release workflow below
  provides keyless signatures and attestations for published wheel/model
  files. Neither hashes nor signatures make a malicious pickle safe.
- Feature version 2.2.0 adds optional char/combined TF-IDF modes without
  changing 2.1.0 word-only preprocessing. The loader accepts that prior mode
  only after checking fitted vectorizer settings and input columns; a version
  label alone does not establish compatibility. Incompatible feature modes or
  schemas still fail readiness.
- Each analysis result carries its own model version, decision threshold, and
  suspicious-band threshold. The UI, copied summary, and batch CSV use these
  per-result values, so delayed `/model-info` metadata cannot relabel an existing
  result.
- The API resolves `SMSD_MODEL_PATH` at startup; when it is unset, code defaults
  to `models/spam_detector_v1.pkl`. Check the running instance with
  `GET /model-info` because a local file or candidate training run does not
  prove what a separately hosted demo serves. On 2026-10-21, the local API at
  `127.0.0.1:8000` reported `spam_detector_v1` (schema 1, feature version
  unknown, threshold 0.50, uncalibrated, with no training-data provenance in
  the response). Its warning identifies it as a legacy artifact; readiness and
  inference still work. The API reports the artifact version but does not
  expose its resolved filesystem path, so this observation identifies the
  model reported by that local process, not the bytes used by a separate hosted
  demo. The
  locally present `spam_detector_v2_1.pkl` is a separate ignored artifact and
  is not the configured fallback.
- For the authoritative current CLI flags run `python -m src.train --help` and
  `python -m src.evaluate --help`.

### Verify and publish signed release artifacts

The release workflow runs only when a published GitHub release uses a `v*` tag.
Before publishing the release, attach the model bundle and its same-stem
`.metadata.json` sidecar (for example,
`spam_detector_v1.pkl` and `spam_detector_v1.metadata.json`) to a draft release.
The workflow checks their hash without deserializing the model, builds the wheel
from the tagged source, then creates GitHub provenance attestations and keyless
Sigstore signatures for the wheel, model bundle, and sidecar. The signature
bundles are attached to the release. The Sigstore action also re-uploads and
signs GitHub's generated source archives when release signing is enabled. The
workflow skips a wheel upload on retry only when the existing release asset has
the same SHA-256; a same-name asset with different bytes fails closed. The
workflow file must already exist on the repository's default branch for GitHub
to run a release-triggered workflow.

Only attach a model approved for public release. A signature binds exact file
bytes to the repository workflow and tag; it does not establish the model's
training-data provenance, privacy approval, calibration, or performance. The
model bundle is supplied as a release asset because model files and training
data are intentionally not committed to Git. The GitHub attestation for that
model records that the release workflow processed the submitted bytes; it does
not prove how the model was trained.

After downloading the wheel/model/sidecar and their `.sigstore.json` bundles,
verify each Sigstore signature and GitHub attestation. Replace `vX.Y.Z` with
the published tag:

```bash
RELEASE_TAG=vX.Y.Z
WORKFLOW_IDENTITY="https://github.com/KhangTran69/sms-spam-detector/.github/workflows/release-provenance.yml@refs/tags/${RELEASE_TAG}"

for artifact in ./*.whl ./*.pkl ./*.metadata.json; do
  cosign verify-blob "$artifact" \
    --bundle "${artifact}.sigstore.json" \
    --certificate-identity "$WORKFLOW_IDENTITY" \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com
  gh attestation verify "$artifact" --repo KhangTran69/sms-spam-detector
done
```

These checks authenticate the artifact against the GitHub workflow identity
and release tag. Review the tag and workflow changes before trusting a verified
pickle; verification does not neutralize pickle code execution.

## 3. Serve locally

```bash
uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
# UI:      http://127.0.0.1:8000/
# Docs:    http://127.0.0.1:8000/docs
# Health:  http://127.0.0.1:8000/health
# Ready:   http://127.0.0.1:8000/ready
```

`make serve` uses the project CLI preflight and wraps this with `--reload` for
development. It reports missing Python packages before startup and warns when the
configured model artifact is absent. In that case the UI and liveness endpoint
still start, but readiness and analysis return 503 until a model is available.
Run it in a terminal that stays open; closing that terminal or pressing Ctrl-C
stops the foreground server. Use `--workers N` for more concurrency once memory
permits (the model is loaded lazily per process;
each worker holds its own copy). Do not use `--reload` in production.

### Keep a local macOS server running after closing the terminal

From the checkout root, install the per-user LaunchAgent with the same Python
environment used for the project:

```bash
make macos-install PORT=8000
# Optional model override:
make macos-install PORT=8001 MODEL=/absolute/path/to/trusted-model.pkl
make macos-status
make macos-restart
make macos-stop
make macos-uninstall
```

The equivalent command is `.venv/bin/python -m api.macos_service <action>`.
Install records the current checkout and Python executable in
`~/Library/LaunchAgents/com.ph.smsd.plist`. The service starts at login, binds
only to `127.0.0.1`, and launchd restarts it after an unexpected failure. Keep
the checkout in place; after moving it or its virtual environment, uninstall
and install the agent again. `status` reports whether the job is loaded, whether
the API answers `/health`, and whether its model passes `/ready`.

Message-free logs live under `~/Library/Logs/ph-smsd/`. The service writes no
SMS text to its logs. If the configured port is occupied, the service exits
with the actionable `api.cli` diagnostic and launchd applies its restart
throttle. Inspect the listener with
`lsof -nP -iTCP:8000 -sTCP:LISTEN`; stop only a process you have identified as
this detector, or reinstall on a free port. A loaded job with unavailable API
means startup did not complete; check `service.err.log` and run
`.venv/bin/python -m api.macos_service status` before retrying.

### Keep a local Linux server running after closing the terminal

On a machine using systemd, a user service can supervise the local server and
restart it after an unexpected failure. Create
`~/.config/systemd/user/smsd.service`, replacing the paths with the checkout's
absolute path:

```ini
[Unit]
Description=Local Philippine SMS detector

[Service]
WorkingDirectory=/absolute/path/to/sms-spam-detector
Environment=SMSD_MODEL_PATH=/absolute/path/to/sms-spam-detector/models/spam_detector_v1.pkl
ExecStart=/absolute/path/to/sms-spam-detector/.venv/bin/smsd-serve --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
```

Then run `systemctl --user daemon-reload` and
`systemctl --user enable --now smsd.service`. Check it with
`systemctl --user status smsd.service`; read message-free service output with
`journalctl --user -u smsd.service`. It remains bound to localhost. To have the
user service start at machine boot without an active login session, enable user
lingering through the machine administrator. This example is for Linux/systemd;
other operating systems need their native service manager.

### Verify or restart the local process safely

Check the page shell and its entry assets as well as API health; a live process
can still be serving stale code or an incomplete package:

```bash
for path in / /static/app.js /static/styles.css /manifest.webmanifest /sw.js /health /ready /model-info; do
  printf '%s ' "$path"
  curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' "http://127.0.0.1:8000$path"
done
```

On macOS, identify the listener and inspect both its command and working
directory before stopping anything:

```bash
lsof -nP -iTCP:8000 -sTCP:LISTEN
# Replace 12345 below with the PID reported by lsof.
ps -p 12345 -o pid=,command=
lsof -a -p 12345 -d cwd
```

Only if that PID is the detector's Uvicorn process and its working directory is
this checkout, stop that specific process with `kill -TERM 12345`, replacing
`12345` with the verified PID. Then start the server in a terminal from the repository root with
`.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers` and
repeat the route checks. If the listener belongs to another project or the
identity is unclear, leave it running and use a free port such as 8001. Do not
use a broad `pkill uvicorn` command. The detector does not log SMS contents;
retain only message-free status codes and route names when diagnosing failures.

The home page, manifest, service worker, and allowlisted static bundle assets
return a sanitized `ui_unavailable` 503 if a bundled file is missing or
unreadable. Unknown static asset names return 404. Reinstall the package or run
from a complete checkout. A 200 from `/health` alone proves only that the
process is alive; verify the UI routes and `/ready` separately.

The wheel smoke check builds the package, installs it into a clean temporary
environment, changes outside the checkout, and verifies that Python imports
and UI assets come from the installed wheel. It checks missing-model readiness,
then injects a small in-memory synthetic classifier to exercise readiness and
analysis. Run it with `python scripts/wheel_smoke.py`; it never writes into the
serving model path. Static assets support GET and HEAD; successful responses
use `Cache-Control: no-cache`, and unknown names and traversal attempts return
404. CI also runs a Chromium behavior suite at a 360px viewport.

The **Compare messages** tab is part of the bundled static UI. It submits two
messages together through `POST /analyze/batch`; comparison inputs are not saved
in history. After updating static UI assets, update the asset query identifiers
in `api/web/index.html` and `api/web/sw.js` and increment the service-worker
cache name together. The install step waits for all shell downloads and removes
only a failed candidate cache, preserving the previous release.

The service worker installs a versioned shell into a new release cache and
waits for every asset write to finish before it activates. If any download
fails, it deletes only the incomplete candidate cache and leaves the previous
worker and shell available. Once active, it serves exact release URLs from its
own cache; it does not write network responses into that cache, avoiding
mixed-version HTML, CSS, and JavaScript. A missing cached shell file can be
fetched online but is not cached at runtime; if offline, the worker returns a
small no-store 503 response. Only a subsequent successful worker installation
replaces the shell. API routes and message-bearing requests are never cached.

Threshold evaluation diagnostics distinguish absent metadata, malformed or
contradictory policy metadata, changed validation candidates, artifact-threshold
mismatches, and a correctly retained default under `cv-robust`. A matching data
hash alone is not enough to call the recorded policy consistent.

To run the automated browser suite locally, use `npm ci`,
`npx playwright install chromium`, and `npm run test:browser`. It verifies
mocked UI states plus real localhost analysis through a temporary model trained
from tracked synthetic fixtures. The browser run checks missing-model readiness
separately from API reachability, service failure/recovery without resubmitting a
message, the real missing-model 503, an interrupted analysis response, mobile
reflow, and offline shell behavior. It blocks external requests during the real
API scenario. Automated accessibility checks do not replace manual
screen-reader testing.

Smoke test:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/ready
curl -s -X POST http://127.0.0.1:8000/predict \
  -H 'Content-Type: application/json' \
  -d '{"message":"BDO: Your account is locked. Verify here: http://bit.ly/fakebdo"}'
```

## 4. Docker

The image is built from `python:3.12-slim` in two stages (dependency install,
then a minimal runtime). It installs `requirements.txt` only, copies `src/`,
and `api/` (including `api/web/`), runs as **non-root uid 10001**, exposes 8000, and defines a
stdlib-Python `HEALTHCHECK` against `/health` (curl is not in the slim image).
OCI labels are set in the Dockerfile.

**The model artifact is not in the image.** `models/*.pkl` is git-ignored and
excluded by `.dockerignore`; the image contains no data or artifacts. Mount a
read-only models directory and point `SMSD_MODEL_PATH` at the bundle.

```bash
docker build -t philippine-sms-spam-detector:local .

docker run --rm -p 127.0.0.1:8000:8000 \
  -v "$PWD/models:/app/models:ro" \
  -e SMSD_MODEL_PATH=/app/models/spam_detector_v1.pkl \
  -e SMSD_CORS_ORIGINS="http://127.0.0.1:8000,http://localhost:8000" \
  philippine-sms-spam-detector:local
```

### Docker Compose

```bash
python -m src.train            # create ./models/spam_detector_v1.pkl on the host first
docker compose build
docker compose up -d
docker compose ps              # health status
docker compose logs -f api
docker compose down            # add -v only if you know what you are deleting
```

The default Compose setup uses the process-local limiter. To share limits across
multiple API workers or replicas, start the optional Redis profile:

```bash
docker compose --profile redis up -d --wait redis
SMSD_REDIS_URL=redis://redis:6379/0 docker compose --profile redis up -d --wait api
docker compose --profile redis ps
```

The profile's Redis service has no published host port and disables disk
persistence; it stores only expiring rate-limit counters. For a non-container
install, add the optional client with `python -m pip install -e ".[redis]"` and
set `SMSD_REDIS_URL` to a reachable Redis URL. Keep any URL credentials in a
secret store or local environment, never in Git. The default production
policy fails closed; if a Redis client can be constructed but the startup
probe fails, readiness and protected requests fail safely until Redis
recovers. If client construction fails, repair configuration or dependencies
and restart. Development defaults to fail-open: a failed startup probe falls
back to a process-local limiter until restart; a runtime Redis failure permits
the request and retries Redis on the next request. Fail-open limits are not
shared during outages. Redis keys contain a SHA-256 digest of the direct
client address and short-lived counters only; SMS content is never sent to
Redis.

`docker-compose.yml` binds the port to loopback, mounts `./models:/app/models:ro`,
sets model/CORS/feedback environment variables, uses `restart: unless-stopped`, runs the same
`/health` healthcheck, drops all Linux capabilities with
`no-new-privileges`, and caps resources (1 CPU / 512 MiB limit; 0.25 CPU /
256 MiB reservation). Adjust limits for your workload.

If `/ready` returns 503 while `/health` is 200, the artifact is missing or
incompatible — check the mount path and `SMSD_MODEL_PATH`.

## 5. Environment variables

These variables are read by the application. Keep `SMSD_REDIS_URL` credentials
and reverse-proxy private keys in a secret store or local environment; do not
commit them.

| Variable | Default | Meaning |
|---|---|---|
| `SMSD_ENV` | `development` | Set to `production` to reject legacy bare-pipeline artifacts at readiness and inference and force anonymous feedback off. |
| `SMSD_ALLOW_LEGACY_MODEL` | `false` | Explicit development-only override for a legacy artifact while `SMSD_ENV=production`; avoid using it for deployed traffic. |
| `SMSD_MODEL_PATH` | `models/spam_detector_v1.pkl` (repo-relative, resolved from the project root; `/app/models/spam_detector_v1.pkl` in the container) | Path to the joblib model bundle to load. Must be readable by the runtime user; mount `models/` read-only. |
| `SMSD_MODEL_METADATA_PATH` | Adjacent `.metadata.json` path | Optional custom metadata sidecar path. When set, that sidecar and its `artifact_sha256` are required. |
| `SMSD_MODEL_SHA256` | unset | Optional independent 64-character expected SHA-256 for the exact model file, checked before deserialization in addition to the sidecar. Use a trusted digest; see the pickle warning above. |
| `SMSD_TRANSFORMER_MODEL_PATH` | unset | Optional path to an existing local XLM-RoBERTa sequence-classification directory. Unset keeps the service linear-only. The server loads it on CPU and never downloads weights. |
| `SMSD_TRANSFORMER_CONFIDENCE_BAND` | `0.10` | Finite value in `[0, 0.5]`; only a calibrated linear score strictly within this distance of the artifact threshold is routed to the optional local transformer. Routed decisions use that transformer's validation-selected threshold from `smsd-provenance.json`. |
| `SMSD_CORS_ORIGINS` | `http://127.0.0.1:8000,http://localhost:8000` | Comma-separated allowlist of browser origins. Wildcard `*` entries are ignored, and an empty/wildcard-only value falls back to the default local origins; credentials are disabled. Set your reverse-proxy origin (e.g. `https://sms.example.org`) if the UI is served from a different origin. |
| `SMSD_FEEDBACK_ENABLED` | `false` | Enables optional anonymous label correction in non-production environments. Production mode always disables it; stale model-version reports are rejected. |
| `SMSD_FEEDBACK_PATH` | `data/feedback/reports.jsonl` | Local JSONL queue containing selected labels, broad category, timestamp, and model version only; never SMS text. Compose stores it in the named `smsd_feedback` volume. |
| `SMSD_RATE_LIMIT_PER_MINUTE` | `60` | Sliding-window limit per direct client address across anonymous prediction endpoints. Uses Redis when `SMSD_REDIS_URL` is set and healthy; otherwise it is process-local. |
| `SMSD_RATE_LIMIT` | `0` | Optional additional per-address limit shared by the request-body middleware for prediction and feedback routes. Zero disables this legacy limit. |
| `SMSD_RATE_LIMIT_WINDOW` | `60` | Window in seconds for the optional `SMSD_RATE_LIMIT` limit. |
| `SMSD_REDIS_URL` | unset | Optional Redis connection URL to share rate limits across workers. Keep credentials in a secret store. If unset, limits remain process-local and a trusted gateway limit is required for public replicas. |
| `SMSD_MAX_IN_FLIGHT_WRITES` | `16` | Maximum simultaneous non-GET/HEAD/OPTIONS requests per API process. Excess writes receive a no-store 503 `service_busy` with Retry-After 5. Size for target hardware; not a shared cluster budget. |
| `SMSD_BODY_TIMEOUT_SECONDS` | `10` | Total ASGI body upload deadline in seconds, independent of chunk count; expiration returns 408. Also configure ingress connection and body deadlines. |
| `SMSD_RATE_LIMIT_FAILURE_MODE` | `closed` in production, `open` in development | Redis failure policy when Redis is configured: `closed` returns a safe 503 and blocks readiness after failed startup; `open` permits traffic during a Redis outage. Only choose `open` behind an independently enforced gateway limit. |
| `SMSD_METRICS_TOKEN` | unset | Operator secret for `/metrics` and the two JSON metrics routes in production, including their `/v1` aliases. Without a token, those routes return 404. |
| `SMSD_ADMIN_TOKEN` | unset | Operator secret for process-local `POST /admin/reload-model`. Production requires a single token of 32–512 visible ASCII characters excluding commas, distinct from the metrics token. A reused metrics credential disables model reload (404) while read-only metrics remain available. Keep the endpoint on a private operator path. |
| `SMSD_TRUSTED_PROXIES` | unset | Optional comma-separated proxy CIDRs for private deployments. Leave empty for the direct-peer gateway configuration checked by the offline preflight. |
| `SMSD_MONITOR_BASELINE_PATH` | unset | Optional private JSON score baseline, matched to the exact artifact hash, model version and calibrated linear spam-score semantics. Invalid or incompatible baselines disable drift comparison, not inference. |

- There is **no** `PORT`, log-level, or prediction decision-threshold environment variable. Pass
  host/port/log level to uvicorn on the command line
  (`uvicorn api.main:app --host 0.0.0.0 --port 8000 --log-level info --no-access-log --no-proxy-headers`). Prediction
  thresholds come from the linear artifact (`GET /model-info`); the separate
  transformer routing band is optional and does not change that decision threshold.
- Request limits are constants: max message length 10,000 chars, batch 1–50
  messages and 200,000 chars total, request body ≤ 1 MB. The ASGI middleware
  reads streamed bodies before JSON parsing and enforces the cap without
  `Content-Length`; it keeps the capped chunks and briefly joins them before
  dispatch, so concurrent requests can use several megabytes each. These
  limits are not env-configurable. Set matching ingress limits and
  request/read timeouts and concurrency limits before exposing the API
  publicly. Use Redis or a gateway rate limit to share limits across workers.
- The request body cap and security headers share one ASGI middleware. Without
  a healthy Redis backend, the in-process limiter is not shared across workers
  or instances, so configure a shared gateway rate limit plus ingress
  request/read timeouts and concurrency limits for public deployments.
- No third-party API keys are needed. TLS private keys belong in the reverse
  proxy's secret store, outside the repository and image.

## 6. Health and readiness

| Endpoint | Semantics | Use |
|---|---|---|
| `GET /health` | Liveness only. Always 200 when the process is up; never loads the model. Body: `{"status":"ok","model_loaded":bool,"model_version":str|null}`. | Container/orchestrator liveness probe, dashboards. |
| `GET /ready` | Readiness gate. Checks a configured strict Redis backend and loads/verifies the artifact; 200 when ready, 503 (`rate_limiter_unavailable` or `model_unavailable`) on failure. | Deploy gate, load-balancer readiness, "is it safe to send traffic?" |
| `GET /model-info` | JSON-safe metadata: version, schema version, classes, thresholds, bands, training data info, synthetic-data note, metrics, warnings. | Debugging, audit, UI threshold display. |
| `GET /metrics/operations` | Process-local aggregate request count, coarse route/status groups, rolling p50/p95 latency. No SMS text or client identifiers. Production requires the `X-SMSD-Metrics-Token` header. | Operator-only service diagnostics; not a cross-replica metrics system. |
| `GET /metrics/distribution` | Rolling linear spam-score distribution and drift. Without a compatible baseline, drift status is `no_baseline_configured`. Production requires the same metrics token. | Operator-only diagnostics, not labeled field accuracy. |
| `GET /metrics` | Prometheus-format process-local counters and score summaries: `smsd_route_requests_total`, `smsd_status_responses_total`, `smsd_feedback_reports_total`, and `smsd_model_info` are among the fixed-name series. Production requires the same metrics token. | Operator scrape target. |

Notes:

- The Docker `HEALTHCHECK` deliberately uses `/health`: it never loads the
  model, so a fresh process can be "healthy" (liveness) while `model_loaded` is
  still `false` until `/ready` or the first model-using request triggers the
  lazy load. Gate rollout on `/ready` (or `/model-info`), not on the Docker
  health status alone.
- Model loading is lazy (first request) but `/ready` forces/verifies it, so a
  deploy gate catches a bad artifact before users do. A missing artifact returns
  a stable `503` error envelope, not a crash.
- Do not use `/predict` as a healthcheck; it costs inference and requires a
  message.

## 7. Reverse proxy and TLS

Terminate TLS at a reverse proxy and keep the app on a private network. Example
nginx (adjust names and certificate paths, which live outside this repo):

```nginx
server {
    listen 443 ssl http2;
    server_name sms.example.org;

    ssl_certificate     /etc/letsencrypt/live/sms.example.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/sms.example.org/privkey.pem;

    client_max_body_size 1m;          # match the API body cap
    add_header Strict-Transport-Security "max-age=31536000" always;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
        # Do NOT log request bodies; the API receives message text in POST bodies.
    }
}

server {
    listen 80;
    server_name sms.example.org;
    return 301 https://$host$request_uri;
}
```

- Redirect HTTP → HTTPS; use HSTS once you are sure TLS persists.
- Keep `client_max_body_size` aligned with the 1 MB API cap and set sensible
  request timeouts and shared rate limits at the proxy.
- Disable proxy access-log body capture and any APM body sampling; see
  [PRIVACY.md](PRIVACY.md).
- Restrict egress from the container (it needs none at runtime).
- The UI is same-origin by default; only add extra origins to
  `SMSD_CORS_ORIGINS` when you actually split UI/API origins.

## 8. Operations

**Resource expectations.** Inference is cheap: a few hundred MB RSS for the
sklearn pipeline plus the Python runtime; 512 MiB is a comfortable limit for
SMS-length requests. CPU is bursty; 1 CPU handles local/UI traffic. Scale out
(replicas behind the proxy) rather than up. Keep model loading lazy so startup
is fast; use `/ready` after each start.

**Startup order.** Mount models → start container → wait for `/ready` → send
traffic. A missing model is a configuration error, not a reason to fall back to
a fake/stub prediction: the API returns 503 instead.

**No secrets in Git.** The repository contains no credentials; `.env` is
git-ignored. Do not add TLS keys, registry tokens, or API keys to the image,
compose file, or CI. CI uses the default `GITHUB_TOKEN` with `contents: read`
only and does not deploy.

**Rollback to a previous artifact.** The v2.0.0 immutable copies live in
   `models/releases/v2.0.0/` on the operator disk (drill baseline: 2026-11-28).
 Because the artifact is mounted, rollback
does not require rebuilding the image:

1. Keep previous bundles (and their `.metadata.json` sidecars) under versioned
   paths, e.g. `models/releases/spam_detector_v1.0.0.pkl` +
   `.metadata.json`, immutable and access-controlled.
2. Point `SMSD_MODEL_PATH` (or the compose volume/target path) back to the last
   known-good bundle, restart/recreate the container, and wait for `/ready`.
3. Record the version, time, reason, and operator in the audit log; verify
   `GET /model-info` reports the expected `model_version`.
4. To roll back the code as well, redeploy the previous image tag/digest and the
   matching artifact; never pair mismatched schema versions — `/ready` will
   fail if the artifact is incompatible.

**Rehearsed 2026-11-28:** a timed local drill against the attested `v2.0.0`
release re-pointed `SMSD_MODEL_PATH` to the previous known-good
`demo_synthetic` artifact and back to the canonical
`spam_detector_v1-2026-11-28` artifact, restarting and verifying `/ready` and
`/model-info` in each direction (3.250 s and 2.801 s; 6.279 s for the whole
drill). Commands and verified versions:
[benchmarks/release-drill-20261128.md](benchmarks/release-drill-20261128.md).

For a single private process with reload enabled, send
`POST /admin/reload-model` with one `X-SMSD-Admin-Token` header. The endpoint
revalidates the configured bundle and sidecar. A configured independent digest
still applies, so restart with the new configuration when changing that pin.
A failed reload returns 503 and keeps the active model and monitoring window.
A successful reload starts a fresh score window. In-flight predictions can
finish on the prior model and their scores stay out of the new window.

**Client shells follow the deploy automatically.** Long-lived tabs discover a
new shell generation through the service-worker update banner
(`api/web/shell-updates.js`); a hidden, idle tab reloads itself once per
generation, and visible tabs show a reload button. After a rollback the same
mechanism returns clients to the previous shell — users never need a hard
refresh, and no in-flight analysis is interrupted.

**Browser history privacy.** The UI may store the last few checks in
`localStorage` only when the user opts in; nothing is stored server-side and the
history can be cleared from the UI. On shared devices, use a private window or
clear history. Optional feedback is disabled by default; when enabled, it writes
only selected labels and model metadata to the local queue. See
[PRIVACY.md](PRIVACY.md) for the full policy.

**First-response checklist when the service misbehaves:**

- `/health` 200 but `/ready` 503 → artifact path/permissions/incompatible
  schema; check logs (message-free), `SMSD_MODEL_PATH`, mount.
- 502/504 at the proxy → app not listening on the expected port/host or request
  timeout; check `docker compose ps` and uvicorn logs.
- 413 → body over 1 MB; batch over limits → 422 with field details.
- Unexpected verdicts → check `/model-info` version/threshold first, then review
  false positives per [RETRAINING.md](RETRAINING.md) monitoring guidance.

## Appendix: optional anonymous correction reports

The web form appears only when the operator opts in:

```bash
SMSD_FEEDBACK_ENABLED=true uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

A submitted report stores the chosen correction, broad category, timestamp, and model version in `data/feedback/reports.jsonl`. It never sends or stores the SMS text, sender details, or IP address. Reports are unverified review signals; they are never automatically added to training. The queue is local, ignored by Git, and capped at 10 MiB. For Docker Compose, set `SMSD_FEEDBACK_ENABLED=true`; reports persist in the named `smsd_feedback` Docker volume. Do not expose this anonymous endpoint publicly without authentication or deployment-level abuse controls and a retention policy.

Summarize an enabled local queue without exporting report IDs or timestamps:

```bash
python -m src.feedback --path data/feedback/reports.jsonl --output data/processed/feedback-summary.json
```

### Operator-only resilience verification

The API deliberately uses the direct peer address for app-level rate limiting,
not an untrusted `X-Forwarded-For` header. Behind a reverse proxy, multiple
users can appear to share the proxy address. **Enforce per-real-client limits,
body limits, concurrency and timeouts at the trusted ingress** and use Redis
for consistent limits across workers. No reverse-proxy authentication or
real-client identity is inferred by the application.

With `SMSD_ENV=production` and `SMSD_REDIS_URL` configured, the default
failure policy is `closed`: if Redis is unreachable during startup, protected
prediction requests and `/ready` return a safe 503; `/health` stays 200.
Runtime Redis errors return 503 with `rate_limiter_unavailable` and
`Retry-After: 30`. Strict Redis readiness also checks connectivity at runtime
and recovers on a successful probe. A successful PING is not proof that the
server permits the rate-limit script; verify prediction behavior separately.
If the Redis client was constructed, a startup connectivity failure can recover
without restarting the API. Restart after repairing a client-construction
failure (for example, invalid configuration). With Redis **unset**,
the single-process memory limiter tracks at most 10,000 active endpoint/client
keys; it does not evict active counters to admit more identities. New identities
can receive 429 with a short retry interval while capacity is exhausted. This is
not a globally effective limit behind multiple workers.

In production, diagnostics require a strong ASCII `SMSD_METRICS_TOKEN`, stored
outside Git, and the request header `X-SMSD-Metrics-Token`. Restrict metrics
paths further at the proxy and use TLS for any non-loopback operator access.
Without that token, the metrics routes return 404. An operator may check:

```bash
curl -fsS -H "X-SMSD-Metrics-Token: $SMSD_METRICS_TOKEN" \
  http://127.0.0.1:8000/metrics/operations
```

For the read-only `make doctor` operator check, export the same
`SMSD_METRICS_TOKEN` in the operator environment. The doctor forwards it only
to the two metrics endpoints, rejects credential-bearing or query-bearing
URLs, does not follow redirects or ambient HTTP proxies, and requires HTTPS
for non-loopback authenticated requests. A denied metrics request is reported
as an authorization/configuration warning rather than a connection outage.

Operational metrics are **bounded, process-local snapshots**: cumulative
counts grouped into fixed route/status categories, plus rolling latency
percentiles. They reset on process restart and cannot be summed into a
cross-replica total without a separate aggregator. No request bodies,
arbitrary URL paths, IPs, model input text or raw headers are retained.
Corrected spam-score monitoring requires a new version-matched baseline;
previous confidence-in-predicted-label monitoring samples are incompatible.
An empty baseline is **not** evidence of no drift.

The `/metrics` scrape exports `smsd_active_writes`, `smsd_peak_active_writes`
and `smsd_request_outcomes_total`, including stable outcomes for model and
rate-limiter readiness failures. The ten `smsd_score_window_bucket` gauges
count linear scores in the active rolling window. Bucket bounds are inclusive
at the lower end and exclusive at the upper end, with 1.0 included in the
final bucket. `smsd_rejected_scores` is a gauge for the active window. Use
`smsd_invalid_prediction_scores_total` for an invalid-score counter that
continues across model reloads. Each scrape reads the cached version and its
score window together. A cold service reports the version as `unknown` until a
readiness probe or prediction loads the bundle.

For safe isolated deployment rehearsal, use **fictional** requests to check
normal predictions, 429 with Retry-After, oversized or chunked 413, malformed
JSON 422, absent/corrupt model 503, Redis startup/runtime 503, logging
scrubbing, and operator-only metrics. CI covers corresponding synthetic cases.
Do not perform public load or abuse traffic simulation without explicit
authorization and an isolated test environment. See
[OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md](OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md)
for a structured manual release check.



### Version-bound drift reference

Set `SMSD_MONITOR_BASELINE_PATH` to a private, read-only JSON file when a
suitable reference score distribution is available. The file has exactly
these fields: `schema_version` (1), `model_version`, `artifact_sha256`,
`score_semantics` (`calibrated_linear_spam_probability_v1`), `source_kind`
(`approved_development` or `synthetic_diagnostic`), and `scores` (50–10,000
finite numeric values in [0, 1], without any message, label, identifier or
timestamp association). The source label is an operator attestation, not
proof of data provenance. The file must be at most 256 KiB.

Use scores from the **same artifact's approved development validation or
explicitly synthetic diagnostic** data, not a sealed test. Keep the file in
protected storage outside Git, because even unlinked scores may be sensitive.
If using Compose, put the reference file in the existing read-only model
mount and set the variable to its container path. A synthetic baseline
diagnoses engineering behavior only; it is not representative field evidence.

The lazy model load resets the rolling window and validates the baseline once.
The distribution endpoint exposes its status, model version and attested source
kind, not the input scores. Artifact-bound drift comparison requires at least
50 current scores; that is only an engineering floor, not proof of statistical
adequacy. Uncalibrated/legacy models, missing artifact hashes, and ensemble
routing cannot use this calibrated linear-only reference. Wrong hash/version,
invalid JSON, invalid samples and unreadable files report
`invalid_baseline`; missing configuration remains `no_baseline_configured`.
The API continues to serve predictions when a reference is rejected. Restart
to reload a changed artifact/reference. Review the actual score population
and operating conditions before interpreting drift or authorizing retraining.

#### Export a validation-only score reference during candidate training

For an explicitly approved **development** training run, supply both
`--monitor-baseline-output` and `--monitor-baseline-source`. Use a new file
inside a pre-existing private directory, separate from all artifact files.
For example, the isolated CI fixture uses `synthetic_diagnostic` and the
tracked synthetic supplements. The training command writes sorted
probabilities from the internal validation split only, not the final test,
along with the exact serialized artifact hash. The file is created exclusively
with mode 0600; existing files and symlinks are not overwritten.

For approved real development input, use `approved_development` only after
documenting the authorization and provenance. The export rejects mixed or
unknown provenance, ensemble mode and validation sets outside 50–10,000
scores. Source attestation does not establish legal authorization. Keep the
reference outside Git and restrict read access, including the mounted
container identity. Do not use the sealed final test or production traffic
as a reference. If export fails after training, the candidate artifact may
already exist; do not promote it on that basis.

CI exercises the generated synthetic reference and checks a container's
recovery after a deliberate artifact-integrity mismatch. This is an isolated
configuration/artifact recovery rehearsal, not a real production rollback
or proof of acceptable accuracy.

### Capacity and privacy controls

The bundled CLI and container disable Uvicorn access logs and proxy-header
rewriting. The app generates production request IDs rather than trusting
client IDs; configure the gateway to omit query strings, headers and bodies
from its own logs. The Redis Compose profile caps counter memory at 64 MiB
with no eviction; a full store rejects new writes instead of silently dropping
active counters. Size and monitor Redis separately for the intended deployment.
Hashed IP keys are pseudonymous, not anonymous; restrict Redis access and
retain counters only for the configured expiry window.

The write admission budget covers rate-limit calls, body buffering and model
execution; GET health remains available during write saturation. It does not
bound all HTTP connections or read-only work. Apply independent ingress
connection, read-only endpoint, body size, timeout and per-client controls.
Do not automatically resend SMS after 408, 429 or 503; the browser displays a
retry message. Use fictional fixtures for capacity and recovery exercises.

### Isolated capacity and recovery evidence

The operator metrics include active and peak admitted writes plus fixed outcome
counters for saturation, rate denial, protection outage, body timeout and
model unavailability.
They are process-local; restart resets the counters, and multiple workers need
an external collector. Cancellation of a prediction/Redis call keeps write
admission occupied until its synchronous work completes; it cannot forcibly
interrupt an already running model thread. Read-only routes do not accept
request bodies. The default body deadline still needs ingress enforcement.

CI rehearses three admission waves at the default 16-write budget and 320
Redis checks across four fictional identities. Its disposable service test
uses the 64 MiB no-eviction policy, simulates exhausted memory by temporarily
lowering that service's limit, and pauses/unpauses only the CI service to
exercise real startup and runtime outages. These are functional workload
checks, not a host sizing benchmark or a full Redis restart recovery SLA.
A successful Redis PING alone does not guarantee writes will succeed during
memory pressure. Monitor prediction outcome counters alongside readiness.

The Redis backend requires Redis 7 or later. Its Lua script uses the Redis 7
script declaration to reject execution while the server is over maxmemory,
before mutating an admission counter. See the Redis scripting documentation:
https://redis.io/docs/latest/develop/interact/programmability/eval-intro/.
Older servers are not supported; confirm the server version and an actual
protected prediction during deployment readiness checks.

Strict Redis readiness now executes the real admission script on a reserved
one-second internal counter after PING. This distinguishes a reachable but
write-blocked store from a functioning protection backend. The probe is
content-free and never consumes a user's allowance. Restrict access to
readiness at the gateway to avoid unnecessary dependency traffic. Unrecognized
SMSD_ENV values fail startup rather than quietly disabling production controls.

### Two-process HTTP and persistent restart rehearsal

The container CI job builds the existing synthetic model once and starts two
separate API containers on a private network with Redis 7. It exercises the
default 16 simultaneous writes, eight excess requests, liveness, drainage,
the default 10-second upload deadline, one shared 60-request budget and
forged forwarded headers. It then stops and starts that disposable Redis
container with AOF and appendfsync always configured, checking fail-closed
responses and persistence of active counters. The test is loopback-only.

The normal Compose Redis profile remains deliberately ephemeral: counters
can be lost after a complete Redis restart. Unlike a pause, a restart of an
ephemeral store resets the budget. Require an independent gateway admission
budget covering the complete window during outages/restarts, or provision a
separately reviewed durable Redis service with restricted storage, AOF rewrite
and deletion policies. Hashed client keys remain pseudonymous; persistent
journals can outlive key expiry. The CI AOF exercise uses fictional identifiers
and deletes its disposable storage. It does not authorize persisting actual
client identities. Compose also accepts the independent SMSD_MODEL_SHA256
pin and per-minute rate setting. Confirm both on target infrastructure.

### Offline gateway configuration review (planning only)

Run `python scripts/deployment_preflight.py --workers 2 --gateway-confirmed` with the proposed deployment environment only after the operator has separately reviewed the gateway checklist. The report contains finding codes, not token values or Redis credentials. It checks production mode, disabled donation/feedback collection, explicit artifact digest, shared fail-closed rate limiting, operator metrics token, valid HTTPS CORS origins and bounded positive settings. The gateway flag is an attestation, not a network probe; the report always marks gateway verification and deployment authorization false. Do not expose the service on this basis. Current D5 local-only policy remains in effect.

The spreadsheet reader and its XML dependency are pinned for CI's fictional workbook ingestion test and included in the dependency audit. The three legacy-base tests still require the original operator-provided `data/raw/spam.csv`; do not substitute the separately licensed UCI import under that name.

Redis configuration accepts `redis://` and `rediss://` URLs with an optional numeric database path. Query strings and fragments are refused in the runtime and offline reviewer: redis-py URL options could otherwise override bounded socket timeouts or TLS certificate verification. Put credentials in the secret store, use the trusted network/TLS gateway and configure the database through the path. A closed-policy invalid configuration keeps protected requests unavailable; correct it and restart. No production gateway was accessed.

Donation routes reject common forwarding headers even when a peer is loopback and the Host has been rewritten. This is defense in depth, not proof that a connection was direct: a proxy can omit forwarding metadata. Keep the donation origin isolated and inaccessible from any external gateway; production collection remains disabled. Never forward a public donation route to a development instance.

### TestClient maintenance

Starlette's current TestClient documentation (https://starlette.dev/testclient/) recommends httpx2 instead of its deprecated httpx backend. The dev group and legacy dev requirements include httpx2, with CI constraints pinning the 2.16.2 client/transport and truststore 0.10.5. Retain httpx for older supported FastAPI/Starlette environments and direct legacy test uses. The security workflow audits the added test client and its dependencies; production requirements and model versions are unchanged. These are manually updated constraint entries, not a claim that an entire lockfile was regenerated.

The disposable pilot preflight quiets both legacy and current HTTP client transport logger families only during its in-process fixture run, restores their prior levels afterward, and continues scanning application diagnostics. The transport migration exposed this compatibility issue in CI; the fix does not disable the message-free application-log gate.


The offline public-configuration reviewer now also rejects control characters
and oversized operator tokens, ambiguous origin authority encodings, invalid
legacy rate-limit settings, and configured optional transformer routing.
The latter remains outside the currently approved serving configuration;
a separate research and release decision would be required. The existing
local runtime and its documented development overrides are unchanged. The
review is not gateway authentication, a live TLS check, or approval to deploy.


### Explicit gateway authority policy

A proposed public gateway must pass offline preflight with explicit
`SMSD_TRUSTED_HOSTS` (comma-separated exact Host authorities, including ports
where present) and HTTPS `SMSD_CORS_ORIGINS`. Configure the gateway to preserve
the approved Host or set a deliberately approved upstream authority. Include
the exact private health-probe authority if needed. With the authority list
configured, the app rejects missing, duplicate, invalid and unlisted Host
headers before admission, and rejects unsafe requests carrying an unapproved
or ambiguous browser Origin. It never derives trust from forwarding headers.
Direct API clients may omit Origin; this policy is not authentication or a
substitute for TLS, origin isolation and independently enforced gateway rate
limits. The unset list retains local-only compatibility and fails public
preflight. Production operator metrics now require 32–512 printable ASCII
characters at request time, matching the offline review; rotate any shorter
configured token before relying on these endpoints. No credentials are logged.


When the public authority policy is enabled, browser requests declaring
a cross-origin fetch context without an Origin header are refused before
admission. An explicitly allowed HTTPS Origin still supports approved
cross-origin clients, and direct API clients may omit browser metadata.
Operator tokens cannot contain commas, avoiding ambiguity when a proxy
coalesces repeated headers. Existing local-only behavior is unchanged.

For a private deployment that opts into `SMSD_TRUSTED_PROXIES`, keep Uvicorn's
`--no-proxy-headers` and configure each trusted proxy to append its actual
peer. The app checks the single forwarded chain from the socket end and uses
the nearest address outside the trusted ranges. An absent, ambiguous or
unusable chain falls back to the socket peer. For the planned public gateway,
apply per-client limits at the gateway and leave application proxy trust unset.

Offline shell validation now waits for the application module graph to execute,
not just for cached HTML. The service-worker precache uses the exact versioned
module import URLs; update discovery samples current control on attach so an
initial claim that occurred before registration resolved cannot hide a later
update. The update drill waits for an activated controlling worker and settles
initial discovery before swapping the fictional release bytes.
