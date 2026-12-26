"""Run bounded offline loopback gRPC benchmark; record raw stream summaries and provenance."""
import argparse
import json
import os
import platform
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from compare import file_hash


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--fixture", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repetitions", type=int, default=10)
    p.add_argument("--warmups", type=int, default=1)
    p.add_argument("--window", type=int, default=32)
    p.add_argument("--timeout", type=int, default=600)
    args = p.parse_args()
    binary, fixture = args.binary.resolve(strict=True), args.fixture.resolve(strict=True)
    if args.timeout <= 0:
        p.error("timeout must be positive")
    load = os.getloadavg() if hasattr(os, "getloadavg") else None
    with tempfile.TemporaryDirectory(prefix="markettrace-grpc-") as temp:
        report_path = Path(temp) / "report.json"
        subprocess.run([str(binary), str(fixture), str(args.repetitions), str(args.warmups),
                        str(args.window), str(report_path)], check=True, timeout=args.timeout)
        report = json.loads(report_path.read_text())
    if (not report["all_records_exact"] or len(report["samples"]) != args.repetitions or
            not all(s["all_records_exact"] for s in report["samples"])):
        raise AssertionError("stream parity or run count mismatch")
    report.update({
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "binary_sha256": file_hash(binary),
        "fixture": fixture.name,
        "fixture_sha256": file_hash(fixture),
        "fixture_bytes": fixture.stat().st_size,
        "host_platform": platform.platform(),
        "host_processor": platform.processor(),
        "initial_load_average": load,
        "release_build": "caller supplied executable; verify release flags",
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
