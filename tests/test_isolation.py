"""A policy can see model capabilities and constraints, never the evaluator."""

import ast
import hashlib
import json
from dataclasses import fields
from pathlib import Path

import pytest

from tensorshift.domain import Candidate, Request
from tensorshift.evaluation.dataset import generate, reference, serialize, validate


def test_frozen_corpus_and_label_boundary():
    root = Path("datasets/orders-v1")
    cases = generate()
    validate(cases)
    source = (root / "inputs.jsonl").read_bytes()
    assert serialize(cases).encode() == source
    assert (
        hashlib.sha256(source).hexdigest()
        == json.loads((root / "manifest.json").read_text())["sha256"]
    )
    assert b'"total_cents"' not in source
    with pytest.raises(ValueError):
        reference(next(c for c in cases if c.split == "test"), stage="validation")
    for record in (Candidate, Request):
        assert not {f.name for f in fields(record)} & {
            "expected",
            "answer",
            "target_label",
            "verified",
            "reference",
            "split",
            "fault",
        }


def test_no_label_dependency():
    package = Path("src/tensorshift")
    for folder in ("routing", "adapters", "services"):
        for file in (package / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(file.read_text())):
                if isinstance(node, ast.ImportFrom):
                    if "evaluation" in (node.module or ""):
                        assert [name.name for name in node.names] == ["parse_order"]
                elif isinstance(node, ast.Import):
                    assert all("evaluation" not in name.name for name in node.names)
