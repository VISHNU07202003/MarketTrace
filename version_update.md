# MarketTrace — Snowflake-native upgrade plan
**Owner:** Vishnu Sai Padyala  
**Handoff to:** Antigravity / local checkout  
**Date:** 2026-12-26  
**Target:** MarketTrace v4 candidate, building on v3 repair ledger

## Executed upgrade — December 26, 2026

**Status:** source implemented, local v3/v4 tests 10/10; live Snowflake staged-data validation PASS. The isolated `MT4_DEMO_DB.PORTFOLIO` schema and X-Small `MT4_DEMO_WH` were created, 34 SQL statements applied, and the warehouse was explicitly suspended. The task was created suspended and never resumed. Original v2 objects were preserved.

| Gate | Observed result |
|---|---|
| Staged ledger | 2 valid runs, 0 rejects or conflicts in these fixtures |
| Offset/hash reconciliation | 211 rows (209 deliveries + 2 manifests), 2 verified streams, 0 mismatches |
| Historical correction | 29 changed windows; 19 existing recovered, 1 newly added; 9 other evidence changes |
| Duplicate replay | Forced staged re-copy + consume left 197 unique windows |
| Warehouse-to-local reference | 197/197 windows matched IDs, timestamps, status, valid returns, exact lineage, NULL and numeric tolerance |
| Local selective recomputation | 69 reused, 30 recalculated, exact parity with 99 full-reference repaired windows |
| Evidence lookup | 29 affected windows, local unknown-ID refusal |
| Still NOT RUN | Real Snowpipe Streaming SDK, scheduled task execution, native Streamlit, Cortex inference, cloud incremental performance/credit evaluation |

CSV exports and exact executed SQL are in `docs/v4-evidence/live_snowflake/`; `live_verification.json` records evidence hashes. The streaming rows were generated locally and loaded via staged COPY, not Snowpipe Streaming. Numeric CSV relative error max 2.34e-10, within 1e-8 tolerance. The cloud ledger stores validated sealed analytical evidence; this is not proof of in-warehouse independent analytics recomputation.

### Antigravity instructions (start here)
1. Inspect the current checkout and branch; save uncommitted user changes. The full source is `MarketTrace-v4-verified.zip`. The patch `MarketTrace-v4-upgrade.patch` is tested against the supplied v2 archive. On v3 or a diverged checkout, review differences and merge the v4-specific files; never force apply or overwrite unrelated work.
2. From the v2 repo root in a new branch, use `git apply --check <path-to-patch>` then `git apply <path-to-patch>` only if the check passes. Do not apply both ZIP and patch. Preserve .git, credentials and all existing local changes.
3. Run `python -m unittest warehouse.v3.test_pipeline warehouse.v4.test_v4 -v`, then `python -m warehouse.v3.pipeline --out outputs/v4-demo` and `python -m warehouse.v4.verify_export outputs/v4-demo docs/v4-evidence/live_snowflake/window_replay.csv`. Also rerun existing Python, C++, Rust, React and CI gates on the local machine.
4. Review README and CHANGELOG; do not redeploy to Snowflake unless needed. Run remaining optional cloud steps only in an isolated schema with bounded credits and explicit user approval. Do not claim SDK/Cortex/Streamlit is live until actually verified. Review diff with Vishnu before a push.

## 0. Objective

Turn MarketTrace from an offline deterministic market-data replay application with independently verified Snowflake calculations into a reproducible, Snowflake-native reliability and investigation prototype. The key question remains: when market data is missing or out of sequence, which historical analytics are still trustworthy, which change, and what evidence justifies a correction?

The project is a synthetic incident study, not a trading platform, actual exchange feed, or production HFT system. Do not claim production-scale throughput, automatic correction, or model accuracy that was not measured.

## 1. Existing repository and preservation rules

- GitHub: https://github.com/VISHNU07202003/MarketTrace
- Windows checkout previously used: `V:\MASTER'S\MarketTrace_Antigravity_Prompt`. Verify the current repository, branch and working tree; do not assume the path.
- Published v2 main commit was `f63606d399f563cb027aaa2d2a915b66ab248401`. Preserve original C++20 engine, Rust engine, Tokio/Tonic bidirectional gRPC service, React dashboard, fixtures, tests, benchmarks and actual Snowflake parity CSV.
- The v3 source ZIP was provided separately as `MarketTrace-v3-final.zip`. It adds `warehouse/v3/` and `docs/v3-evidence/`. Never replace the existing .git directory, overwrite unrelated uncommitted changes, or destroy Snowflake v2 objects.
- Work in a separate branch (e.g. `feature/snowflake-native-v4`). Inspect with `git status -sb`, diff additions and check paths. Stage selectively. Do not force-push, change remote configuration, commit credentials or push to main until the user approves the tested diff.
- Sister's public reference repositories: [AWS-to-Snowflake Data Pipeline](https://github.com/Deek0326/AWS-to-Snowflake-Data-Pipeline), [SnowGuard AI](https://github.com/Deek0326/SnowGuard-AI-Dashboard). Vishnu says she authorizes reuse. Credit inspiration and retain applicable license notices; implement our own domain-specific logic.

