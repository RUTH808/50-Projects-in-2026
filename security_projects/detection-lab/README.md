# Detection Engineering Lab

An offline, reproducible authentication-log detection lab. Four Sigma rules identify password spraying, repeated failures, successful login after failures, and privileged login from a new country. The Python runner translates a deliberately documented subset of Sigma (`selection`, `condition`, `timeframe`) into event and correlation checks. It is **not** a full Sigma compiler or a deployed SIEM.

## Run

```bash
python -m pip install -r requirements.txt
python detect.py fixtures/events.jsonl --output results
python -m unittest discover -s tests -v
```

Inspect `results/alerts.json`, `results/summary.json`, and `results/coverage.md`. Input is synthetic, contains no real credentials or people, and is deterministic. The rules carry ATT&CK technique labels as analyst context, not proof of adversary behavior. Threshold alerts are candidates for investigation; shared IPs, travel, and user mistakes can create false positives.

## Data and design

Each JSONL row has `ts` (UTC ISO timestamp), `event_id`, `user`, `src_ip`, `country`, `action` (`login_success`/`login_failure`), and `privileged` (boolean). The runner rejects malformed rows and duplicate IDs, sorts events by timestamp, and emits evidence event IDs with every alert. It deduplicates alerts by rule and identity. Correlation rules use an inclusive 10-minute sliding window. A single event may support several alerts; alert counts are not unique incident counts.

The `rules/*.yml` files are Sigma-style rule documents. The runner supports equality selections and the three explicit local correlation types declared in `x_correlation`. It does not implement arbitrary Sigma modifiers, backend queries, or live Wazuh/Splunk ingestion. To use a SIEM, translate and validate the rules against its actual field mapping and event stream.

## Threat model and limitations

This lab measures detection logic on labeled synthetic fixtures, including benign lookalikes. The sample fixture has one intended case for each of four rules and benign near-misses. `summary.json` records observed alerts and expected-case coverage; it is not a field detection rate. No claim of production accuracy or false-positive rate is made.
