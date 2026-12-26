# Changelog

## MarketTrace 2.0 Rust migration — 2026-12-25

- Retained C++20 as a reference implementation and ported deterministic replay to Rust.
- Added typed JSON validation, widened integer arithmetic, adversarial tests, and CLI export.
- Added bounded asynchronous local Tokio/Tonic gRPC and real transport tests.
- Integrated validated Rust exports with the existing SQLite warehouse and source-aware dashboard; added independent React/Vite interface while preserving the original HTML/JS view.
- Added reproducible Criterion and paired end-to-end release benchmarks; kept actual Snowflake verification an explicit external gate.
- Recreated the live Snowflake demo with Rust replay records; 98/98 volatility windows matched the oracle. Preserved the actual CSV and safe manual SQL workflow; suspended the warehouse.

## Phase 9 independent review — 2026-11-06

- Added a retained-event synthetic incident and clean/damaged/repaired fixture branches.
- Corrected incomplete/resync, malformed input, crossed book, and half-tick midpoint behavior in C++ and Python.
- Added C++ CLI replay export, checked engine/reference records, and local warehouse sample-window calculations.
- Removed fake cloud success, synthetic revision-2 mutation, hardcoded recovery rows, and unsupported benchmark claims.
- Revised dashboard provenance and branch comparison; replaced stale tests with incident, calculation, and HTTP assertions.
- Rewrote public status and evaluation docs to mark cloud, live feed, performance, and durable recomputation pending.

The original Antigravity handoff ZIP did not contain `.git`. See `CODEX_PHASE9_AUDIT.md` for provenance limits and exact verification.

## v4 — 2026-12-26

- Immutable revision ledger, resumable mock streaming adapter, SDK integration source, evidence-grounded incident lookup and incremental repair.
- Live Snowflake staged proof: 209 reconciled deliveries, 197 matching windows after duplicate ingestion.
- Native dashboard and cost query source included; no claim of live SDK, Cortex or deployed Streamlit.

## v5 — 2026-12-26 (offline release candidate)

- Added three independently hand-specified fault schedules and 98 frozen deliveries. Python, C++ and Rust matched exact expected decisions and quote metrics, with 267 analytical rows per SQLite input engine verified.
- Added bounded loopback gRPC benchmark, exact ordinal/record parity and per-stream p50/p95/p99. One million measured deliveries across ten independent 100k streams; service caps unchanged.
- Extended paired CLI measurements through a 1M faulted replay with repeated exact canonical parity and independent process-RSS checks; documented limited tail estimates and host conditions.
- Added structural and short gRPC gates to CI; retained all v4 staged Snowflake evidence and separated historical experiments from new results. No new cloud spend, deployment or external feed.