## 2. What is verified today

| Component | Evidence |
|---|---|
| v2 replay | Rust, C++20 and Python canonical fixture parity (774 records across 7 fixtures); v2 CI passed. |
| v2 Snowflake | Actual Snowsight data import: 104 raw and 104 replay records, 98/98 analytical windows matched Python (59 valid, 39 incomplete). Original CSV in `docs/snowflake-evidence/`. |
| v3 local | `warehouse/v3/pipeline.py` builds immutable content-addressed NDJSON envelopes and an SQLite revision ledger; five new tests pass. Default uses committed reference metrics; use regenerated Rust outputs for provenance. |
| v3 local repair | Damaged branch: 104 deliveries, 98 windows, 59 valid, 39 incomplete. Repaired branch: 105 deliveries, 99 windows, 79 valid, 20 incomplete. Exactly 19 existing windows recovered, 1 new window, 9 additional evidence/count changes (29 changed, NOT 29 recovered). Repeated ingestion idempotent. |
| v3/v4 cloud | Live isolated SQL deployment and staged fixture validation completed; see executed upgrade summary above. |

## 3. Target architecture

```
Synthetic deterministic event producer
  -> Rust / gRPC replay service (preserve nanosecond timestamps & integer metrics)
  -> resumable ingestion adapter, per-channel source offset + content identity
  -> Snowflake isolated landing table via Snowpipe Streaming OR staged NDJSON fallback
  -> dedupe / quarantine / parent-revision validation
  -> immutable run + raw event + replay decision + rolling-window evidence
  -> Streams / Tasks (explicitly triggered demo), lineage + incremental repair plan
  -> governed read-only incident investigator / native Streamlit dashboard
  -> independent Python oracle + parity report + query cost/performance evidence
```

No LLM may modify correctness state, authorize replay, execute generated SQL, or invent recovered data. Never conflate lack of a window with a zero value.

## 4. Phases and exact acceptance criteria

### Phase A — Reproduce baseline and import v3/v4
- Install project dependencies from lockfiles, build Python and C++/Rust/gRPC engines in the existing Windows workflow. If Rust/cargo is absent, install toolchain only under user-approved computer permissions. Vendored protoc is used by v2.
- Use the actual v4 candidate archive if supplied. Review changed files against v3; retain all original v2 regression gates.
- Run `python -m pytest -q`, Debug C++ CMake + CTest, Rust engine and service `cargo test --locked --manifest-path ...`, React npm ci/build and browser smoke. If unavailable, name exactly the unrun suite rather than labeling it passed.
- Run `python -m unittest warehouse.v3.test_pipeline -v`, `python -m warehouse.v3.pipeline --out outputs/v3-demo` twice, then generate verified Rust records via documented v2 command and ingest using the v3 --records argument. Expected counts above. Preserve `docs/v3-evidence/verification.json` and `repair_plan.json`.

### Phase B — Safe native ingestion and versioned ledger (required)
- Build idempotent streaming producer/adapter around the documented high-performance Snowpipe Streaming client API; pin SDK version after checking current docs and regional availability. Rust engine sends canonical payloads through the supported Python or Java SDK; the high-performance SDK uses a Rust core, not a claim that MarketTrace itself directly implements the Snowflake protocol.
- Emit explicit stable source offsets and immutable delivery identifiers. Keep transport offset tokens distinct from market sequence numbers. Persist checkpoints only after commit acknowledgement; reconnect/retry must reconcile remote committed offset, handle ambiguity without silently skipping rows, and preserve dedupe key. No unbounded tight loops.
- Test duplicate replay, lost acknowledgement, process restart, poisoned/malformed payload, out-of-order delivery, and incomplete snapshot. Use a staged NDJSON/manual ingestion fallback for trial accounts that cannot enable streaming.
- Load only controlled synthetic fixture records into newly scoped database/schema/table objects (MT3/MT4 prefix). Preserve original `MT_DEMO_DB.PUBLIC`. For staging use content SHA-256, run ID, revision, parent ID and exact counts. Reject or quarantine conflicting digests; do not mix revisions.
- Run isolated X-Small warehouse, auto-suspend/statement timeout; session/query tagging. Keep task suspended by default. Trigger exactly once manually only after staged fixture validation and user-approved compute. Repeated `COPY` including FORCE duplicate test must leave accepted run/window counts unchanged. Conflicts must not produce trusted output.
- Snowflake parity gate: output 104/105 deliveries, 98/99 windows, 59/79 valid, 39/20 incomplete, 29 total changed, 19 recovered, one newly valid delivery, nine dependency changes. Compare each ID, timestamps, status, null handling and valid metrics to independent oracle using tolerances; compare lineage keys and parent revision. Export genuine CSV evidence + query IDs (redact secrets). Explicitly suspend dedicated warehouse/task after tests.

