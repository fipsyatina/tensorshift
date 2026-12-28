#!/bin/sh
# Keep the release-era scripts/clean.sh and its dependency resolution frozen.
set -eu
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
root=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export UV_PROJECT_ENVIRONMENT="$work/env"
uv sync --frozen --no-dev --no-install-project
uv build --wheel --out-dir "$work/build"
set -- "$work"/build/*.whl
test "$#" -eq 1
wheel=$1
"$work/env/bin/python" -I - "$wheel" <<'PY'
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile

wheel = Path(sys.argv[1])
sources = {p.relative_to("src").as_posix():p for p in Path("src/tensorshift").rglob("*.py")}
with ZipFile(wheel) as z:
    names = [entry.filename for entry in z.infolist() if not entry.is_dir()]
    package = {n for n in names if not n.startswith("tensorshift-1.0.0rc1.dist-info/")}
    if len(set(names)) != len(names) or package != sources.keys():
        raise SystemExit("Unexpected wheel membership")
    if any(z.read(n) != path.read_bytes() for n, path in sources.items()):
        raise SystemExit("Source drift")
print("Wheel sources verified",len(sources),sha256(wheel.read_bytes()).hexdigest())
PY
cd "$work"
uv pip install --python env/bin/python --no-deps "$wheel"
uv pip check --python env/bin/python
env/bin/python -I - <<'PY'
import sys
from pathlib import Path
import tensorshift
path = Path(tensorshift.__file__).resolve()
assert path.is_relative_to(Path(sys.prefix).resolve()) and "site-packages" in path.parts
print("Installed import",path.relative_to(sys.prefix))
PY
env/bin/tensorshift --version
env/bin/tensorshift --help
env/bin/tensorshift doctor --profile "$root/config/offline.toml"
printf 'broken = "CANARY47' > broken.toml
expect_exit() {
  code="$1"
  shift
  rc=0
  env/bin/tensorshift "$@" >log 2>&1 || rc=$?
  test "$rc" = "$code" && ! grep -q CANARY47 log || exit 1
  echo "Expected exit $rc, redaction OK"
}
expect_exit 1 doctor --profile broken.toml
expect_exit 2 --CANARY47
env/bin/tensorshift demo > demo.jsonl
diff -u "$root/fixtures/smoke/expected.jsonl" demo.jsonl
