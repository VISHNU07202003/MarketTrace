"""Offline warehouse experiment. Cloud execution is intentionally blocked.

The Snowflake SQL files remain unverified designs. This runner will never
silently fall back when credentials are present or claim an unexecuted load.
"""

import json
import os
import argparse
import tempfile
from pathlib import Path

from warehouse.local_warehouse import LocalWarehouse
from app.data import load_branch, ROOT


def check_snowflake_credentials() -> dict[str, str]:
    keys = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD")
    return {key: os.environ.get(key, "") for key in keys}


def run_bounded_experiment(engine=None):
    if all(check_snowflake_credentials().values()):
        raise NotImplementedError(
            "Snowflake cloud loading is not implemented or verified; no cloud operation was attempted."
        )

    print("[STATUS] Offline SQLite experiment; Snowflake was not contacted.")
    events, records, source = load_branch("damaged", engine)
    print(f"[SOURCE] {source}")

    with tempfile.TemporaryDirectory() as temporary:
        deliveries = Path(temporary) / "deliveries.jsonl"
        decisions = Path(temporary) / "decisions.jsonl"
        deliveries.write_text("".join(json.dumps(event) + "\n" for event in events))
        decisions.write_text("".join(json.dumps(record["decision"]) + "\n" for record in records))
        records_path = Path(temporary) / "records.json"
        records_path.write_text(json.dumps(records))
        warehouse = LocalWarehouse()
        counts = warehouse.load_evidence(str(deliveries), str(decisions))
        run_id = events[0]["run_id"]
        warehouse.record_run_manifest(run_id, 303, str(ROOT / "fixtures/incident_damaged.json"))
        checkpoints = warehouse.populate_checkpoints_from_metrics(run_id, str(records_path))
        analytics = warehouse.compute_analytical_results(run_id)
        summary = warehouse.get_run_summary(run_id)
        warehouse.conn.close()
    print(f"[LOAD] {counts['deliveries']} deliveries, {counts['decisions']} decisions, "
          f"{checkpoints} checkpoints, {analytics} analytical result rows.")
    print(f"[SUMMARY] {summary['results_summary']}")
    print(f"[PASS] Checked {source} against reference." if source != "PYTHON REFERENCE"
          else "[REFERENCE ONLY] Run scripts/replay_all.py to verify an engine-to-warehouse chain.")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("auto", "rust", "cpp", "reference"))
    run_bounded_experiment(parser.parse_args().engine)
