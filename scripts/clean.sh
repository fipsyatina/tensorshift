#!/bin/sh
set -eu
src="$PWD"
unset PYTHONPATH PYTHONHOME
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
uv build --wheel --out-dir "$work"
uv venv --python "$(cat .python-version)" "$work/env"
uv pip install --python "$work/env/bin/python" "$work"/*.whl
cp config/offline.toml "$work/"
cd "$work"
export PATH="$work/env/bin:$PATH"
python -I -c 'import sys,tensorshift; print(tensorshift.__file__); assert tensorshift.__file__.startswith(sys.prefix)'
tensorshift --version
tensorshift --help
tensorshift doctor --profile offline.toml
printf 'broken = "CANARY47' > broken.toml
check() {
  code="$1"
  shift
  rc=0
  tensorshift "$@" >log 2>&1 || rc=$?
  test "$rc" = "$code" && ! grep -q CANARY47 log || exit 1
  echo "Expected exit $rc, redaction OK"
}
check 1 doctor --profile broken.toml
check 2 --CANARY47
tensorshift demo > demo.jsonl
diff -u "$src/fixtures/smoke/expected.jsonl" demo.jsonl
tensorshift bench > bench.json
tensorshift replay > replay.json
cat replay.json
for file in manifest.json snapshot.json report.json report.md calibration.jsonl validation.jsonl test.jsonl; do
    cmp "$src/reports/mock-v1/$file" "runs/mock-v1/$file"
done
echo "Installed wheel reproduces mock results byte for byte"
