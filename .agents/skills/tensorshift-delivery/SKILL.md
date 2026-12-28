---
name: tensorshift-delivery
description: Start or resume a TensorShift milestone, verify Python packaging and CLI behavior, or hand off evidence for a TS task. Use for implementation sequencing and clean-install checks.
---

# Turn the next task into a reproducible change

1. Read the owner's target and `STATUS.md`. Inspect the tree, applicable instructions and existing tests. Find the first task within scope with absent or stale evidence. Match its ID to `START_TENSORSHIFT_EN.md`, `docs/PLAN-UA.md` and the acceptance row in `docs/BUILD.md`. Do not start implementation for a status inquiry.
2. Select the smallest end-to-end change that demonstrates that task. State the expected observation, one failure and the test boundary. Reproduce the defect or fail the new test when practical, implement, re-run and inspect differences.
3. When a missing dependency blocks an integration check, record the attempted command and what would unblock it. Continue independent checks within scope without marking a dependent stage verified.

## Packaging and CLI boundary

For M00, inspect the interpreter and tool paths, then choose a supported pinned Python version. Use the existing toolchain when viable. With uv, generate and review `uv.lock` before the first frozen sync. For another toolchain, document an equivalent isolated, locked install. Separate distribution metadata, `import tensorshift` and the shell entry `tensorshift.cli:main`.

Run format, lint, type and test checks from `AGENTS.md` that apply to the selected toolchain. Build into a fresh output directory so an old wheel cannot pass. Install that exact wheel in a second disposable environment, clear `PYTHONPATH` and change outside the checkout. Use that environment's Python and CLI. Confirm the module path points into the install. Check help, version, healthy doctor (0), malformed configuration (1), unknown option (2) and absence of synthetic canaries in both streams. No provider, database or collector is required by M00. For M01, run the ten-order demo twice with external requests denied. Compare decisions, costs and verdicts after normalizing generated IDs and timestamps.

## Handoff

Record task, revision or working change identity, environment, exact sanitized command, exit result, observed behavior, evidence file and limits. Distinguish a prepared CI definition from a CI run. Invalidate affected results after edits. Advance the next task only on evidence. Preserve the requested end milestone on resume. For a build spanning multiple stages, move directly to the next authorized stage after a successful check. Explain one concept in Ukrainian using the command just verified.

## Preserve milestone order

Use M00–M09 → R01 → R02 → R03 → M10 → M11. Match TS-061–075 to the three research stages before starting TS-051. Do not treat 60 historical planner marks as proof of the new work. When resuming an existing build, verify the research dependencies and recheck any affected dashboard and release evidence. Keep a request ending at M08 scoped to the offline three-policy study.

## P01 source snapshots

Use [the contributor checks](../../../CONTRIBUTING.md) from a fresh clone. Run the demo before historical restoration. Check exact tracked paths, modes, dependency locks and the wheel outside the tree. Reject skipped database coverage. Compare the extracted export with the tested tree.

## P02 profile

Follow the [current contributor commands](../../../CONTRIBUTING.md). Check exact collection and JUnit results separately for core and bridge. Collect the eight full-only cases without running them here. Keep the recording in the reviewed Git tree. Verify the subset twice and keep full verification unavailable.
