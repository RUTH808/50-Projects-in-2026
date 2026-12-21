# Verified results

- Eight tests passed locally under Python 3.12.16, including API authorization, rollback, persistence, stable cohorts, exposure deduplication, and 12 competing writers against the same version. Exactly one concurrent update committed; the other 11 received a version conflict in that test.
- A running Uvicorn process served `GET /health` on `127.0.0.1` with HTTP 200.
- On 10,000 deterministic synthetic user IDs, the 25% rollout assigned 25.53% to the enabled cohort. This is a sample observation, not an error or a guarantee that every small sample yields exactly 25%.
- Five alternating cached/uncached rounds of 10,000 **core** evaluations yielded median 717,856.4 cached evaluations/s and 10,870.6 SQLite-backed uncached evaluations/s: a 66.04× local throughput ratio. Median per-round p95 was 1.29 µs cached and 186.04 µs uncached. See `results/benchmark.json` for all rounds and environment.

The benchmark runs inside one process and excludes HTTP, network, client concurrency, persistent exposure writes, and deployment overhead. These figures should never be presented as API throughput or production latency. Hardware and environment differ across machines; rerun before quoting performance for another setup.
