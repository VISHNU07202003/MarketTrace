import copy
import json
import tempfile
import unittest
from pathlib import Path
from warehouse.v3.pipeline import ROOT,build,seal,check,Ledger,repair_plan

def fixture(branch,revision,parent=None):
    e=json.loads((ROOT/"fixtures"/f"incident_{branch}.json").read_text())
    r=json.loads((ROOT/"fixtures"/f"expected_incident_{branch}_metrics.json").read_text())
    return build(e,r,revision=revision,parent=parent)

class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.old=fixture("damaged",1)
        self.new=fixture("repaired",2,self.old["run_id"])
    def test_determinism_and_counts(self):
        self.assertEqual(seal(self.old),seal(fixture("damaged",1)))
        self.assertEqual((104,98),(self.old["evidence_count"],self.old["window_count"]))
        self.assertEqual((105,99),(self.new["evidence_count"],self.new["window_count"]))
        self.assertEqual(29,len(self.old["incident_windows"]))
        self.assertEqual(0,len(self.new["incident_windows"]))
    def test_selective_plan(self):
        plan=repair_plan(self.old,self.new)
        self.assertEqual(29,len(plan))
        self.assertEqual(19,sum(x["action"]=="RECOVERED" for x in plan))
        self.assertIn("inc_0060",[x["window_id"] for x in plan if x["action"]=="NEW_WINDOW"])
        self.assertNotIn("inc_0059",[x["window_id"] for x in plan])
        self.assertEqual(39,sum(w["status"]=="INCOMPLETE" for w in self.old["windows"]))
    def test_idempotence_and_parent(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/"test.db")
            with self.assertRaises(ValueError): l.ingest(seal(self.new))
            self.assertTrue(l.ingest(seal(self.old)))
            self.assertFalse(l.ingest(seal(self.old)))
            self.assertTrue(l.ingest(seal(self.new)))
            self.assertEqual(l.get(self.old["run_id"]),self.old)
            l.db.close()
    def test_tamper(self):
        b=copy.deepcopy(self.old)
        b["windows"][0]["status"]="VALID"
        with self.assertRaises(ValueError): check(seal(b))
        env=seal(self.old)
        env["sha256"]="bad"
        with self.assertRaises(ValueError): check(env)
    def test_conflict(self):
        l=Ledger(":memory:")
        l.ingest(seal(self.old))
        events=[copy.deepcopy(e["event"]) for e in self.old["evidence"]]
        records=[e["record"] for e in self.old["evidence"]]
        events[0]["payload_hash"]="conflicting"
        other=build(events,records,revision=1)
        with self.assertRaises(ValueError): l.ingest(seal(other))
        self.assertEqual(l.get(self.old["run_id"]), self.old)
        l.db.close()
if __name__=="__main__":
    unittest.main()
