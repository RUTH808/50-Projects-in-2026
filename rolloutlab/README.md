# RolloutLab

A local feature flag evaluation service with deterministic percentage rollouts, country and user targeting, versioned changes, rollback, admin authorization, audit history, and deduplicated exposure records. Built with Python, FastAPI, SQLite, and automated API/concurrency tests.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
export ROLLOUTLAB_ADMIN_TOKEN='choose-a-long-random-token'  # PowerShell: $env:ROLLOUTLAB_ADMIN_TOKEN='choose-a-long-random-token'
uvicorn rolloutlab.api:app --host 127.0.0.1 --port 8000 --workers 1
```

Open `http://127.0.0.1:8000/docs` for the interactive API. Example in another terminal:

```bash
curl -X POST http://127.0.0.1:8000/flags/checkout_v2 \
  -H 'content-type: application/json' -H 'x-admin-token: choose-a-long-random-token' \
  -d '{"enabled":true,"percentage":25,"countries":["US"],"denied_users":[]}'
curl -X POST http://127.0.0.1:8000/evaluate/checkout_v2 \
  -H 'content-type: application/json' -d '{"user":"alice","country":"US"}'
```

Admin routes require `x-admin-token`. Updates require the current `expected_version`, so a stale writer receives HTTP 409. A rollback copies an earlier snapshot into a **new** version, retaining audit history. Setting `enabled=false` turns the flag off. The stable SHA-256 bucket is based on a per-flag salt, key, and user ID; increasing a rollout from 25% to 50% preserves users already in the enabled cohort. Country allowlists and denied users take precedence over the percentage. Evaluation returns a reason and version.

`POST /expose/{key}` re-evaluates server-side and records one exposure per user, flag, and version. Repeated calls do not inflate the unique count. It is a demonstration ledger, not an analytics pipeline; users are caller supplied and unauthenticated.

## Verification

```bash
python -m unittest discover -s tests -v
python benchmark.py
```

The suite tests rollout boundaries, targeting, cohort stability, cache invalidation, persistence, audit and rollback, optimistic concurrency with 12 competing threads, API authorization, and exposure deduplication. `results/benchmark.json` retains five rounds of 10,000 evaluations for cached and uncached core paths, plus the environment and observed cohort share. The benchmark measures the Python core including SQLite lookups, **not** HTTP latency, Redis, multi-instance throughput, or production traffic. Report the observed figures only with that scope.

## Architecture and limits

The local SQLite database is in `data/flags.db`; the path is excluded from Git. Each Store instance uses a process-local cache protected by a lock. Admin edits update that instance's cache after commit. **Use one Uvicorn worker**: caches do not synchronize across processes or machines. The token is a development admin guard, not full user authentication. Exposure records accept caller-provided identities. The deterministic salt is stable and not secret; assignment is not a security boundary. The service is suitable for learning and local demos, not as a hosted flag control plane without stronger identity, a shared datastore/cache invalidation, rate limiting, observability, and deployment hardening.
