import json
import shutil
from pathlib import Path

import pytest

from app.data import ROOT, BRANCHES, load_branch, run_paths


@pytest.fixture
def sample_repo(tmp_path):
    (tmp_path / "runs").mkdir()
    (tmp_path / "fixtures").mkdir()
    for b in BRANCHES:
        for f in (f"incident_{b}.json", f"expected_incident_{b}_metrics.json"):
            shutil.copyfile(ROOT / "fixtures" / f, tmp_path / "fixtures" / f)
    return tmp_path


def test_explicit_engine_missing_does_not_fallback(sample_repo):
    with pytest.raises(ValueError, match="Missing rust records"):
        load_branch("damaged", "rust", root=sample_repo)


def test_auto_prefers_complete_rust_set(sample_repo):
    for branch in BRANCHES:
        paths = run_paths(branch, sample_repo)
        shutil.copyfile(paths["reference"], paths["rust"])
        shutil.copyfile(paths["reference"], paths["cpp"])
    assert load_branch("damaged", "auto", root=sample_repo)[2] == "RUST ENGINE"
    assert load_branch("damaged", "cpp", root=sample_repo)[2] == "C++ ENGINE"


def test_corrupted_record_rejected(sample_repo):
    paths = run_paths("damaged", sample_repo)
    records = json.loads(paths["reference"].read_text())
    records[0]["metrics"]["is_empty"] = not records[0]["metrics"]["is_empty"]
    paths["rust"].write_text(json.dumps(records))
    with pytest.raises(ValueError, match="metric mismatch"):
        load_branch("damaged", "rust", root=sample_repo)
