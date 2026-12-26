# MarketTrace v3 — verifiable repair ledger

Offline-first extension of v2 (published f63606d). The Rust/C++ replay engines and existing dashboard are unchanged. The new layer builds deterministic, content-addressed evidence bundles, stages them atomically, derives an append-only versioned warehouse and keeps the before/after repair plan queryable. No trading execution, streaming latency claim or fabricated recovered history.

## Run locally (Python standard library only)

From the repository root:

```sh
python -m unittest warehouse.v3.test_pipeline -v
python -m warehouse.v3.pipeline --out outputs/v3-demo
python -m warehouse.v3.pipeline --out outputs/v3-demo
```

Default uses committed synthetic fixture events and reference metrics, **not freshly executed Rust**. To consume actual verified engine records, build Rust and follow the v2 workflow `python scripts/replay_all.py --engine rust`, then `python -m warehouse.v3.pipeline --records runs --out outputs/v3-rust-demo`. The bundle validates IDs/order/time and recalculates all analytics; it trusts the supplied replay's book state and metrics and does not independently replay the book. Keep v2 parity verification mandatory.

Output: two complete NDJSON envelopes with canonical JSON body, SHA-256 of the serialized body, run identity, parent revision, calculation version, input/replay content hashes, original event/decision evidence, windows, incidents, and incident-to-window links; SQLite ledger; JSON repair plan.

Validated local fixture results:

| Metric | Damaged rev 1 | Repaired rev 2 |
|---|---:|---:|
| Delivered raw events / engine records | 104 | 105 |
| Delivered update windows | 98 | 99 |
| Valid windows | 59 | 79 |
| Incomplete windows | 39 | 20 |
| Incident-to-window links | 29 | 0 |

The repair plan contains 29 changed windows: 19 previously incomplete windows recover, one previously withheld delivery becomes a new window, and the remaining 9 have changed dependencies/valid-return counts. The net count of valid windows increases by 20 (79 minus 59): 19 existing windows recover plus the previously absent new valid window. The 29 lineage changes include 9 still-valid or still-incomplete windows whose evidence or return counts changed; they are not 29 recovered results. Both prior and new evidence remain inspectable. Startup incompleteness is not a fault incident. The scenario deliberately observes a fresh snapshot restoring only current book state; a separate historical repaired input supplies the missing event before recalculation.

## Snowflake deployment (optional, unexecuted)

`deploy.sql` and `load_and_review.sql` are an implementation draft grounded in Snowflake's documented COPY, streams, SQL scripting and triggered task APIs. **They have not been compiled or executed in Snowflake.** The previous v2 Snowflake parity evidence remains genuine but does not validate this upgrade.

- Choose a new dedicated disposable schema and existing isolated X-Small warehouse with auto-suspend; replace the task warehouse name `MT3_DEMO_WH`; run the deployment in a worksheet scoped to that schema. Never run against prior v2 tables.
- Upload only the two local NDJSON files to MT3_STAGE. Manually run `load_and_review.sql`. By default the triggered task stays suspended. Do not manually call the consumer while a task run is in progress.
- Compare 104/105 delivery counts, 98/99 windows, 59/79 valid, 39/20 incomplete, 29 incident links and 29 changed-window rows/19 recoveries against local. View validation columns must all be true and conflicts/rejects empty. Test duplicate copy using `FORCE=TRUE` and verify counts unchanged.
- Assess actual query costs and suspend warehouse, then only optionally resume the task after explicit approval/permissions. Disable the task before teardown. Do not delete any existing user assets.

The stream procedure transaction reads the same append-only CDC batch across rejection/merge, commits atomically, and deduplicates accepted envelopes by run+digest. Conflicting hashes for a run are preserved separately and the run is excluded from validated output. Local conflicts are rejected transactionally, rather than quarantined as in Snowflake. Parent-child views compare only consecutive same-instrument revisions with a present valid parent. Local validation recomputes derived fields; cloud validation checks digest and structure/counts but does not replay the order book. The staged bundle model is bounded batch (not for arbitrary unbounded real-time feeds).

## Next integrations (not yet implemented)

- [Snowpipe Streaming high-performance architecture](https://docs.snowflake.com/en/release-notes/2025/other/2025-09-23-snowpipe-streaming-high-performance-architecture) can replace staged batches with a Rust-core-backed client when live ingestion is justified. Offset tokens and source delivery IDs are separate; replay determinism remains an engine concern.
- [Streams and Tasks](https://docs.snowflake.com/en/user-guide/data-pipelines-intro) and [triggered tasks](https://docs.snowflake.com/en/user-guide/tasks-triggered) motivate the suspended consumer. Use resource and role controls before activation.
- Optional Cortex incident summaries should use only the stored evidence and never write recovery state; optional Enterprise DMFs can monitor duplicates/counts later. No AI-generated incident reports, serverless metering or cloud credits were used here.

## Attribution

MarketTrace v2 is Vishnu Sai Padyala's existing project; its DepGraph-inspired temporal dependencies carry forward unchanged. The architectural inspiration from [Deek0326/AWS-to-Snowflake-Data-Pipeline](https://github.com/Deek0326/AWS-to-Snowflake-Data-Pipeline) (staging, Snowpipe, Streams, Tasks, validation) is acknowledged, as is the user's SnowGuard AI reference for operational evidence and cost discipline. New code here is written independently; no external repository code is copied or claimed as Vishnu's.
