import unittest,tempfile
from pathlib import Path
from warehouse.v3.test_pipeline import fixture
from warehouse.v3.pipeline import seal
from warehouse.v4.stream import rows,produce,MockChannel
from warehouse.v4.repair import incremental,investigate

class TestV4(unittest.TestCase):
    def setUp(self):
        self.old=fixture("damaged",1);self.new=fixture("repaired",2,self.old["run_id"])
        self.sid,self.data=rows(seal(self.old))
    def test_crash_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"mock.db";ch=MockChannel(p,self.sid,fail_after=16)
            with self.assertRaises(TimeoutError):produce(ch,self.data)
            ch.close()
            ch=MockChannel(p,self.sid)
            r=produce(ch,self.data)
            self.assertEqual(r["initial_offset"],16)
            self.assertTrue(ch.reconcile(self.data))
            self.assertEqual(produce(ch,self.data)["appended"],0)
            ch.close()
    def test_offset_not_proof(self):
        with tempfile.TemporaryDirectory() as d:
            ch=MockChannel(Path(d)/"mock.db",self.sid,drop_offset=12)
            self.assertEqual(produce(ch,self.data)["committed_offset"],105)
            self.assertFalse(ch.reconcile(self.data));ch.close()
    def test_source_identity(self):
        a,_=rows(seal(self.new));self.assertNotEqual(a,self.sid)
        bad=self.data.copy();bad[0]=dict(bad[0],SOURCE_OFFSET=2)
        with tempfile.TemporaryDirectory() as d:
            ch=MockChannel(Path(d)/"mock.db",self.sid)
            with self.assertRaises(ValueError):produce(ch,bad)
            ch.close()
    def test_incremental(self):
        result=incremental(self.old,self.new)
        self.assertEqual(result["windows"],self.new["windows"])
        self.assertEqual(len(result["reused"])+len(result["recalculated"]),99)
        self.assertEqual(len(result["withdrawn"]),0)
        self.assertGreater(len(result["reused"]),0)
    def test_grounding(self):
        r=investigate(self.old,"inc_0061")
        self.assertEqual(r["affected_window_count"],29)
        self.assertEqual(r["historical_recovery"],"NOT_ESTABLISHED_BY_SNAPSHOT")
        self.assertEqual(investigate(self.old,"fake")["status"],"INSUFFICIENT_EVIDENCE")
if __name__=="__main__":unittest.main()
