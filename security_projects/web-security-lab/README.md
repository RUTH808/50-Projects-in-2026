# Web Application Security Lab

An intentionally vulnerable and a fixed local web app expose the same login and search flows. Reproduce SQL injection and reflected XSS, then run regression tests against the fixed implementation. The vulnerable app is for **localhost only** and uses synthetic accounts; never deploy it or use real credentials.

## Run

Python 3.10+ and the standard library are sufficient.

```bash
python -m unittest discover -s tests -v
python app.py --mode fixed --port 8080
```

Open `http://127.0.0.1:8080/`. To compare behavior, stop the server and run `python app.py --mode vulnerable --port 8080`. The test suite starts ephemeral localhost servers in both modes and verifies that SQL injection bypasses the vulnerable login but not the fixed login, and reflected markup is escaped only in the fixed search. It also checks a normal login and unknown routes.

The test account is `analyst` / `demo-pass`. This credential is intentionally public and synthetic. The login is a teaching fixture, not a production authentication system. The fixed mode uses a parameterized SQL query and HTML escaping, and adds basic browser security headers. It does not implement password hashing, sessions, rate limiting, CSRF protection, or a complete production security model.

## Tools and verification

`tests/test_app.py` runs a real HTTP server on loopback and submits requests with `urllib`. `semgrep.yml` contains a focused custom rule for string interpolation in SQL execute calls; install Semgrep separately to run `semgrep scan --config semgrep.yml .`. `zap-baseline.yaml` documents a safe passive OWASP ZAP baseline scan for the fixed localhost app; ZAP and Semgrep configurations are provided, but their executables are not required for or claimed by the verified test run. Only scan systems you own or are authorized to assess.

## Findings and fixes

| Finding | Vulnerable behavior | Fixed behavior |
| --- | --- | --- |
| SQL injection | User input is interpolated into an SQL query; `admin' --` bypasses password verification. | SQLite placeholders bind the entire input as data. |
| Reflected XSS | Search term is inserted directly into HTML. | `html.escape` encodes special characters before rendering. |

The payload is an inert HTML probe in tests, not a script that executes. The tests demonstrate unsafe reflection and encoding, not browser exploit impact. Inspect `results/test_report.txt` after running `python verify.py` for the locally observed test summary.
