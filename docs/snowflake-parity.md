# MarketTrace: verify all 98 Snowflake windows

**December 25, 2026: PASS on a new account with Rust output.** See [live Snowflake evidence](snowflake-evidence/README.md) and its unmodified 98-row CSV.

For a new isolated demo, run [demo_setup.sql](../warehouse/demo_setup.sql), build the Rust release binary and generate `runs/incident_damaged_rust.json` using `python scripts/replay_all.py --engine rust`. Upload `fixtures/incident_damaged.json` and `runs/incident_damaged_rust.json` to the internal stage MT_STAGE using Snowsight, then run [demo_load_and_check.sql](../warehouse/demo_load_and_check.sql). Verify each table contains exactly 104 rows before calculating windows. These operations can consume credits; suspend the dedicated warehouse after verification.

## Historical November 21 spot checks

The November 21, 2026 manual Snowsight check used the synthetic damaged fixture. The user reported 104 input records in each table and five matching rolling-volatility spot checks. That is not a full parity result. The table below records those five reported checks, not a new Snowflake run.

| End delivery | Valid returns | Status | Reported volatility |
|---|---:|---|---:|
| inc_0059 | 10 | VALID | 2.099811076e-14 |
| inc_0061 | 9 | INCOMPLETE | NULL |
| inc_0081 | 0 | INCOMPLETE | NULL |
| inc_0090 | 9 | INCOMPLETE | NULL |
| inc_0091 | 10 | VALID | 2.102480894e-14 |

1. In the existing Snowsight worksheet, choose the demo warehouse. Run the single read-only SELECT in [warehouse/analytics.sql](../warehouse/analytics.sql). It targets the previously loaded MT_DEMO_DB.PUBLIC.RAW_EVENTS and ENGINE_RECORDS tables; adapt the table qualifiers if your demo is elsewhere. Do not run the old draft loader or teardown. The SELECT may wake the warehouse and use compute.
2. Download all result rows as CSV directly from Snowsight. Do not filter the rows or open and resave the CSV in a spreadsheet that may round nanosecond timestamps.
3. From the repo root, after installing the project, run:

   ```sh
   python -m warehouse.parity --compare /path/to/snowflake-results.csv
   ```

The checker independently replays the fixture with the Python reference and compares all 98 delivered UPDATE windows by ID, timestamp, engine record count, valid-return count, status, NULL handling, and numeric value on valid rows. It flags missing and duplicate rows. It does not expect a row for the withheld `inc_0060`. It compares numeric volatility with absolute tolerance 2e-16 and relative tolerance 1e-6; the absolute tolerance allows floating-point rounding near a midpoint ratio of 1 while catching a spurious zero at the observed scale.

Optional local-only CSV: `python -m warehouse.parity --export-baseline local-baseline.csv`. Never present a comparison against this local export as a Snowflake check. Retain the genuine export and verifier output as evidence (the December 25 export is already saved). No live exchange data or cloud credentials are needed by the checker.
