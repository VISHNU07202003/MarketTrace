"""Compare C++ and Rust CLI output to all seven independent golden fixture pairs."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.data import verify_records  # noqa: E402

PAIRS = (
    ("clean_run", "expected_clean_metrics"),
    ("faulted_run", "expected_faulted_metrics"),
    ("holdout_clean_run", "expected_holdout_clean_metrics"),
    ("holdout_faulted_run", "expected_holdout_faulted_metrics"),
    ("incident_clean", "expected_incident_clean_metrics"),
    ("incident_damaged", "expected_incident_damaged_metrics"),
    ("incident_repaired", "expected_incident_repaired_metrics"),
)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpp", type=Path, default=ROOT / "build-release/markettrace_cli")
    p.add_argument("--rust", type=Path, default=ROOT / "rust-engine/target/release/markettrace-rs")
    a = p.parse_args()
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for fixture, expected in PAIRS:
            source = ROOT / "fixtures" / f"{fixture}.json"
            golden = json.loads((ROOT / "fixtures" / f"{expected}.json").read_text())
            events = json.loads(source.read_text())
            for name, binary in (("cpp", a.cpp), ("rust", a.rust)):
                result = Path(tmp) / f"{name}.json"
                subprocess.run([str(binary.resolve()), str(source), "--output", str(result)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                verify_records(events, json.loads(result.read_text()), golden)
            print(f"[PASS] {fixture}: {len(events)} records match both engines and golden canonical fields")
            total += len(events)
    print(f"[PASS] {total} records across {len(PAIRS)} fixture pairs; diagnostic wording is not compared")


if __name__ == "__main__":
    main()
