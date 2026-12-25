"""Separate Linux peak-memory samples via a minimal C wait4 parent."""
import argparse
import json
import platform
import statistics
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from compare import checkpoints, file_hash


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--helper", type=Path, required=True)
    p.add_argument("--cli-report", type=Path, required=True)
    p.add_argument("--fixture-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repetitions", type=int, default=3)
    args = p.parse_args()
    if platform.system() != "Linux" or args.repetitions < 1:
        p.error("Linux and at least one repetition required")
    repo = Path(__file__).resolve().parent.parent
    prior = json.loads(args.cli_report.read_text())
    report = {"schema": 1, "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Linux wait4 ru_maxrss KiB of engine child after exec from a minimal standalone C parent; includes process parsing/replay/export, not individual allocations",
              "repetitions": args.repetitions, "helper_sha256": file_hash(args.helper),
              "binaries": prior["binaries"], "workloads": []}
    with tempfile.TemporaryDirectory(prefix="markettrace-rss-") as temp:
        for w in prior["workloads"]:
            fixture = (args.fixture_dir / w["fixture"]).resolve()
            if file_hash(fixture) != w["input_sha256"]:
                raise AssertionError("fixture differs from paired benchmark")
            expected = json.loads(fixture.read_text())
            item = {"fixture": w["fixture"], "input_sha256": w["input_sha256"],
                    "parity_sha256": w["parity_sha256"]}
            for name in ("cpp", "rust"):
                bin = (repo / prior["binaries"][name]["path"]).resolve()
                if file_hash(bin) != prior["binaries"][name]["sha256"]:
                    raise AssertionError("binary differs from paired benchmark")
                samples = []
                for i in range(args.repetitions):
                    out = Path(temp) / "records.json"
                    out.unlink(missing_ok=True)
                    result = subprocess.run([str(args.helper.resolve()), str(bin), str(fixture),
                                             "--output", str(out)], check=True, capture_output=True, text=True)
                    rss = int(result.stdout.strip())
                    if rss <= 0:
                        raise AssertionError("nonpositive peak RSS")
                    if checkpoints(out, expected)[0] != w["parity_sha256"]:
                        raise AssertionError("memory-run canonical parity failed")
                    samples.append(rss)
                item[name] = {"peak_rss_kib_samples": samples, "median_peak_rss_kib": statistics.median(samples)}
            item["all_runs_canonical_parity"] = True
            report["workloads"].append(item)
            print(item["fixture"], item["cpp"], item["rust"], flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
