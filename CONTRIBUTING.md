# Contributing to TensorShift

Start with a small synthetic failure. For example, show that a one-cent error passes schema validation but fails verification, then check that a duplicate submission adds no receipt. Explain the affected [wire contract](docs/contract.md), [ledger invariant](docs/operations.md) or [study protocol](docs/research.md).

## Local checks

Use macOS or Linux, uv 0.14.0, CPython 3.13.18 and a non-root account. Keep LF bytes. Use PostgreSQL 16 server tools on PATH or set `TS_PGBIN` to their binary directory. A running database service is unnecessary. Use a new checkout for integration tests.

```sh
uv sync --frozen
uv run --frozen tensorshift doctor --profile config/offline.toml
uv run --frozen tensorshift demo
uv run --frozen python -m pytest -q tests/test_evaluation.py
```

Run these groups in order in the same shell in a fresh clone. Use a standard 022 umask when checking out files. The [subset verifier](evidence/README.md) checks modes as well as bytes. The disposable cluster uses Unix sockets. A plain pytest invocation can miss database coverage. Keep the output path absolute for the bridge's separate environment. The two benchmark directories used by the walkthrough must be absent.

```sh
set -eu
mkdir -p runs
out="$(mktemp -d "$PWD/runs/check.XXXXXXXX")"
```

### Verify the public subset and require refusal of full verification

```sh
git ls-files --error-unmatch reports/release/demo.cast
.venv/bin/python scripts/check-assets.py
.venv/bin/python docs/figures/render.py --check
.venv/bin/python scripts/public-evidence.py --restore
.venv/bin/python scripts/public-evidence.py --restore
.venv/bin/python scripts/public-evidence.py --check
.venv/bin/python scripts/check-links.py
.venv/bin/python -m pytest -q tests/test_public_evidence.py::test_strict_refusal
```

### Routing Lab

Use Node.js 22 or later for the JavaScript tests. The lab itself runs directly from local files. The [browser checks](routing_lab/README.md#verification) also use the locked Playwright package and locally installed Chrome.

```sh
.venv/bin/python -m routing_lab.build --check
node --test routing_lab/metrics.test.cjs
.venv/bin/python -m routing_lab > "$out/routing-lab.html"
.venv/bin/python scripts/check-assets.py --file "$out/routing-lab.html"
```

### Quality

```sh
uv run --frozen ruff format --check .
uv run --frozen ruff check .
uv run --frozen mypy src research/r05 research/r07 routing_lab tests/test_routing_lab.py
MYPYPATH=src uv run --frozen mypy --strict scripts/check-junit.py scripts/check-links.py scripts/check-assets.py scripts/check-roster.py scripts/restore-evidence.py scripts/public-evidence.py docs/figures/render.py tests/test_restore_evidence.py tests/test_public_*.py full_only
uv run --frozen mypy --strict --explicit-package-bases integrations/multica_live tests/test_r08_live.py
```

### Core

```sh
.venv/bin/python -m pytest -q --collect-only > "$out/core.ids"
.venv/bin/python -m pytest -q --collect-only full_only > "$out/full.ids"
.venv/bin/python scripts/check-roster.py full_only "$out/full.ids"
uv run --frozen python scripts/postgres.py run -- .venv/bin/python -m pytest -q --tb=short -ra --junitxml="$out/core.xml"
.venv/bin/python scripts/check-junit.py "$out/core.xml"
.venv/bin/python scripts/check-roster.py core "$out/core.ids" "$out/core.xml"
uv run --frozen python scripts/postgres.py run -- .venv/bin/python scripts/walkthrough.py
```

### Bridge

```sh
PYTEST_ADDOPTS="--junitxml=$out/bridge.xml" ./integrations/multica/run test
(cd integrations/multica && .venv/bin/python -m pytest -q tests --collect-only) > "$out/bridge.ids"
.venv/bin/python scripts/check-junit.py "$out/bridge.xml"
.venv/bin/python scripts/check-roster.py bridge "$out/bridge.ids" "$out/bridge.xml"
```

### Install a fresh wheel outside the checkout and recheck the tree

```sh
sh scripts/check-wheel.sh
.venv/bin/python scripts/public-evidence.py --check
.venv/bin/python scripts/check-assets.py
git diff --exit-code HEAD
test -z "$(git status --porcelain --untracked-files=normal)"
```

## Test profiles

The [roster](evidence/test-roster.json) retains all 387 P01 core identities and the separate 16 bridge identities. Of the core cases, 379 stay in place. Seven checkout cases and the R07 archive drift test moved with their assertions to [full_only](full_only/). They need the complete original input set. Collect them here and use the original full environment for execution. Ordinary discovery still starts in `tests/` under the unchanged root configuration. P02 adds 35 public cases, including drift, interrupted recovery and strict command refusals. The focused refusal above repeats one of these. Seven [lab cases](tests/test_routing_lab.py) extend public discovery to 421 tests. The eight Node tests run separately.

The [comparator](scripts/check-roster.py) matches every collected ID and successful JUnit case to that reviewed baseline, including parameters. Only the five uuid4 values regenerated on import by the frozen R08 bad-observation test are normalized, with their field names and prefixes preserved. Never refresh the list solely to silence a mismatch. Review each addition or move. Keep all private run logs outside version control.

Do not run the historical dashboard capture (`scripts/dashboard.py --check` or `tests/ui/dashboard.py`) or `scripts/stage.py` here. They can generate withheld screenshots or overwrite restored evidence. Use the supplied diagrams and an isolated wheel build.

[CI](.github/workflows/check.yml) also runs the optional bridge's locked tests. Its Ubuntu 24.04 job checks the [PostgreSQL 16 binary paths](https://packages.ubuntu.com/noble/amd64/postgresql-16/filelist) before creating disposable databases. It uses read-only repository access, pinned actions and no persisted checkout credentials. Heavy [offline reproductions](docs/research.md#offline-reproduction), macOS-only runtime probes, Docker Compose and hosted execution are separate checks. The new wheel script installs dependencies from the root lock and checks package bytes and imports outside the project. The historical `scripts/clean.sh` resolves wheel dependencies afresh and is retained for comparison.

## Contributions and disclosure

Submit only work you have the right to contribute under [Apache-2.0](LICENSE). Identify the source, terms and required notices for reused material, including generated data and illustrations. Consult the [third-party notices](THIRD_PARTY_NOTICES.md) before adding dependencies or archives. Preserve the bytes of historical evidence.

For suspected vulnerabilities follow the [private reporting instructions](SECURITY.md#reporting-a-concern). Keep sensitive details offline if the private form is unavailable.

## Review checklist

- Include the failure, fix, tests run and any skips. Use only public synthetic examples. Protect secrets, prompts, outputs and private identifiers. See [security guidance](SECURITY.md).
- Count requests separately from attempts. Verify spend, holds, deadlines and duplicate handling under interruption. A verifier verdict cannot authorize another send.
- Keep frozen code and inputs intact. For a new experiment, choose a separate namespace and record assumptions and data splits before evaluation. Check [figures](docs/figures/README.md) against the original denominators.
- Avoid generated environments, run folders, model files and private progress. Keep manual rollback available. A passing test run does not approve a new default or external traffic.
