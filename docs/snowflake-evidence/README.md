# Live Snowflake demo evidence (2026-12-25)

The Rust v2 output was loaded from scratch into a separate Snowflake demo database using Snowsight. This is a controlled synthetic incident, not a live exchange or automatic cloud-replay service.

- Warehouse: MT_DEMO_WH (X-Small, 60-second auto-suspend, auto-resume, 120-second statement timeout).
- Database: MT_DEMO_DB.PUBLIC; internal stage MT_STAGE.
- Uploaded files: `fixtures/incident_damaged.json` (104 deliveries) and `runs/incident_damaged_rust.json` (104 Rust replay records).
- Input SHA-256: `c1ae7e9b8b42aa9d7992bbfb1a4dc41d5d884829fe5941c693a4c1d68f20051f`
- Rust output SHA-256: `410a7d1fb473aa7703d45b8276a79d4c9ea16ae842743385c133a486dfcd9f16`
- Live COPY + count verification: **104 rows in RAW_EVENTS and 104 rows in ENGINE_RECORDS**.
- Live incident check: `inc_0061` REJECTED_OUT_OF_SEQUENCE / INCOMPLETE; `inc_resync_reset` ACCEPTED / INCOMPLETE; `inc_resync_bid` ACCEPTED / INCOMPLETE; `inc_resync_ask` ACCEPTED / VALID.
- Live SQL calculation at 12:40:01 p.m. ET: 98 rolling-volatility rows; Snowsight reported 526 ms query duration (one run, not a performance benchmark).
- Dedicated warehouse explicitly suspended after the test; verified in Snowsight.

The [unchanged Snowsight CSV export](rolling-volatility-snowflake.csv) contains all 98 windows. SHA-256: `5f959d6fdea7568f8b356555e6b59fed298013cb9f7eeacb0420fd76e7cf8c45`. The independent Python oracle checker returned:

```
PASS: CSV matches local oracle for all 98 windows (59 valid, 39 incomplete).
CSV contents verified; this tool does not connect to Snowflake or verify export provenance.
```

The export was retrieved directly from the live Snowsight results in this session. The Python verifier checks each row's exact delivery identifier, nanosecond timestamp, record count, valid-return count, status and null handling, and compares valid-window volatility with the specified numerical tolerances. It does not prove all possible input distributions or production scale.

Reproduce locally: `python -m warehouse.parity --compare docs/snowflake-evidence/rolling-volatility-snowflake.csv`. The calculator query is `warehouse/analytics.sql`; the manual setup and COPY scripts are `warehouse/demo_setup.sql` and `warehouse/demo_load_and_check.sql`.
