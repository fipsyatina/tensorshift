# Mock policy study v1

The adaptive route did not meet the two promotion gates for quality and cost. It returned 194 verified answers on 200 jobs. Fixed B returned 198, and cheapest returned 193. Adaptive saved synthetic credit against fixed B but cost more than the other eligible baseline. The 95% paired lower bound versus fixed B was −4 percentage points, below the −2 point floor. Keep fixed B active. These fixtures cannot demonstrate real savings.

The pinned [protocol](../protocol.md) predates the observations. The mock policy freeze was 1a03d75 and the [input manifest](manifest.json) covers the 500 generated public inputs. The measured environment was CPython 3.13.18 on macOS arm64 with the project's uv lock. Durations are controlled mock-clock milliseconds. There was no remote provider, hardware energy measurement or real invoice in this experiment.

## Reproduce outside any live workspace

From the checkout after the README's frozen installation, use a fresh output directory. The installed command reconstructs its synthetic corpus without consulting the service or a private journal.

```sh
.venv/bin/tensorshift bench --output runs/mock-v1
.venv/bin/tensorshift replay --output runs/mock-v1
.venv/bin/python reports/mock-v1/compare.py runs/mock-v1
for f in manifest.json snapshot.json calibration.jsonl validation.jsonl test.jsonl report.md report.json
do
    cmp "reports/mock-v1/$f" "runs/mock-v1/$f" || exit 1
done
```

The comparison script reads only sanitized evidence. It checks recorded cohort sizes, recomputes reports and paired intervals and demonstrates four cases. For an independent accounting check, use a disposable PostgreSQL cluster after the separate database setup in [ledger-run.md](../../docs/ledger-run.md).

```sh
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/verify-experiment.py runs/mock-v1
```

The test costs 3,959,000,000 synthetic nUSD for 608 attempts on 600 jobs. Calibration and three-policy validation cost 2,600,000,000 and 1,980,000,000 additional nUSD. Across all three phases the isolated mock budget spent 8,539,000,000 nUSD for 1,311 receipts with zero unknown charges. There is no cross-experiment balance. The earlier baseline-only validation packet is a separate reproducibility check. Do not combine it with this experiment.

## Four checks printed by compare.py

| Case | Expected observation |
|---|---|
| c33919 | Adaptive chooses A on a single-item order at 3,000,000 nUSD. |
| c25436 | Adaptive excludes A below the multi-item quality floor and selects B at 10,000,000 nUSD. |
| c56653 | Cheapest receives invalid JSON from A, then B succeeds. Both charges total 13,000,000 nUSD. |
| First 99 single-item calibration pairs | Cold start permits B only with no alternate. No provider is called to compute this proposal. |

[report.md](report.md) shows nearest-rank p95 for every job and for successful jobs. [report.json](report.json) includes quality, billing completeness and rejection counts. Every test case has observations for each direct primary. Replay records 600 such alternative estimates. This does not identify a different route's second-call latency. A missing direct measurement stays unknown. The bootstrap represents uncertainty across these synthetic cases only. Use a new independent test set for any test-informed changes.

Each line of the three JSONL files is an [event-v1](../../schemas/event-v1.json) record. The pre-dispatch inputs, chronological decisions, attempts and eventual verification are separate fields. Costs are integer nUSD. A failed delivery is a failed job, while an unverified delivery would have a null verdict. For an optional schema check use a disposable validation environment from the project root.

```sh
scripts/with-uv run --no-project --python .venv/bin/python --with jsonschema==4.25.1 python - <<'PY'
from pathlib import Path
from jsonschema import Draft202012Validator
import json
schema = json.loads(Path("schemas/event-v1.json").read_text())
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema)
count = 0
for path in Path("reports/mock-v1").glob("*.jsonl"):
    for line in path.read_text().splitlines():
        event = json.loads(line)
        validator.validate(event)
        count += 1
assert count == 1300
assert not validator.is_valid(dict(event, text="leak"))
PY
```
