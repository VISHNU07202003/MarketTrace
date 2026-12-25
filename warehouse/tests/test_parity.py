import csv
import io
import math

import pytest

from app.data import analytical_rows
from warehouse.parity import FIELDS, baseline, compare_csv, main


def export(rows, uppercase=False):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow([f.upper() if uppercase else f for f in FIELDS])
    writer.writerows([[r[f] for f in FIELDS] for r in rows])
    stream.seek(0)
    return stream


def test_all_windows_agree_with_sqlite_and_prior_spot_checks():
    expected = baseline()
    sqlite, *_ = analytical_rows("damaged")
    assert len(expected) == 98
    assert len([key for key in sqlite if key[0] == "ROLLING_VOLATILITY"]) == 98
    for delivery, row in expected.items():
        other = sqlite["ROLLING_VOLATILITY", delivery]
        assert row["window_status"] == other["status"]
        if row["rolling_volatility"] is None:
            assert other["numeric_value"] is None
        else:
            assert math.isclose(row["rolling_volatility"], other["numeric_value"], rel_tol=1e-12)
    for delivery, count in {"0059": 10, "0061": 9, "0081": 0, "0090": 9, "0091": 10}.items():
        assert expected[f"inc_{delivery}"]["valid_returns"] == count
    assert "inc_0060" not in expected


def test_accepts_uppercase_columns_and_unordered_rows():
    rows = baseline()
    unordered = list(reversed(list(rows.values())))
    assert compare_csv(export(unordered, uppercase=True), rows) == []


def test_flags_missing_duplicate_and_missing_engine_record():
    baseline_rows = baseline()
    actual = [dict(row) for row in baseline_rows.values()]
    actual[1]["record_count"] = 0
    actual[2] = actual[1]
    errors = compare_csv(export(actual), baseline_rows)
    assert len(errors) == 3
    assert any("record_count" in e for e in errors)
    assert any("duplicate" in e for e in errors)
    assert any("missing delivery" in e for e in errors)


@pytest.mark.parametrize("value", ["0", "nan", "inf", ""])
def test_rejects_wrong_or_nonfinite_valid_volatility(value):
    rows = baseline()
    actual = [dict(row) for row in rows.values()]
    next(row for row in actual if row["delivery_id"] == "inc_0059")["rolling_volatility"] = value
    assert compare_csv(export(actual), rows)[0].startswith("inc_0059: volatility expected")


def test_incomplete_value_and_malformed_headers_are_rejected():
    rows = baseline()
    actual = [dict(row) for row in rows.values()]
    actual[0]["rolling_volatility"] = 0
    assert "must have NULL" in compare_csv(export(actual), rows)[0]
    with pytest.raises(ValueError, match="unique headers"):
        compare_csv(io.StringIO("delivery_id,delivery_id\n"), rows)


def test_cli_export_compare_and_no_overwrite(tmp_path):
    path = tmp_path / "baseline.csv"
    assert main(["--export-baseline", str(path)]) == 0
    assert main(["--compare", str(path)]) == 0
    assert main(["--export-baseline", str(path)]) == 2
    path.write_text(path.read_text().replace("inc_0059,", "inc_WRONG,"))
    assert main(["--compare", str(path)]) == 1


def test_recorded_live_snowflake_export_matches_oracle():
    """The tracked artifact is a real Snowsight CSV, not a regenerated local export."""
    from pathlib import Path
    artifact = Path(__file__).resolve().parents[2] / "docs" / "snowflake-evidence" / "rolling-volatility-snowflake.csv"
    with artifact.open(encoding="utf-8-sig", newline="") as file:
        assert compare_csv(file, baseline()) == []
