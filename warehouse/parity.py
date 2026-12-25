"""Export an independent local baseline or check a full Snowsight CSV."""

import argparse
import csv
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

from reference.models import EventEnvelope
from reference.oracle import ReferenceOracle

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "incident_damaged.json"
FIELDS = ("delivery_id", "ts_ns", "record_count", "valid_returns",
          "window_status", "rolling_volatility")
# Ratio/log implementations can differ by floating-point roundoff near 1.0.
ABS_TOL = 2e-16
REL_TOL = 1e-6


def baseline():
    """Replay from input with the Python oracle; do not use SQL or stored results."""
    oracle = ReferenceOracle()
    samples = []
    for raw in json.loads(FIXTURE.read_text(encoding="utf-8")):
        event = EventEnvelope.model_validate(raw)
        decision, metrics = oracle.apply(event)
        if event.message_kind == "UPDATE":
            mid = (metrics.midpoint_half_ticks
                   if decision.resulting_book_state == "VALID" else None)
            samples.append((event.receive_time_ns, event.delivery_id, mid))
    samples.sort()
    rows = {}
    for i, (ts, delivery_id, _) in enumerate(samples):
        window = samples[max(0, i - 10):i + 1]
        returns = [
            math.log(mid / prev_mid)
            for (prev_ts, _, prev_mid), (ts2, _, mid) in zip(window, window[1:])
            if ts2 - prev_ts == 1_000_000_000 and mid and prev_mid
            and mid > 0 and prev_mid > 0
        ]
        ready = len(returns) == 10
        rows[delivery_id] = dict(zip(FIELDS, (
            delivery_id, ts, 1, len(returns), "VALID" if ready else "INCOMPLETE",
            statistics.stdev(returns) if ready else None,
        )))
    return rows


def compare_csv(file, expected):
    reader = csv.DictReader(file)
    fields = [name.strip().lower() for name in (reader.fieldnames or [])]
    if len(set(fields)) != len(fields) or not set(FIELDS).issubset(fields):
        raise ValueError("CSV must contain unique headers including: " + ", ".join(FIELDS))
    reader.fieldnames = fields
    seen = set()
    errors = []
    for row in reader:
        if None in row or any(row[key] is None for key in FIELDS):
            errors.append(f"CSV line {reader.line_num}: malformed row")
            continue
        key = row["delivery_id"].strip()
        if key in seen:
            errors.append(f"{key}: duplicate delivery")
            continue
        seen.add(key)
        if key not in expected:
            errors.append(f"{key}: unexpected delivery")
            continue
        target = expected[key]
        for field in ("ts_ns", "record_count", "valid_returns"):
            try:
                actual = int(row[field])
            except ValueError:
                actual = None
            if actual != target[field]:
                errors.append(f"{key}: {field} expected {target[field]}, got {row[field]!r}")
        if row["window_status"].strip().upper() != target["window_status"]:
            errors.append(f"{key}: window status expected {target['window_status']}")
        observed = row["rolling_volatility"].strip()
        value = target["rolling_volatility"]
        if value is None:
            if observed.upper() not in ("", "NULL"):
                errors.append(f"{key}: incomplete window must have NULL volatility")
        else:
            try:
                actual = float(observed)
                matches = math.isfinite(actual) and actual >= 0 and math.isclose(
                    actual, value, abs_tol=ABS_TOL, rel_tol=REL_TOL
                )
            except ValueError:
                matches = False
            if not matches:
                errors.append(f"{key}: volatility expected {value:.17g}, got {observed!r}")
    errors.extend(f"{key}: missing delivery" for key in sorted(expected.keys() - seen))
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--export-baseline", type=Path)
    modes.add_argument("--compare", type=Path)
    args = parser.parse_args(argv)
    expected = baseline()
    try:
        if args.export_baseline:
            with args.export_baseline.open("x", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(expected.values())
            print(f"LOCAL ORACLE ONLY: wrote {len(expected)} windows to {args.export_baseline}")
            return 0
        with args.compare.open(encoding="utf-8-sig", newline="") as actual:
            errors = compare_csv(actual, expected)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        print(f"MISMATCH: {len(errors)} finding(s) across expected {len(expected)} windows", file=sys.stderr)
        return 1
    counts = Counter(row["window_status"] for row in expected.values())
    print(f"PASS: CSV matches local oracle for all {len(expected)} windows "
          f"({counts['VALID']} valid, {counts['INCOMPLETE']} incomplete).")
    print("CSV contents verified; this tool does not connect to Snowflake or verify export provenance.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
