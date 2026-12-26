"""Gate hand-authored structural holdouts against oracle, CLI engines and SQLite."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.data import verify_records
from reference.models import EventEnvelope
from reference.oracle import ReferenceOracle
from reference.structural_holdout import scenarios, ROOT as FIXTURE_DIR
from warehouse.local_warehouse import LocalWarehouse


def verify_warehouse(events, records, expected):
    """Compare all SQL results with calculations from authored expectations."""
    wanted = {}
    updates = []
    for ev, r in zip(events, expected):
        key, ts = ev["delivery_id"], ev["receive_time_ns"]
        state, metrics = r["decision"]["resulting_book_state"], r["metrics"]
        mid = metrics["midpoint_half_ticks"]
        wanted["MIDPOINT", key] = (state, mid/2 if mid is not None else None, ts, ts, key)
        wanted["SPREAD", key] = (state, metrics["spread_ticks"], ts, ts, key)
        if ev["message_kind"] == "UPDATE":
            updates.append((ts, key, mid))
    for i, (ts, key, _) in enumerate(updates):
        win = updates[max(0,i-10):i+1]
        ready = len(win)==11 and all(mid is not None for _, _, mid in win) and all(
            b[0]-a[0]==1_000_000_000 for a,b in zip(win,win[1:]))
        vol = statistics.stdev([math.log(b[2]/a[2]) for a,b in zip(win,win[1:])]) if ready else None
        wanted["ROLLING_VOLATILITY", key] = ("VALID" if ready else "INCOMPLETE",
                    vol, win[0][0], ts, ",".join(x[1] for x in win))
    wh = LocalWarehouse()
    try:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name, data in (("events",events),("decisions",[r["decision"] for r in records])):
                (p/name).write_text("".join(json.dumps(r)+"\n" for r in data))
            (p/"records").write_text(json.dumps(records))
            counts = wh.load_evidence(str(p/"events"), str(p/"decisions"))
            assert counts == {"deliveries":len(events),"decisions":len(events)}
            run = events[0]["run_id"]
            assert wh.populate_checkpoints_from_metrics(run, str(p/"records")) == len(events)
            assert wh.compute_analytical_results(run) == len(wanted)
        found = {}
        for row in wh.conn.execute("SELECT * FROM analytical_results"):
            key = row["metric_name"], row["evidence_deliveries"].split(",")[-1]
            assert key not in found
            found[key] = (row["status"],row["numeric_value"],row["window_start_ns"],
                         row["window_end_ns"],row["evidence_deliveries"])
        assert found.keys() == wanted.keys()
        for key, exp in wanted.items():
            obs = found[key]
            assert obs[0]==exp[0] and obs[2:]==exp[2:], (key,obs,exp)
            assert ((obs[1] is None) if exp[1] is None else
                    obs[1] is not None and math.isclose(obs[1],exp[1],rel_tol=1e-8,abs_tol=1e-15)), (key,obs,exp)
        return len(found), Counter(v[0] for k,v in found.items() if k[0]=="ROLLING_VOLATILITY")
    finally:
        wh.conn.close()


def run(cpp=None, rust=None):
    results = []
    for sc in scenarios():
        path = FIXTURE_DIR/f"{sc.name}_events.json"
        events = json.loads(path.read_text())
        expected = json.loads((FIXTURE_DIR/f"{sc.name}_expected.json").read_text())
        assert events == sc.rows and expected == sc.expected, "frozen holdout changed"
        oracle = ReferenceOracle()
        records = []
        for ev in events:
            d,m = oracle.apply(EventEnvelope.model_validate(ev))
            records.append(dict(delivery_id=ev["delivery_id"], decision=d.model_dump(),metrics=m.model_dump()))
        verify_records(events, records, expected)
        n, windows = verify_warehouse(events, records, expected)
        checked = ["Python","SQLite(Python)"]
        with tempfile.TemporaryDirectory() as work:
            for label, binary in (("C++",cpp),("Rust",rust)):
                if binary is not None:
                    target = Path(work)/"records.json"
                    subprocess.run([str(Path(binary).resolve()),str(path),"--output",str(target)],check=True,stdout=subprocess.DEVNULL)
                    actual = json.loads(target.read_text())
                    verify_records(events, actual, expected)
                    assert verify_warehouse(events, actual, expected) == (n,windows)
                    checked.extend([label,f"SQLite({label})"])
        results.append(dict(scenario=sc.name, deliveries=len(events), analytics_rows=n,
            rolling_windows=dict(windows), decisions=dict(Counter(r["decision"]["code"] for r in expected)),
            verified=checked))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpp",type=Path)
    p.add_argument("--rust",type=Path)
    p.add_argument("--require-both",action="store_true")
    a=p.parse_args()
    if a.require_both and not (a.cpp and a.rust):
        p.error("--require-both needs --cpp and --rust")
    print(json.dumps(run(a.cpp,a.rust), indent=2))

if __name__=="__main__":
    main()
