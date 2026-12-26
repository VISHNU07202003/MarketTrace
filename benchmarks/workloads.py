"""Synthetic deterministic benchmark fixtures; no exchange/live data."""
import argparse
import hashlib
import json
import random
from pathlib import Path


def generate(count: int, depth: int, faulted: bool, seed: int = 42):
    if depth < 2 or count < 2 * depth + 2:
        raise ValueError("count must exceed a complete snapshot; depth >= 2")
    rng = random.Random(seed)
    rows = []
    seq, now = 100, 1_700_000_000_000_000_000
    run = f"bench_{'faulted' if faulted else 'clean'}_{count}_{depth}_{seed}"

    def emit(kind, side="NONE", price=0, size=0, advance=0, delta=1_000_000):
        nonlocal seq, now
        if len(rows) >= count:
            return
        seq += advance
        now += delta
        identity = f"{kind}|{side}|{price}|{size}|{seq}"
        rows.append(dict(run_id=run, delivery_id=f"del_{len(rows)+1:09d}",
                         source="synthetic_benchmark", source_session="bench_session",
                         instrument="BTC-USD", message_kind=kind, provider_event_id=None,
                         provider_sequence=None if kind == "TIMER" else seq,
                         provider_time_ns=None, receive_time_ns=now, replay_time_ns=now,
                         side=side, price_ticks=price, size_units=size,
                         payload_hash=hashlib.sha256(identity.encode()).hexdigest()[:16]))

    def snapshot():
        emit("SNAPSHOT")
        for i in range(depth):
            emit("SNAPSHOT", "BID", 6_000_000-i, rng.randint(1, 100_000))
            emit("SNAPSHOT", "ASK", 6_000_100+i, rng.randint(1, 100_000))

    snapshot()
    i = 0
    while len(rows) < count:
        i += 1
        side = rng.choice(("BID", "ASK"))
        level = rng.randrange(depth)
        price = 6_000_000-level if side == "BID" else 6_000_100+level
        # Keep the best level on each side, but remove/re-add deeper levels.
        size = 0 if level and i % 7 == 0 else rng.randint(1, 100_000)
        if faulted and i % 997 == 0 and count-len(rows) >= 2*depth+5:
            emit("UPDATE", side, price, size, advance=2)  # sequence gap
            emit("UPDATE", side, price, size, advance=1)  # blocked until snapshot
            snapshot()
        elif faulted and i % 211 == 0:
            emit("UPDATE", side, price, size, advance=0)  # duplicate/stale sequence
        elif faulted and i % 137 == 0:
            emit("TIMER", delta=10_000_000_000)  # staleness threshold
        else:
            emit("UPDATE", side, price, size, advance=1)
    return rows


def write_workloads(output: Path, sizes=(10_000, 100_000), seed=42, workloads=("clean", "faulted")):
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    for count in sizes:
        for name, depth, faulted in (("clean", 16, False), ("faulted", 64, True)):
            if name not in workloads:
                continue
            path = output / f"{name}_{count}.json"
            path.write_text(json.dumps(generate(count, depth, faulted, seed),
                                       separators=(",", ":")) + "\n")
            paths.append(path)
    return paths


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--sizes", type=int, nargs="+", default=[10_000, 100_000])
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    for path in write_workloads(args.output, args.sizes, args.seed):
        print(path)
