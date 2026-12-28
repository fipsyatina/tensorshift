# TS-090 · Local verification

Base revision `5c520760a77a1346c322e4c112d8ace80cfcfefd`. Before this work README and STATUS were already modified. The two R04 report directories, Python package, local collector and five v2 tests were already untracked. [Initial status](../../runs/r05-r06-check.LBtzq6Lr/start.txt) and the [322-file inventory](protected.sha256) distinguish those files from this extension. No collision with TS-081–090 was found. The historical source ZIP contained 63 members and matched the live R04 snapshot byte for byte. Free disk space at preflight was 694 GiB. Tools were local uv 0.14.0, CPython 3.13.18, Ruff and strict mypy under the root lock. No user service, release, root dependency or default changed.

All commands in the successful sequences below exited **0**. The check directory generated for this run was `runs/r05-r06-check.LBtzq6Lr`. Choose a fresh directory for a new run. Logs of failed development checks and fixes are summarized in [review.md](review.md). The release checks verify the existing staged artifacts. There was no new TensorShift build.

## Historical and package regression

```sh
set -eu
df -h .
mkdir -p runs
d="$(mktemp -d runs/r05-r06-check.XXXXXXXX)"
(cd dist && shasum -a 256 -c SHA256SUMS)
./scripts/with-uv run --frozen ruff format --check .
./scripts/with-uv run --frozen ruff check .
./scripts/with-uv run --frozen mypy src research/r05
./scripts/with-uv run --frozen python -m pytest -q tests/test_r05*.py --tb=short
./scripts/with-uv run --frozen python scripts/postgres.py run -- .venv/bin/python -m pytest -q --tb=short
./scripts/with-uv run --frozen tensorshift doctor --profile config/offline.toml
./scripts/with-uv run --frozen tensorshift bench --output "$d/mock-v1"
./scripts/with-uv run --frozen tensorshift bench --suite predictive --output "$d/predictive-v1"
./scripts/with-uv run --frozen python reports/predictive-v2/check_rc1.py "$d"
./scripts/with-uv run --frozen python -m tensorshift.research_v2 final --output "$d/r04"
./scripts/with-uv run --frozen python reports/predictive-v2/compare.py --reproduction "$d/r04"
./scripts/with-uv run --frozen python reports/forecast-v2/compare.py
./scripts/with-uv run --frozen python -m research.r05.diagnosis --logs "$d/r04" | cmp - reports/r05/diagnosis.json
```

| Check | Observed |
|---|---|
| [Root suite](../../runs/r05-r06-check.LBtzq6Lr/root-tests.log) | 276 passed, 0 skipped with real disposable PostgreSQL. 67 R05 tests also passed separately. |
| [Closing checks](../../runs/r05-r06-check.LBtzq6Lr/root-final.log) | 248 files formatted, Ruff clean, strict mypy clean for 78 Python source files. Both test counts confirmed on the final tree. |
| [Historical results](../../runs/r05-r06-check.LBtzq6Lr/history.log) | All 7 M08 and 8 R03 files identical. R04 manifest and ten outputs identical. Passive comparison again gave 40/67 flow and 36/67 trend. Historical promotion gates still fail. |
| Doctor and distribution | Fixed mock-b, local_only, 127.0.0.1:8787. All six staged entries verified before and after the work. |
| R04 input set | `64b693ec4a27b3d50202054ed7dc38010dcb55700bd3cc793495f2111b42ef2c` source ZIP, unchanged. All 322 pre-existing file digests checked. |

The standalone `pytest` console script initially failed collection with `ModuleNotFoundError: research` while `python -m pytest` passed. A marker in `tests/__init__.py` keeps the checkout root importable without installing the research modules into rc1. Rechecked with `./scripts/with-uv run --frozen pytest -q --collect-only` (276 collected) and `./scripts/with-uv run --frozen pytest -q tests/test_r05*.py` (67 passed). The marker is outside both frozen input sets.

## R05 first evaluation, replay and read-only audits

```sh
./scripts/with-uv run --frozen python -m research.r05 validate spikes --output "$d/spikes-validation"
./scripts/with-uv run --frozen python -m research.r05 validate allocation --output "$d/allocation-locked"
cmp "$d/spikes-validation/freeze.json" reports/r05/spikes/freeze.json
cmp "$d/allocation-locked/freeze.json" reports/r05/allocation/freeze.json
./scripts/with-uv run --frozen python -m research.r05 final spikes --output "$d/spikes"
./scripts/with-uv run --frozen python -m research.r05 final allocation --output "$d/allocation"
./scripts/with-uv run --frozen python -m research.r05 reproduce --output "$d/reproduction"
diff -qr "$d/allocation" "$d/reproduction/allocation"
diff -qr "$d/spikes" "$d/reproduction/spikes"
./scripts/with-uv run --frozen python -m research.r05 audit allocation --output "$d/allocation"
./scripts/with-uv run --frozen python -m research.r05 audit spikes --output "$d/spikes"
```

Before first evaluation the reviewed development directories were copied exclusively into the corresponding report directories beside the protocols. No validation command can replace those locks. The accepted report files are exact copies from the successful first runs. The following SHA-256 values bind the two final rosters. Both fresh reproductions had identical file sets and bytes, including raw gzip events, manifests, summaries, audits, reports and exports. The [reproduction log](../../runs/r05-r06-check.LBtzq6Lr/reproduction.log) and [exit record](../../runs/r05-r06-check.LBtzq6Lr/exit.txt) are separate from deterministic outputs.

| Study | Files | Freeze | Final manifest | Raw events |
|---|---:|---|---|---|
| Allocation | 8 | `6df444573dfc23f0a8d23a21a66f8d6e5462df9443764ad3a1995167a9e5023c` | `91ecedb73c7968678ec0024952bd9123115f839cb1254c16bc9b3c02900c6ee8` | `bfd4fafa8bc53c537df2ed04216d8bca4891adb753096e740d6efc8a5e65ef83` |
| Spikes | 9 | `15717a062b9cd9dcb17013b1d3eb9b46a7eabaa3d787079477596650a11b9909` | `c95172d6994eae528816fddffb5281a156c5ec2179a5e37d3b24f40f39536165` | `c67f9d4bd4e3f9210e5564559cd36ecee4c77ca4f5052f3b66929b89027b26c4` |

## R06 and closing integrity

```sh
UV_OFFLINE=1 ./integrations/multica/run demo
./integrations/multica/run test
./integrations/multica/run provider
.venv/bin/python integrations/multica/reproduce.py
shasum -a 256 -c reports/r05/protected.sha256
git diff --check
(cd dist && shasum -a 256 -c SHA256SUMS)
```

The [offline run](../../runs/r05-r06-check.LBtzq6Lr/demo-offline.log) required no downloads with the populated cache. The [bridge record](../r06/report.md) covers the separate pinned package, 16 passing tests per clean wheel run, both actual gateway runs and the NOT RUN Multica layer. A successful discovery check does not establish a model turn. The two synthetic prices in the gateway demo and hardware study have different scopes. No outcome here authorizes changing a live policy.
