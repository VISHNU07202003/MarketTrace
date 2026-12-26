from scripts.verify_structural_holdouts import run

def test_independent_structural_holdouts():
    results = run()
    assert len(results)==3
    assert all(r["rolling_windows"]["VALID"] > 0 for r in results)
    assert all(r["rolling_windows"]["INCOMPLETE"] > 0 for r in results)
    assert {r["scenario"] for r in results} == {"burst","restart","cross"}
