# Local Grafana and protected lookup

> **Historical procedure.** Keep capture and staging commands out of a P02 checkout. They write excluded images or replace historical artifacts. Use only a separate private, disposable full workspace for those procedures. See the [P02 checks](../../CONTRIBUTING.md).

The operations board reads sanitized PostgreSQL views. The overview board
uses Prometheus independently. Keep both local. A Grafana viewer is not an
API client or a verifier. Do not copy Grafana credentials, local environment
files, private traces or live IDs into evidence.

## Native setup

Use the repository's locked development environment and private PostgreSQL
setup. The tested host used macOS arm64, Grafana OSS 13.4.1, the OpenTelemetry
collector 0.167.0, installed Chrome and Python Playwright 1.66.1. Set
`TS_GRAFANA_HOME` to an extracted Grafana directory containing `bin/grafana`,
`public`, `conf` and bundled data-source plugins. Set `TS_OTELCOL` to the
collector executable. Default paths under `.tools/monitor/` are
`grafana/` and `otelcol/otelcol`. Neither tool is in the wheel.

For a reproducible UI acceptance run, start from the project root.

```sh
.venv/bin/python scripts/postgres.py run python scripts/dashboard.py --check
```

This creates an isolated database, uses temporary ports and launches
headless Chrome with a new profile. Budget about 90 seconds including a real
collector interruption. The run writes synthetic evidence to
`reports/operations/ui/` and the matching data to `reports/operations/ledger/`.
Each run creates new synthetic request IDs. Keep the two directories together.
Grafana's temporary application state and the test database are removed on exit.

## Interactive operator workflow

1. Start the private database and load the workspace credentials. If the
   database already exists, use the normal project migration path first.
   The reader URL is produced by `scripts/postgres.py`. Supply a separate
   `TS_GRAFANA_PASSWORD` of at least 16 characters through a secret manager
   or a non-echoing local prompt. Avoid typing it on a command line.
2. Run the collector with `"$TS_OTELCOL" --config ops/otel/collector.yaml`.
   On the same host run `.venv/bin/python -m tensorshift.telemetry.collector`
   in a shell with the workspace credentials loaded. It polls the local
   collector metrics on port 8888 or `TS_COLLECTOR_METRICS_PORT` every 15 s.
   The application role updates the heartbeat only on a successful poll.
   `TS_OTLP_PORT=4318` additionally enables trace export in the API process.
3. Run the native Grafana launcher. It binds to 127.0.0.1, defaults to port
   3000 and accepts a local `TS_GRAFANA_PORT` override. Sign in as `admin`
   with the separate Grafana password. The PostgreSQL plugin has only the
   restricted `ts_reader` login and uses the private Unix socket. The
   migration account is never provisioned as a Grafana data source.

```sh
.venv/bin/python scripts/postgres.py start
source "$(.venv/bin/python scripts/postgres.py env)"
.venv/bin/python scripts/dashboard.py
```

4. Open the printed local URL. Set the UTC dashboard interval to the desired
   request window. Job totals, elapsed time and attempts follow this window.
   R03 panels always refer to the frozen synthetic study and retain policy,
   profile and stratum. On a fresh database they are empty until the study
   is imported using `scripts/dashboard-study.py` in a private migration
   session. The UI acceptance run handles this import automatically.
5. Check Collector and Last good UTC first. No signal means no heartbeat
   yet. After 45 seconds the data source is stale. The last timestamp
   remains visible. An expired forecast and a missing energy sensor are
   independent states. Continue to treat open holds as outstanding.
6. In Receipts, find the affected route and copy its protected lookup
   command. On a phone scroll the table horizontally to the last column.
   Run the command in the client shell against the same running API.
   Compare the ordered attempts, usage source, settled cost, hold and
   outcome. A failed verdict can accompany a valid, charged response.
   Never resubmit a job to obtain a missing receipt.
7. Stop the launcher, heartbeat and collector with Ctrl-C when finished.
   Stop the private database separately after closing other clients.

## UI evidence and boundaries

The browser workflow starts empty, seeds six synthetic requests, reconciles
eight visible counts and amounts against the CSV and SQL window, scrolls
the receipt table and checks a failed request via the installed CLI. It
also verifies forecast error, intervention and study details. Tab and Enter
exercise a keyboard refresh. Contrast is computed for visible statistic
panel text against the composited backgrounds. This is a targeted contrast
check and does not establish full accessibility compliance.

The Browser plugin was unavailable. The test uses Playwright with the
installed Chrome executable. The screenshots cover 390 × 920 and
1440 × 920 CSS pixels. They are browser emulation on a Mac. Physical phones,
other browser engines and the optional Docker monitoring profile are outside
the rendered evidence. See `reports/operations/ui/evidence.json` for the
observed timings, console/resource counts and any missing details.

### Last local run

The 390 px receipt table initially clipped the last part of the command.
A wider minimum column made the command readable. The first check on the
wider table timed out because the offscreen column had not been rendered.
The final run scrolled the table 490 px before verifying the complete failed
request command. Both widths matched the eight SQL/CSV values, had no page
overflow and had minimum sampled contrast 9.97 to 1. The anonymous lookup
returned 401. The authenticated command found the failed verdict and
10,000,000 nUSD receipt.

The dashboard switched to stale 45.62 s after the last heartbeat and
preserved the timestamp through three automatic refresh cycles. A new
verified heartbeat restored the live indicator. The five console resource
errors were all HTTP 404 responses from Grafana's per-user page-history
storage on the empty profile. There were no panel errors, uncaught page
errors or external browser requests. The checks do not assume that console
diagnostics are always empty on fresh profiles.
