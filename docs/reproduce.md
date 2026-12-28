# Reproduce 1.0.0rc1 locally

> **Historical procedure.** Keep capture and staging commands out of a P02 checkout. They write excluded images or replace historical artifacts. Use only a separate private, disposable full workspace for those procedures. See the [P02 checks](../CONTRIBUTING.md).

The source archive ending in `-source.tar.gz` includes the README, migrations, tests, frozen reports, runbooks, dashboard files and synthetic inputs. The Python sdist contains the package for a rebuild. The wheel provides the CLI and runtime modules. Use the full source alongside the wheel to reproduce the engineering checks. Do not mix the version of the wheel and the version of the schema.

## Install from the staged wheel

On macOS or Linux use uv, Python 3.13, a short private working path, and PostgreSQL 16 binaries with Unix socket support. No provider account is used. Place the wheel and full archive in an empty directory and start there. A first install may download locked Python packages. Set `TS_PGBIN` to an existing PostgreSQL bin directory if its commands are outside PATH. Alternatively compile the pinned copy as described in the README.

```sh
tar -xzf tensorshift-1.0.0rc1-source.tar.gz
cd tensorshift-1.0.0rc1
uv sync --frozen --no-dev --no-install-project
uv pip install --python .venv/bin/python --no-deps ../tensorshift-1.0.0rc1-py3-none-any.whl
uv pip check --python .venv/bin/python
export PATH="$PWD/.venv/bin:$PATH"
tensorshift doctor --profile config/offline.toml
tensorshift demo
python scripts/postgres.py run -- python scripts/walkthrough.py
```

The last command checks a healthy database, starts a loopback listener on an unused port, submits one authenticated order and posts a separate verifier outcome. It creates a second matched synthetic forecast job. It checks both protected explanations before and after a service restart and verifies that an anonymous lookup gets HTTP 401. The two receipts total 20,000,000 simulated nUSD. There are no holds. The queue, memory and spend errors are 2 jobs, 536,870,912 bytes and 3,000,000 nUSD. It then invokes both experiments and compares their output to the archived observations. The private test database is removed at exit. Use the [manual workflow](../README.md#local-api-walkthrough) for durable interactive requests.

## Reproduce the research

```sh
tensorshift bench
tensorshift replay
tensorshift bench --suite predictive
python reports/predictive-v1/compare.py
python -m tensorshift.forecasting.study --output runs/forecast-repeat
python scripts/brief.py
```

The first two commands use M08's independent cases. Replay needs an existing run, and returns 608 decisions for 600 test jobs. The third generates 144 isolated policy runs. The fourth recomputes paired intervals from the archived R03 data. All prices are simulated. See [R03](runbooks/predictive.md) for pairing rules, exclusions and the offline rollback. The separate [clock report](../reports/forecast-v1/report.md) measures estimator accuracy. The [measured local model](../reports/local-smoke/README.md) is unnecessary for offline reproduction. Replaying a simulation does not perform device inference.

## Engineering checks

From the full checkout or a second extracted directory use `uv sync --frozen` to install dev tools. This switches to an editable package. With the virtual environment on PATH run the checks below. Each `postgres.py run` creates a dedicated cluster. Run recovery, monitoring and browser tests separately from measured performance runs.

```sh
ruff format --check .
ruff check .
mypy src
python scripts/postgres.py run -- pytest -q
python scripts/postgres.py run -- python scripts/load.py
python scripts/postgres.py run -- python scripts/interrupt.py
python scripts/postgres.py run -- python scripts/restore.py
python tests/ui/demo.py
```

The last check requires local Chrome. [Monitoring](runbooks/dashboard.md) lists additional Grafana, collector and browser prerequisites. [Alerts](../reports/operations/alerts.md) use a separate Prometheus binary. [Application rollback](../reports/release/application-rollback.md) additionally depends on Git history, cached build packages and both pinned revisions. It cannot run from a source-only export. [Recovery](runbooks/restore.md) explains the isolated encrypted restore and its limits.

For a new local staging run, use `python scripts/stage.py` from a clean Git checkout. It writes the named artifacts in `dist/` after validation. It excludes ignored files and reads the committed revision. It uses a fresh environment outside the checkout, removes the exported source package from the import path and installs the built wheel. See `dist/acceptance.json` for exact SHA-256 digests, source revision and results. Check them with `(cd dist && shasum -a 256 -c SHA256SUMS)`. No distribution command is included.
