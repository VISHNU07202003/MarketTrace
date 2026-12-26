"""Offline, deterministic evidence bundles; no network or credentials."""
import argparse
import hashlib
import json
import math
import sqlite3
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECOND = 1_000_000_000
VERSION = "volatility-10-v1"

def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def build(events, records, *, revision, parent=None):
    if not events or len(events) != len(records) or revision < 1:
        raise ValueError("missing or mismatched evidence")
    if (revision == 1) != (parent is None):
        raise ValueError("revision and parent must agree")
    run = events[0]["run_id"]
    ids = set()
    samples, evidence, incidents = [], [], []
    open_incident = None
    for raw, record in zip(events, records):
        eid, t = raw["delivery_id"], raw["receive_time_ns"]
        decision, metrics = record["decision"], record["metrics"]
        if (raw["run_id"] != run or raw["instrument"] != events[0]["instrument"] or
            eid in ids or eid != record["delivery_id"] or eid != decision["delivery_id"] or
            type(t) is not int or type(decision["decision_time_ns"]) is not int or
            t != decision["decision_time_ns"]):
            raise ValueError(f"invalid or duplicate delivery: {eid}")
        ids.add(eid)
        state = decision["resulting_book_state"]
        mid = metrics["midpoint_half_ticks"]
        if state == "VALID" and (type(mid) is not int or mid <= 0):
            raise ValueError("valid book without positive integer midpoint")
        evidence.append({"delivery_id": eid, "event": raw, "record": record})
        if decision["code"] != "ACCEPTED" and state != "VALID" and open_incident is None:
            open_incident = {"incident_id": eid, "fault_code": decision["code"],
                             "start_ns": t, "recovery_ns": None, "recovery_delivery_id": None}
            incidents.append(open_incident)
        if open_incident is not None and raw["message_kind"] == "SNAPSHOT" and state == "VALID" and decision["code"] == "ACCEPTED":
            open_incident["recovery_ns"] = t
            open_incident["recovery_delivery_id"] = eid
            open_incident = None
        if raw["message_kind"] == "UPDATE":
            samples.append((t, eid, mid if state == "VALID" else None))
    samples.sort()
    windows = []
    for i, (t, eid, _) in enumerate(samples):
        chunk = samples[max(0, i - 10):i + 1]
        returns = [math.log(b[2]/a[2]) for a,b in zip(chunk,chunk[1:])
                   if b[0]-a[0]==SECOND and a[2] is not None and b[2] is not None]
        windows.append({"window_id": eid, "end_ns": t, "start_ns": chunk[0][0],
                        "delivery_ids": [x[1] for x in chunk],
                        "valid_returns": len(returns), "status": "VALID" if len(returns)==10 else "INCOMPLETE",
                        "value": statistics.stdev(returns) if len(returns)==10 else None})
    links = [{"incident_id": inc["incident_id"],"window_id": w["window_id"]}
             for inc in incidents for w in windows
             if w["status"]=="INCOMPLETE" and w["end_ns"]>=inc["start_ns"] and
             (inc["recovery_ns"] is None or w["start_ns"] < inc["recovery_ns"])]
    return {"run_id":run,"revision":revision,"parent_run_id":parent,"calculation_version":VERSION,
            "instrument":events[0]["instrument"],"input_sha256":sha(canon(events)),
            "replay_sha256":sha(canon(records)),"evidence_count":len(evidence),
            "window_count":len(windows),"evidence":evidence,"windows":windows,"incidents":incidents,"incident_windows":links}

def seal(bundle):
    body = canon(bundle)
    return {"run_id":bundle["run_id"],"sha256":sha(body),"body":body}

def check(envelope):
    body = envelope["body"]
    b = json.loads(body)
    if sha(body) != envelope["sha256"] or b["run_id"] != envelope["run_id"]:
        raise ValueError("digest or run ID mismatch")
    expected = build([e["event"] for e in b["evidence"]],[e["record"] for e in b["evidence"]],
                     revision=b["revision"],parent=b["parent_run_id"])
    if canon(expected) != body:
        raise ValueError("derived lineage or evidence mismatch")
    return b

class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, digest TEXT NOT NULL, body TEXT NOT NULL, parent TEXT REFERENCES runs(run_id))")
    def ingest(self, envelope):
        b=check(envelope)
        with self.db:
            old=self.db.execute("SELECT digest FROM runs WHERE run_id=?",(b["run_id"],)).fetchone()
            if old:
                if old[0]!=envelope["sha256"]: raise ValueError("immutable run conflict")
                return False
            if b["parent_run_id"] is not None:
                p=self.get(b["parent_run_id"])
                if p["revision"]+1 != b["revision"] or p["instrument"]!=b["instrument"]:
                    raise ValueError("invalid revision parent")
            self.db.execute("INSERT INTO runs VALUES(?,?,?,?)",(b["run_id"],envelope["sha256"],envelope["body"],b["parent_run_id"]))
        return True
    def get(self, key):
        row=self.db.execute("SELECT body FROM runs WHERE run_id=?",(key,)).fetchone()
        if not row: raise ValueError("missing parent "+key)
        return json.loads(row[0])

def repair_plan(old,new):
    if new["parent_run_id"]!=old["run_id"] or new["revision"]!=old["revision"]+1 or new["instrument"]!=old["instrument"]:
        raise ValueError("not consecutive comparable revisions")
    a={w["window_id"]:w for w in old["windows"]}
    b={w["window_id"]:w for w in new["windows"]}
    steps=[]
    for key in sorted(a.keys()|b.keys(),key=lambda k:((b.get(k) or a[k])["end_ns"],k)):
        x,y=a.get(key),b.get(key)
        if x==y: continue
        action=("NEW_WINDOW" if x is None else "WITHDRAW_WINDOW" if y is None else
                "RECOVERED" if x["status"]!="VALID" and y["status"]=="VALID" else
                "INVALIDATED" if y["status"]!="VALID" and x["status"]=="VALID" else
                "EVIDENCE_CHANGED")
        steps.append({"window_id":key,"action":action,"before":x,"after":y})
    return steps

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--records",type=Path,help="Directory containing incident_damaged_rust.json and incident_repaired_rust.json; default uses committed reference fixture metrics")
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    ledger=Ledger(args.out/"ledger.sqlite")
    bundles=[]
    parent=None
    for n, branch in enumerate(("damaged","repaired"),1):
        events=json.loads((ROOT/"fixtures"/f"incident_{branch}.json").read_text())
        path=args.records/f"incident_{branch}_rust.json" if args.records else ROOT/"fixtures"/f"expected_incident_{branch}_metrics.json"
        records=json.loads(path.read_text())
        b=build(events,records,revision=n,parent=parent)
        envelope=seal(b)
        inserted=ledger.ingest(envelope)
        assert not ledger.ingest(envelope)
        bundles.append(b)
        (args.out/f"{branch}.ndjson").write_text(canon(envelope)+"\n")
        parent=b["run_id"]
        print(branch,"inserted" if inserted else "already loaded",b["evidence_count"],b["window_count"],len(b["incident_windows"]))
    plan=repair_plan(*bundles)
    (args.out/"repair_plan.json").write_text(json.dumps(plan,indent=2)+"\n")
    print("changed windows",len(plan),"recovered",sum(s["action"]=="RECOVERED" for s in plan))

if __name__=="__main__":
    main()
