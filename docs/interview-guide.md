# MarketTrace v2: technical interview walkthrough

This is an offline synthetic portfolio project, not live trading or medical-device software. Use these notes to understand and demo the AI-assisted migration before representing the work in an interview.

## 60-second project explanation

MarketTrace investigates what happens when one market-data delivery disappears. The C++20 baseline and independent Rust engine consume the same synthetic arrival stream and emit a decision plus an order-book checkpoint on each delivery. A provider-sequence gap marks the book incomplete, suppressing midpoint and spread until a synthetic reset and rebuilt bid/ask snapshot. Rolling volatility uses a separate 11-sample evidence window; a fresh snapshot cannot retroactively heal that history. The Python oracle validates fixture output, SQLite calculates historical results, and the dashboard explains the incident and controlled restored-event replay.

## What the Rust migration adds

- **Rust / Serde:** `EventEnvelope` has typed enums, integer ticks and optional provider metadata. Deserialization rejects malformed payloads. `OrderBook` owns ordered price maps; processing takes a mutable borrow, so the state changes sequentially. Widened integer addition preserves the exact half-tick midpoint without i64 overflow.
- **Tokio / Tonic / gRPC / Protobuf:** a real bidirectional streaming RPC accepts Start then Event frames and emits ordinal-tagged Record frames. The protobuf transport embeds the canonical JSON payload to retain event/record types and exact large integers. The asynchronous task owns its own book and an eight-response channel; independent sessions can run concurrently without racing shared book state. Invalid structure/run IDs and size/session limits return transport status errors; rejected market events remain ordinary decision records.
- **Cargo tests / fault injection:** seven golden fixture pairs, plus independent hand-built gaps, duplicates, crossed quotes, malformed input, invalid size/side, stale timer, snapshot recovery and overflow boundaries. C++ reason text is not a canonical comparison field.
- **Criterion:** measures Rust replay on preloaded in-memory events, including output vector allocation/destruction. The paired CLI harness measures whole-process wall time, throughput and process peak RSS, including JSON parsing/export. These are synthetic workload measurements, not per-event network latency or production HFT performance.
- **Data path:** verified exports feed SQLite, DepGraph and the dashboard. The live Snowflake demo separately loaded 104 raw events and 104 Rust records and verified 98/98 volatility windows. The UI remains offline and no automatic Snowflake loader exists.

## Demo flow

1. Run all seven fixture verification pairs using `scripts/verify_engines.py`.
2. Run the gRPC server and client using `rust-service/README.md`. Inspect the 104-delivery damaged stream; show inc_0061 rejection and later current-book recovery.
3. Generate three Rust branch exports, run the Python server and inspect the damaged versus repaired volatility windows. Demonstrate that inc_0060 was withheld and inc_0091 is valid only after a sufficient new window.
4. Explain benchmark workload sizes, methodology, measurements and limitations. Never claim a language is inherently faster based on one CLI benchmark.
5. Distinguish tests run locally, hosted CI and actual Snowflake export status. Review the code personally; do not imply unsupported individual experience.

## Questions to practice

- Why BTreeMap instead of a hash map for prices?
- Why do delivery order and provider sequence serve different purposes?
- Why does the engine block incremental updates after a gap?
- How is a snapshot different from restoring a missing historical event?
- What is the difference between a domain rejection record and a gRPC status error?
- How does bounded backpressure work, and what happens when a client disconnects?
- What does p95 whole-run latency mean versus per-event latency?
- How do you know C++ and Rust agree, and what common specification errors could both still share?
