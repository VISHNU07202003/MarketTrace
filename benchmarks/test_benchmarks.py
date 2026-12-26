import json
import tempfile
import unittest
from pathlib import Path
from workloads import generate, write_workloads
from compare import checkpoints, percentile, summarize


class BenchmarkTests(unittest.TestCase):
    def test_deterministic_workloads(self):
        clean = generate(2000, 16, False)
        fault = generate(2000, 64, True)
        self.assertEqual(clean, generate(2000, 16, False))
        self.assertEqual(len(clean), len(fault))
        self.assertEqual(len({e["delivery_id"] for e in fault}), 2000)
        self.assertEqual(sum(e["message_kind"] == "TIMER" for e in clean), 0)
        self.assertGreater(sum(e["message_kind"] == "TIMER" for e in fault), 0)
        self.assertGreater(sum(e["message_kind"] == "SNAPSHOT" for e in fault), 129)

    def test_workload_filter(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = write_workloads(Path(temp), [2000], 42, ["faulted"])
            self.assertEqual([p.name for p in paths], ["faulted_2000.json"])

    def test_summary(self):
        self.assertEqual(percentile([1, 2, 3, 4], .95), 4)
        s = summarize([(1., 100, 5), (2., None, 5)], 10)
        self.assertEqual(s["p50_wall_seconds"], 1.5)
        self.assertEqual(s["p99_wall_seconds"], 2.0)
        self.assertIsNotNone(s["tail_sample_warning"])
        self.assertEqual(s["median_deliveries_per_second"], 7.5)
        self.assertEqual(s["median_peak_rss_kib"], 100)

    def test_reason_only_semantic_parity(self):
        row = generate(14, 4, False)[0]
        r = {"delivery_id": row["delivery_id"],
             "decision": {"delivery_id": row["delivery_id"], "code": "ACCEPTED",
                          "decision_time_ns": row["receive_time_ns"], "reason": "first",
                          "resulting_book_state": "INCOMPLETE"},
             "metrics": {k: None for k in ("best_bid_ticks", "best_ask_ticks",
                         "midpoint_ticks", "midpoint_half_ticks", "spread_ticks")}}
        r["metrics"].update(is_crossed=False, is_empty=True)
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "output.json"
            p.write_text(json.dumps([r]))
            before = checkpoints(p, [row])
            r["decision"]["reason"] = "different wording"
            p.write_text(json.dumps([r]))
            self.assertEqual(before, checkpoints(p, [row]))
            r["metrics"]["is_empty"] = False
            p.write_text(json.dumps([r]))
            self.assertNotEqual(before, checkpoints(p, [row]))
            r["decision"]["reason"] = ""
            p.write_text(json.dumps([r]))
            with self.assertRaises(AssertionError):
                checkpoints(p, [row])

    def test_reject_empty_or_wrong_output(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "output.json"
            p.write_text(json.dumps([]))
            with self.assertRaises(AssertionError):
                checkpoints(p, generate(14, 4, False))


if __name__ == "__main__":
    unittest.main()
