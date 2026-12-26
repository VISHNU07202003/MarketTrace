"""Paired release-CLI benchmark with full per-delivery parity checks."""
import argparse
import collections
import hashlib
import json
import math
import os
import platform
import random
import statistics
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from workloads import write_workloads


def percentile(samples, p):
    """Nearest rank (empirical p95 needs >=20 samples for meaningful resolution)."""
    return sorted(samples)[max(0, math.ceil(p * len(samples)) - 1)]


def invoke(binary, fixture, result_path):
    result_path.unlink(missing_ok=True)
    start = time.perf_counter_ns()
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
            [str(binary), str(fixture), "--output", str(result_path)],
            stdout=subprocess.DEVNULL, stderr=errors) as proc:
        if hasattr(os, "wait4"):
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
            # Linux reports KiB; macOS reports bytes. No unsupported unit guesses.
            rss = (usage.ru_maxrss if platform.system() == "Linux"
                   else usage.ru_maxrss / 1024 if platform.system() == "Darwin" else None)
        else:
            proc.wait()
            rss = None
        elapsed = (time.perf_counter_ns() - start) / 1e9
        if proc.returncode != 0:
            errors.seek(0)
            raise RuntimeError(f"{binary} exited {proc.returncode}: {errors.read().decode(errors='replace')}")
    if not result_path.is_file():
        raise RuntimeError(f"{binary} produced no JSON output")
    return elapsed, rss, result_path.stat().st_size


def checkpoints(path, expected):
    records = json.loads(path.read_text())
    if not isinstance(records, list) or len(records) != len(expected):
        raise AssertionError(f"record count or type mismatch in {path}")
    digest = hashlib.sha256()
    decisions, states = collections.Counter(), collections.Counter()
    required = {"best_bid_ticks", "best_ask_ticks", "midpoint_ticks", "midpoint_half_ticks",
                "spread_ticks", "is_crossed", "is_empty"}
    for e, r in zip(expected, records):
        if r["delivery_id"] != e["delivery_id"] or r["decision"]["delivery_id"] != e["delivery_id"]:
            raise AssertionError("delivery identity mismatch")
        if r["decision"]["decision_time_ns"] != e["receive_time_ns"]:
            raise AssertionError("decision time mismatch")
        if set(r["metrics"]) != required:
            raise AssertionError("metric fields mismatch")
        decisions[r["decision"]["code"]] += 1
        states[r["decision"]["resulting_book_state"]] += 1
        # Reason strings are diagnostic wording, not canonical decision semantics.
        if not isinstance(r["decision"].get("reason"), str) or not r["decision"]["reason"].strip():
            raise AssertionError("missing decision reason")
        canonical = dict(r)
        canonical["decision"] = {k: v for k, v in r["decision"].items() if k != "reason"}
        digest.update(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode())
        digest.update(b"\n")
    return digest.hexdigest(), dict(decisions), dict(states)


def summarize(samples, count):
    times = [s[0] for s in samples]
    rss = [s[1] for s in samples if s[1] is not None]
    return {
        "samples": [{"wall_seconds": t, "peak_rss_kib": r, "output_bytes": size}
                    for t, r, size in samples],
        "p50_wall_seconds": statistics.median(times),
        "p95_wall_seconds": percentile(times, .95),
        "p99_wall_seconds": percentile(times, .99),
        "tail_sample_warning": "Fewer than 100 repetitions: empirical p99 is coarse and may be maximum." if len(times) < 100 else None,
        "median_deliveries_per_second": statistics.median(count / t for t in times),
        "median_peak_rss_kib": statistics.median(rss) if rss else None,
        "max_peak_rss_kib": max(rss) if rss else None,
    }


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(args):
    binaries = {"cpp": args.cpp.resolve(strict=True), "rust": args.rust.resolve(strict=True)}
    paths = write_workloads(args.fixture_dir, args.sizes, args.seed, args.workloads)
    report = {
        "schema": 1,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "machine": platform.machine(),
        "logical_cpu_count": os.cpu_count(), "python": platform.python_version(),
        "processor": platform.processor(),
        "rss_caveat": "wait4 child high-water RSS can include inherited pre-exec parent memory; not isolated engine memory (especially when equal across engines). Do not infer memory reduction from this measurement.",
        "initial_load_average": os.getloadavg() if hasattr(os, "getloadavg") else None,
        "scope": "release CLI wall time: process launch, JSON read and parse, replay, JSON output serialization/write, exit; excludes generation, parity check, output deletion and filesystem fsync",
        "release_builds": "caller supplied paths; verify release flags separately",
        "binaries": {name: {"path": os.path.relpath(p, Path(__file__).resolve().parent.parent), "sha256": file_hash(p)}
                     for name, p in binaries.items()},
        "input": "deterministic synthetic single-instrument, not live market data",
        "warmups_per_engine": args.warmups, "repetitions_per_engine": args.repetitions,
        "seed": args.seed, "workloads": [],
    }
    rng = random.Random(args.seed)
    with tempfile.TemporaryDirectory(prefix="markettrace-bench-") as temp:
        for fixture in paths:
            expected = json.loads(fixture.read_text())
            samples = {name: [] for name in binaries}
            parity = None
            paired_orders = []
            for i in range(args.warmups + args.repetitions):
                names = list(binaries)
                rng.shuffle(names)  # paired within each repetition, randomized order
                paired_orders.append({"warmup": i < args.warmups, "engine_order": names})
                for name in names:
                    result = Path(temp) / f"{name}.json"
                    sample = invoke(binaries[name], fixture.resolve(), result)
                    check = checkpoints(result, expected)
                    if parity is None:
                        parity = check
                    elif check != parity:
                        raise AssertionError(f"{fixture.name}: {name} run {i} output parity failed")
                    if i >= args.warmups:
                        samples[name].append(sample)
            record = {
                "fixture": fixture.name, "delivery_count": len(expected),
                "input_bytes": fixture.stat().st_size,
                "input_sha256": file_hash(fixture),
                "parity_sha256": parity[0], "decision_counts": parity[1],
                "quality_state_counts": parity[2], "all_runs_canonical_parity": True, "paired_run_orders": paired_orders,
                **{name: summarize(s, len(expected)) for name, s in samples.items()},
            }
            report["workloads"].append(record)
            print(f"{fixture.name}: canonical parity; "
                  + ", ".join(f"{n} {record[n]['median_deliveries_per_second']:,.0f} deliveries/s"
                              for n in binaries), flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpp", type=Path, required=True)
    p.add_argument("--rust", type=Path, required=True)
    p.add_argument("--fixture-dir", type=Path, default=Path(__file__).parent / "runs/fixtures")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--sizes", nargs="+", type=int, default=[10_000, 100_000])
    p.add_argument("--workloads", nargs="+", choices=["clean", "faulted"], default=["clean", "faulted"],
                   help="Choose one or both benchmark workload families")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--warmups", type=int, default=2)
    p.add_argument("--repetitions", type=int, default=20)
    args = p.parse_args()
    if args.warmups < 0 or args.repetitions < 1:
        p.error("warmups >= 0 and repetitions >= 1 required")
    report = run(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
