"""Compare exported Snowflake windows against independently generated v3 reference bundles."""
import csv, json, math, sys
from pathlib import Path
from collections import Counter
from warehouse.v3.pipeline import check
def verify(bundle_dir, csv_path):
    expected={}
    for branch in ("damaged","repaired"):
        for line in (bundle_dir/f"{branch}.ndjson").read_text().splitlines():
            b=check(json.loads(line))
            expected.update({(b["run_id"],w["window_id"]):w for w in b["windows"]})
    seen=set()
    status=Counter()
    max_relative=0.0
    with csv_path.open(newline="") as f:
        for r in csv.DictReader(f):
            key=(r["RUN_ID"],r["WINDOW_ID"])
            assert key not in seen and key in expected, key
            seen.add(key); w=expected[key]
            assert (int(r["END_NS"]),int(r["START_NS"]),r["STATUS"],int(r["VALID_RETURNS"]),json.loads(r["DELIVERY_IDS"]))==(w["end_ns"],w["start_ns"],w["status"],w["valid_returns"],w["delivery_ids"]),key
            status[(key[0],r["STATUS"])]+=1
            if w["value"] is None:
                assert r["NUMERIC_VALUE"]=="",key
            else:
                v=float(r["NUMERIC_VALUE"])
                assert math.isclose(v,w["value"],rel_tol=1e-8,abs_tol=1e-25),key
                if w["value"]: max_relative=max(max_relative,abs(v-w["value"])/abs(w["value"]))
    assert seen==set(expected)
    return {"windows_matched":len(seen),"mismatches":0,"max_numeric_relative_error":max_relative,"status_counts":{f"{k[0]}:{k[1]}":v for k,v in sorted(status.items())}}
if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
