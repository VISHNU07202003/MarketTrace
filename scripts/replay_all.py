"""Run the chosen verified engine on clean/damaged/repaired synthetic branches."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.data import BRANCHES, run_paths, verify_records  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", choices=("rust", "cpp"), required=True)
    p.add_argument("--binary", type=Path, help="Engine executable; default release path")
    args = p.parse_args()
    binary = args.binary or ROOT / ("rust-engine/target/release/markettrace-rs" if args.engine == "rust"
                                   else "build-release/markettrace_cli")
    binary = binary.resolve()
    if not binary.is_file():
        p.error(f"Engine executable not found: {binary}")
    out = ROOT / "runs"
    out.mkdir(exist_ok=True)
    # Validate all generated results before replacing any prior outputs.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        staged = []
        for branch in sorted(BRANCHES):
            fixture = ROOT / f"fixtures/incident_{branch}.json"
            result = Path(tmp) / f"{branch}.json"
            subprocess.run([str(binary), str(fixture), "--output", str(result)], check=True, cwd=ROOT)
            records = json.loads(result.read_text())
            paths = run_paths(branch)
            verify_records(json.loads(fixture.read_text()), records,
                           json.loads(paths["reference"].read_text()))
            staged.append((result, paths[args.engine]))
            print(f"[PASS] {args.engine}: {branch}: {len(records)} records match canonical fixture contract")
        for src, dest in staged:
            os.replace(src, dest)


if __name__ == "__main__":
    main()
