# Manual policy and estimator rollback

This drill switches the selector and estimator together on a disposable R03 preview. It calls the same estimator and hybrid selector used by the experiment, at 78% emulated accelerator utilization and a rising queue. No service configuration, M08 snapshot, provider call or reservation changes. The accepted service remains fixed mock-b.

## Procedure

Use a fresh directory for this drill. For an existing offline study, use its pin file and inspect it with `--show` before making a change. A successful change retains one previous pair. Rolling back consumes the recovery point, so repeating the command cannot accidentally restore the rejected candidate.

```sh
work=$(mktemp -d)
pin="$work/selector.json"
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --pin reactive persistence-v1
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --preview
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --pin predictive trend-v1
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --preview
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --rollback
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --preview
.venv/bin/python -m tensorshift.forecasting.pins "$pin" --show
```

Check the policy, estimator, local-only selection and zero-credit denial. On a missing or damaged file, stop the offline experiment and recover a known-good pin copy. Never edit the checksum or submit another request to recreate a missing answer.

## Observations

2026-12-28 UTC, CPython 3.13.18 on macOS arm64. Each operation used a new process. Every command above exited 0. A second rollback immediately after recovery exited 1. A subsequent inspection still showed the recovered pair.

| State | Policy | Estimator | Predicted queue peak | Allowed | Local only | Stale forecast | No credit |
|---|---|---|---:|---|---|---|---|
| Initial | reactive | persistence-v1 | 5 | mac | mac | mac | denied |
| Candidate | predictive | trend-v1 | 13 | gpu | mac | mac | denied |
| Recovered | reactive | persistence-v1 | 5 | mac | mac | mac | denied |

The GPU is an emulated external destination. The stale case advances the clock by 31 seconds with fresh resource readings. Policy and estimator changes use a file lock, checksum and one atomic rename. The checksum detects accidental corruption and does not authenticate the author.

`.venv/bin/pytest -q tests/test_pins.py` first failed to import the unimplemented module. After implementation six tests passed. They include independent estimator-only and policy-only recovery, rollback on a copied state, 32 concurrent identical updates, an interrupted rename, corrupt data and absence of an earlier revision. A rollback to a previous estimator rejects a still-fresh forecast from the superseded estimator.
