"""Incremental recalculation by exact rolling-window input fingerprints."""
import math
import statistics
from warehouse.v3.pipeline import SECOND,canon,sha,repair_plan

def inputs(bundle):
    s=[]
    for e in bundle["evidence"]:
        raw,r=e["event"],e["record"]
        if raw["message_kind"]!="UPDATE":continue
        mid=r["metrics"]["midpoint_half_ticks"] if r["decision"]["resulting_book_state"]=="VALID" else None
        s.append((raw["receive_time_ns"],raw["delivery_id"],mid))
    s.sort()
    return {item[1]:s[max(0,i-10):i+1] for i,item in enumerate(s)}

def recompute(chunk):
    returns=[math.log(b[2]/a[2]) for a,b in zip(chunk,chunk[1:]) if
             b[0]-a[0]==SECOND and a[2] is not None and b[2] is not None]
    valid=len(returns)==10
    return {"window_id":chunk[-1][1],"end_ns":chunk[-1][0],"start_ns":chunk[0][0],
            "delivery_ids":[x[1] for x in chunk],"valid_returns":len(returns),
            "status":"VALID" if valid else "INCOMPLETE","value":statistics.stdev(returns) if valid else None}

def incremental(old,new):
    # v3 validates that these are comparable sequential revisions.
    repair_plan(old,new)
    a,b=inputs(old),inputs(new)
    prior={w["window_id"]:w for w in old["windows"]}
    reused=[]; recalculated=[]; result=[]
    for key,chunk in b.items():
        if key in a and a[key]==chunk and key in prior:
            result.append(prior[key]); reused.append(key)
        else:
            result.append(recompute(chunk)); recalculated.append(key)
    return {"windows":result,"reused":reused,"recalculated":recalculated,
            "withdrawn":sorted(a.keys()-b.keys())}

def investigate(bundle,incident_id):
    candidates=[i for i in bundle["incidents"] if i["incident_id"]==incident_id]
    if len(candidates)!=1:
        return {"status":"INSUFFICIENT_EVIDENCE","run_id":bundle["run_id"],
                "reason":"Incident ID absent or ambiguous","source_ids":[]}
    inc=candidates[0]
    windows=[w["window_id"] for w in bundle["incident_windows"] if w["incident_id"]==incident_id]
    return {"status":"EVIDENCE_ONLY","run_id":bundle["run_id"],"incident_id":incident_id,
            "fault_code":inc["fault_code"],"start_ns":inc["start_ns"],
            "recovery_delivery":inc["recovery_delivery_id"],"recovery_ns":inc["recovery_ns"],
            "affected_window_count":len(windows),"affected_window_ids":windows,
            "historical_recovery":"NOT_ESTABLISHED_BY_SNAPSHOT",
            "source_ids":[incident_id]+([inc["recovery_delivery_id"]] if inc["recovery_delivery_id"] else [])+windows}
