"""Bind one validation selection to an immutable experiment before generating test data."""

import io
import json
import platform
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Any
from zipfile import ZipFile, ZipInfo

import tensorshift.research_v2.study as old

type Record = dict[str, Any]
STUDIES = ("allocation", "spikes")
REPORTS = Path("reports/r05")
CODE = Path("research/r05")
R04_FREEZE = "d10e4dbe7ef82b2a53d68f6701c5258d77abc37691a0c4d97cd2af53b17aa5d2"
R04_SOURCE = "64b693ec4a27b3d50202054ed7dc38010dcb55700bd3cc793495f2111b42ef2c"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        h = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def encode(row: Record) -> bytes:
    return (json.dumps(row, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def read(path: Path) -> Record:
    result = json.loads(path.read_bytes())
    if not isinstance(result, dict):
        raise ValueError(f"Object required in {path.name}")
    return result


def put(path: Path, data: bytes) -> None:
    with path.open("xb") as file:
        file.write(data)


def check_r04() -> None:
    source = old.POLICY / "source.zip"
    pin = old.POLICY / "freeze.json"
    if (
        digest(pin) != R04_FREEZE
        or digest(source) != R04_SOURCE
        or old.snapshot() != source.read_bytes()
        or Path(old.__file__).resolve()
        != Path("src/tensorshift/research_v2/study.py").resolve()
    ):
        raise ValueError("R04 dependency drift")
    for folder, key in (
        (old.POLICY, "validation_sha256"),
        (old.FORECAST, "forecast_validation_sha256"),
    ):
        if digest(folder / "validation.json") != read(pin)[key]:
            raise ValueError("R04 validation drift")


def archive(study: str) -> bytes:
    """The embedded v2 archive includes every imported gateway module and the uv lock."""
    check_r04()
    members = [
        old.POLICY / "source.zip",
        old.POLICY / "freeze.json",
        old.POLICY / "validation.json",
        old.FORECAST / "validation.json",
        REPORTS / study / "protocol.md",
        Path("research/__init__.py"),
        *sorted(CODE.glob("*.py")),
        *sorted((CODE / study).rglob("*.py")),
    ]
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path in members:
            if path.is_symlink():
                raise ValueError("Unexpected input link")
            info = ZipInfo(path.as_posix())
            info.create_system = 3
            archive.writestr(info, path.read_bytes())
    return buffer.getvalue()


def hashes(directory: Path, omit: tuple[str, ...] = ()) -> dict[str, str]:
    result = {}
    for path in sorted(directory.rglob("*")):
        name = path.relative_to(directory).as_posix()
        if path.is_symlink():
            raise ValueError("Unexpected evidence link")
        if path.is_file() and name not in omit:
            result[name] = digest(path)
    return result


def lock(study: str, folder: Path, config: Record, source: bytes) -> Record:
    design = encode(config)
    if (folder / "config.json").read_bytes() != design or (
        folder / "source.zip"
    ).read_bytes() != source:
        raise ValueError("Configuration, protocol or source drift")
    return dict(
        study=study,
        python=platform.python_version(),
        implementation=platform.python_implementation(),
        config_sha256=sha256(design).hexdigest(),
        source_sha256=sha256(source).hexdigest(),
        protocol_sha256=digest(REPORTS / study / "protocol.md"),
        selection_sha256=digest(folder / "selection.json"),
        development=hashes(folder / "development"),
        r04_source_sha256=R04_SOURCE,
        root_lock_sha256=digest(Path("uv.lock")),
    )


def frozen(study: str, config: Record) -> Record:
    folder = REPORTS / study
    expected = lock(study, folder, config, archive(study))
    if (folder / "freeze.json").read_bytes() != encode(expected):
        raise ValueError("Frozen environment, selection or development evidence drift")
    return read(folder / "selection.json")


def validate(study: str, output: Path) -> None:
    """Development only. There is deliberately no split, schedule or input-path parameter."""
    source = archive(study)
    module = import_module(f"research.r05.{study}")
    config = module.config()
    output.mkdir(parents=True, exist_ok=False)
    put(output / "source.zip", source)
    put(output / "config.json", encode(config))
    development = output / "development"
    development.mkdir()
    selection = module.validate(development)
    put(output / "selection.json", encode(selection))
    put(
        output / "freeze.json",
        encode(lock(study, output, module.config(), archive(study))),
    )


def export(study: str, output: Path) -> bytes:
    summary = read(output / "summary.json")["export"]
    fields = {"baseline", "effect", "lower", "upper", "unit", "decision", "limitations"}
    if (
        set(summary) != fields
        or summary["decision"] not in ("INCONCLUSIVE", "NOT_SUPPORTED", "SUPPORTED")
        or summary["unit"] != "percentage_points"
        or any(
            not isinstance(summary[k], str) or not 1 <= len(summary[k]) <= 300
            for k in ("baseline", "limitations")
        )
        or (
            type(summary["effect"]) not in (int, float)
            and not (
                summary["effect"] is None
                and summary["lower"] is None
                and summary["decision"] == "INCONCLUSIVE"
            )
        )
        or (summary["lower"] is None and summary["decision"] != "INCONCLUSIVE")
        or any(
            summary[k] is not None and type(summary[k]) not in (int, float)
            for k in ("lower", "upper")
        )
        or (summary["lower"] is None) != (summary["upper"] is None)
        or summary["lower"] is not None
        and summary["lower"] > summary["upper"]
        or summary["decision"] == "SUPPORTED"
        and (summary["lower"] is None or summary["lower"] <= 0)
    ):
        raise ValueError("Invalid study export")
    return encode(
        dict(study=study, manifest_sha256=digest(output / "manifest.json"), **summary)
    )


def verify(study: str, output: Path, *, reproduce: bool) -> None:
    folder = REPORTS / study
    manifest = output / "manifest.json"
    files = hashes(output, ("manifest.json", "export.json"))
    if (
        manifest.read_bytes() != encode(dict(study=study, hashes=files))
        or files["freeze.json"] != digest(folder / "freeze.json")
        or (output / "export.json").read_bytes() != export(study, output)
    ):
        raise ValueError("Manifest membership, digest or export mismatch")
    if reproduce:
        for name in (
            "manifest.json",
            "export.json",
            "summary.json",
            "audit.json",
            "report.md",
        ):
            if (output / name).read_bytes() != (folder / name).read_bytes():
                raise ValueError(f"Frozen reproduction mismatch in {study}/{name}")


def final(study: str, output: Path, *, reproduce: bool) -> None:
    """Consume only the locked decision. Never call validate, select or refit."""
    # Do not import a changed study, even if its module has initialization code.
    folder = REPORTS / study
    if archive(study) != (folder / "source.zip").read_bytes():
        raise ValueError("Frozen dependency drift")
    module = import_module(f"research.r05.{study}")
    selection = frozen(study, module.config())
    output.mkdir(parents=True, exist_ok=False)
    put(output / "freeze.json", (REPORTS / study / "freeze.json").read_bytes())
    try:
        put(output / "summary.json", encode(module.final(output, selection)))
        put(output / "audit.json", encode(module.audit(output)))
        frozen(study, module.config())
        put(output / "manifest.json", encode(dict(study=study, hashes=hashes(output))))
        put(output / "export.json", export(study, output))
        verify(study, output, reproduce=reproduce)
    except BaseException as error:
        put(
            output / "INVALID.txt",
            f"Interrupted or failed evaluation: {type(error).__name__}. Preserve for investigation.\n".encode(),
        )
        raise
