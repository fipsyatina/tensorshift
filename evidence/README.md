# Verifying the P02 subset

The [demo](../README.md#quick-start) works before restoration. Use a fresh clone on macOS or Linux, CPython 3.13.18, LF endings, standard Git file modes (0644 and 0755), a filesystem with hard links and about 61 MB for restored files. Keep the working copy private and stop concurrent writers.

```sh
.venv/bin/python scripts/public-evidence.py --restore
.venv/bin/python scripts/public-evidence.py --check
.venv/bin/python scripts/public-evidence.py --check --json
```

The [public command](../scripts/public-evidence.py) verifies the sealed [input list](public-inputs.csv) and [omissions](omissions.json) before using any [mapping](restore.csv). It checks every input and existing target before publishing a file, using the original descriptor-relative no-follow and atomic no-clobber operations. It never unpacks or executes archived payloads. Missing outputs install at mode 0600 under ignored directories. The first run installs 73 files totaling 60,908,551 bytes. Subsequent runs preserve good copies. Repeat after interruption. For a conflict, unknown intermediate file after a crash, unsafe path or wrong digest, preserve the affected workspace and start again in a fresh copy. Check mode reports missing files and never installs them. Any unapproved gap, change or replacement fails.

| Inventory | Verified | Withheld | Limit |
|---|---:|---:|---|
| Input files including both P02 seals | 405 | 15 | Fourteen original images and the rc1 source archive containing them remain private. |
| Restored destinations | 73 | 1 | The same archive would also be a destination in `dist/`. |
| [R05](../reports/r05/protected.sha256) | 307 | 15 | Complete inventory unavailable. Numerical reproduction is separate. |
| [rc1](rc1/SHA256SUMS) | 5 | 1 | Original wheel, sdist, acceptance record and both demo files remain. |
| [R07](../reports/r07/inputs.sha256) | 89 | 0 | Direct only. Nested checks include R05 and rc1. |
| [R08](../reports/r08/evidence.sha256) | 22 | 0 | Direct only. No live task result. |

After installation the distinct path totals are 478 verified and 16 withheld, with zero missing and zero changed. The 16 paths represent 15 excluded files plus the second archive location. The last four rows overlap. The counter for each path describes file integrity within this scope. The [asset scan](../scripts/check-assets.py) separately checks for disguised and nested content. The [test profile](../CONTRIBUTING.md#test-profiles) checks collection and execution.

## Full P01 remains unavailable

The original `scripts/restore-evidence.py --restore` still requires all 74 source mappings. The original `python -m research.r07 check` still requires every protected input. Both must fail here. Never rewrite their inventories, regenerate replacement assets or run the historical capture tools. Full R07 verification, audit and reproduction require a separate complete private distribution.

The [evidence index](../docs/evidence-index.md) distinguishes historical logs from available data. [R04 files](r04/) supply archived validation and final traces. Existing reports also supply shared content. The [rc1 inputs](rc1/) preserve the original metadata and checksums from revision `5c520760a77a1346c322e4c112d8ace80cfcfefd`. Keep new builds outside `dist/`. No new release or permission follows from a successful check.