### Phase C — Incremental repair and measurement (required)
- Preserve immutable complete snapshots for each revision and compute deterministic changed-window dependency set. Distinguish historical repair (exact missing event supplied) from current-book restoration by later snapshot. Recalculate only affected windows in candidate implementation after full reference verification, and maintain immutable evidence for unchanged windows.
- Implement comparison between full replay/full recomputation and genuinely selective window recomputation. Assert exact output parity on all controlled scenarios; include random seeds, holdout faults, multiple gaps, recovery order, duplicate/conflicting evidence.
- If dynamic tables are used, choose supported expressions and refresh mode; prove observed refresh behavior, do not conflate a declared target lag with measured latency. Compare query plan and persisted corrected results, not just a theoretical impact graph.
- Report per workload and per version, with workload size, wall time, repeated runs, p50/p95, affected-window counts, and any observed query-attributed credits. Use QUERY_HISTORY and QUERY_ATTRIBUTION_HISTORY appropriately; attribution lags and may omit short queries. Do not invent cost savings; credit figures exclude idle and other charges unless separately reconciled.

### Phase D — Grounded incident investigator (required)
- Build a deterministic, bounded evidence lookup over versioned runs, rejected deliveries, affected windows and repair plan. Return status, human-readable explanation, run/revision IDs, evidence identifiers, and citations.
- Answer at least: (1) what caused the sequence rejection? (2) what window values must be withheld? (3) what snapshot restored the current book? (4) which existing and new historical windows changed after repair? (5) why did still-incomplete windows stay NULL? (6) what evidence is missing for an unknown run/window? Refuse unsupported questions.
- Optional live Cortex: use `AI_COMPLETE` or Cortex Search + Analyst/Agent against sanitized read-only evidence views. Pass only approved structured data, enforce explicit expected result schema and citation validation, verify all IDs and counts deterministically outside model. No free-form generated SQL execution, external requests, writes, prompt-injection actions, or retrospective model invented values.
- Evaluate known gold questions, retrieval coverage, citation correctness, answer/refusal accuracy, unsupported numeric assertions, and separate latency/cost from correctness. Clearly label offline deterministic mode vs actual Cortex inference.

### Phase E — Native dashboard and release evidence
- Add Streamlit in Snowflake for incident review: current/repaired revision, timeline, status counts, exact delivery and query evidence, affected windows, before/after values with NULLs explicit, investigator, and cost/benchmark evidence. Keep original React app and use read-only role on vetted views; no automatic mutations or privileges beyond scope.
- Native cloud deployment requires availability/permission. Local Streamlit/CLI fallback must remain usable without Snowflake. Actual screenshots only from a running UI, not fabricated image renders.
- Update README, architecture diagram, runbook, CHANGELOG and version update notes. Use `docs/v4-evidence/` for actual outputs and manifest with test versions, commands, run date and explicit PASS/FAIL/BLOCKED.
- Zip the reviewed source and create a patch relative to known v2/v3 baseline; verify archive integrity. Keep old v2 repo state safe. Final user-facing summary must make precise current versus planned features explicit.

## 5. Official Snowflake documentation (verify current version in implementation)

- [High-performance Snowpipe Streaming architecture](https://docs.snowflake.com/en/release-notes/2025/other/2025-09-23-snowpipe-streaming-high-performance-architecture)
- [Snowpipe Streaming overview](https://docs.snowflake.com/en/user-guide/snowpipe-streaming/data-load-snowpipe-streaming-overview)
- [Streams/tasks pipelines](https://docs.snowflake.com/en/user-guide/data-pipelines-intro)
- [Triggered tasks](https://docs.snowflake.com/en/user-guide/tasks-triggered)
- [Dynamic tables](https://docs.snowflake.com/en/user-guide/dynamic-tables-about)
- [Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql)
- [Cortex Search and Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-agents)
- [AI Observability](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-observability)
- [Query cost attribution](https://docs.snowflake.com/en/user-guide/cost-attributing)
- [Snowflake editions](https://docs.snowflake.com/en/user-guide/intro-editions)

## 6. Definition of done

Not “code generated” or “SQL written.” Done means reproducible local tests plus independently verified Snowflake outputs for each feature claimed to run on Snowflake. If sign-in, SDK credentials, platform edition, trial allowance or approved credits block deployment, provide a fully tested local version and exact runbook, mark those gates **BLOCKED / NOT RUN**, and do not push or claim live feature validation. Existing v2 genuine evidence remains valid only for v2.
