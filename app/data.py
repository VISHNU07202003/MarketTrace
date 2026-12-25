"""Read one recorded synthetic branch and calculate local historical results."""
import json
import os
import tempfile
from pathlib import Path

from warehouse.local_warehouse import LocalWarehouse

ROOT = Path(__file__).resolve().parent.parent
BRANCHES = {"clean", "damaged", "repaired"}
ENGINE_LABELS = {"rust": "RUST ENGINE", "cpp": "C++ ENGINE", "reference": "PYTHON REFERENCE"}
METRICS = ("best_bid_ticks", "best_ask_ticks", "midpoint_ticks", "midpoint_half_ticks",
           "spread_ticks", "is_crossed", "is_empty")


def run_paths(branch, root=ROOT):
    if branch not in BRANCHES:
        raise ValueError(f"Unknown run branch: {branch}")
    return {
        "rust": root / f"runs/incident_{branch}_rust.json",
        "cpp": root / f"runs/incident_{branch}_engine.json",
        "reference": root / f"fixtures/expected_incident_{branch}_metrics.json",
    }


def verify_records(events, records, expected):
    """Verify identity, order, decisions and all deterministic quote fields."""
    if not (len(events) == len(records) == len(expected)):
        raise ValueError("Input and replay record counts differ")
    for ev, rec, exp in zip(events, records, expected):
        if ev["delivery_id"] != rec["delivery_id"] or rec["delivery_id"] != exp["delivery_id"]:
            raise ValueError("Event/replay delivery IDs differ")
        if not isinstance(rec["decision"].get("reason"), str) or not rec["decision"]["reason"].strip():
            raise ValueError(f"Missing decision explanation at {ev['delivery_id']}")
        for key in ("delivery_id", "code", "decision_time_ns", "resulting_book_state"):
            if rec["decision"][key] != exp["decision"][key]:
                raise ValueError(f"Reference decision mismatch at {ev['delivery_id']}: {key}")
        for key in METRICS:
            if key not in rec["metrics"] or key not in exp["metrics"] or rec["metrics"][key] != exp["metrics"][key]:
                raise ValueError(f"Reference metric mismatch at {ev['delivery_id']}: {key}")


def load_branch(branch: str, engine=None, *, root=ROOT):
    paths = run_paths(branch, root)
    engine = engine or os.getenv("MARKETTRACE_ENGINE", "auto").lower()
    if engine == "auto":
        # Prefer Rust only once all three branches have been generated, so
        # comparisons cannot accidentally combine two implementations.
        engine = next((e for e in ("rust", "cpp") if all(
            run_paths(b, root)[e].exists() for b in BRANCHES)), None)
        if engine is None:
            # Retain the earlier partial C++ demonstration, but label every branch.
            engine = "cpp" if paths["cpp"].exists() else "reference"
    if engine not in paths:
        raise ValueError("MARKETTRACE_ENGINE must be auto, rust, cpp, or reference")
    if not paths[engine].exists():
        raise ValueError(f"Missing {engine} records for {branch}; run scripts/replay_all.py first")
    events = json.loads((root / f"fixtures/incident_{branch}.json").read_text())
    records = json.loads(paths[engine].read_text())
    expected = json.loads(paths["reference"].read_text())
    verify_records(events, records, expected)
    return events, records, ENGINE_LABELS[engine]


def analytical_rows(branch: str, engine=None):
    events, records, source = load_branch(branch, engine)
    with tempfile.TemporaryDirectory() as tmp:
        deliveries = Path(tmp) / "deliveries.jsonl"
        decisions = Path(tmp) / "decisions.jsonl"
        replay = Path(tmp) / "records.json"
        deliveries.write_text("".join(json.dumps(ev) + "\n" for ev in events))
        decisions.write_text("".join(json.dumps(r["decision"]) + "\n" for r in records))
        replay.write_text(json.dumps(records))
        wh = LocalWarehouse()
        wh.load_evidence(str(deliveries), str(decisions))
        wh.populate_checkpoints_from_metrics(events[0]["run_id"], str(replay))
        wh.compute_analytical_results(events[0]["run_id"])
        rows = wh.conn.execute("""SELECT metric_name, status, numeric_value,
            window_start_ns, window_end_ns, evidence_deliveries
            FROM analytical_results WHERE run_id = ?""", (events[0]["run_id"],)).fetchall()
        wh.conn.close()
    return {(r["metric_name"], r["evidence_deliveries"].split(",")[-1]): dict(r) for r in rows}, source
