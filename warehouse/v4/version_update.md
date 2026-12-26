# MarketTrace v4 candidate — verification and release plan

Independent extension of v3; prior v2 Rust/C++ engines, data and Snowflake evidence preserved.

| Feature | Evidence now | Cloud promotion gate |
|---|---|---|
| Ordered ingestion | Persistent SQLite fake channel; interrupted acknowledgement recovery; no duplicate retry; injected missing committed row detected | Install and authenticate Snowflake SDK in supported account; stream both branches, exact row/hash reconciliation; review permissions and credits |
| Incremental repair | 69 cached windows reused, 30 recalculated; exact parity all 99; no withdrawn windows | Compare cloud output against local bundle; no claim of in-warehouse incremental execution |
| Grounded incident investigation | Known incident returns evidence IDs and 29 affected windows; unknown incident refuses; snapshot cannot heal history | Execute read-only evidence view; optional Cortex response schema and manual ID verification |
| Native dashboard | Streamlit source compiled as Python only | Deploy in isolated schema, verify rendered data with no write privileges |
| Cost visibility | Tag-based query timing, bytes scanned and attributed credit SQL; no observed credits | Verify query history and attribution after latency; compare warehouse/streaming/AI cost separately |

The 30 recomputations use exact sample-input changes (including a comparison where the final window result does not change). This differs from v3's 29 visible result/evidence changes; 19 existing valid recoveries plus one new delivery yield +20 valid windows. Do not equate reused/recomputed counts with Snowflake compute savings.

## Offline CLI

From repository root:
```bash
python -m unittest warehouse.v3.test_pipeline warehouse.v4.test_v4 -v
python -m warehouse.v3.pipeline --out /tmp/mt4-bundles
python -m warehouse.v4.stream /tmp/mt4-bundles/damaged.ndjson --mock-db /tmp/mt4-channel.sqlite
python -m warehouse.v4.stream /tmp/mt4-bundles/damaged.ndjson --mock-db /tmp/mt4-channel.sqlite
```

For the damaged fixture: 104 event/decision records plus one manifest = 105 source offsets. Repeated invocation sends zero new rows. The mock is deliberately not a real SDK and cannot demonstrate network reliability, latency, or throughput. The real adapter is isolated behind `--live`. Stable channel name derives from the sealed source; never share it among concurrent writers. The input file remains the immutable recovery source. Offset acknowledgements under ON_ERROR=CONTINUE may hide rejected rows; reconciliation is required. If reconciliation detects missing/conflicting rows, stop and investigate rather than resetting a channel offset.

## Cloud validation checklist (remaining and reproducibility steps)

1. In a **new dedicated schema** with existing X-Small warehouse and auto-suspend, deploy v3 tables/views and optional suspended task first, then `deploy.sql` here. Review current availability for the account region/cloud and SDK version; the [September 2025 GA release](https://docs.snowflake.com/en/release-notes/2025/other/2025-09-23-snowpipe-streaming-high-performance-architecture) initially covered AWS, not a promise for all other accounts.
2. Install the currently supported `snowpipe-streaming` Python SDK (verify package and platform via the [official named-channel tutorial](https://docs.snowflake.com/en/user-guide/snowpipe-streaming/snowpipe-streaming-high-performance-getting-started)). Use a least-privilege role with streaming permissions; configure the SDK profile outside this repository, never include credentials in deliverables.
3. Run `python -m warehouse.v4.stream /tmp/mt4-bundles/damaged.ndjson --live --database <DB> --schema <SCHEMA> --profile <PROFILE_PATH>` only following user's explicit cloud authorization and cost check. Repeat for repaired fixture (106 rows including manifest). SDK calls follow [Python API 1.9.0](https://docs.snowflake.com/en/user-guide/snowpipe-streaming-sdk-python/reference/1.9.0/api/snowflake/ingest/streaming/index) and [exactly-once named channels](https://docs.snowflake.com/en/user-guide/snowpipe-streaming/snowpipe-streaming-channels). Verify 104/105 deliveries and 105/106 total offset rows, no mismatched hashes, no gaps, no duplicates. A manifest is a bounded synthetic replay payload, not an unbounded production stream. Verified payload promotion into v3 is intentionally manual (use v3 staged load).
4. Run the v3 manual loading steps as documented, then `investigation.sql`. Confirm 29 affected-window IDs and correct incident/recovery IDs. Optional Cortex calls are advisory only; [structured outputs](https://docs.snowflake.com/en/sql-reference/functions/ai_complete-structured-outputs) constrain format but guarantee neither accuracy nor evidence grounding. Do not display generated output unless its IDs are verified against the returned evidence; no model invocation made.
5. Upload `streamlit_app.py` to a dedicated app stage, add Streamlit and Snowpark dependencies, create a warehouse-runtime Streamlit app using current [CREATE STREAMLIT](https://docs.snowflake.com/en/sql-reference/sql/create-streamlit) syntax and explicit warehouse runtime to avoid default container runtime. Run read-only with only access to these views. Code is included, not a deployed app.
6. Optional `cost.sql` requires ACCOUNT_USAGE access. Query tags and actual query IDs are evidence, not estimates. [Query Attribution History](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history) has up to 8 hours latency, excludes idle warehouse costs and some short queries; no credit value should be shown for unavailable rows. Review streaming and Cortex charges separately using their respective account usage histories.

Subsequent live staged validation completed on December 26; see root version_update.md and docs/v4-evidence/live_snowflake/. Real SDK calls, Cortex, native Streamlit, and measured cloud cost/performance remain unverified. No prior project assets were overwritten and no repository was pushed.
