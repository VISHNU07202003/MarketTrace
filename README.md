# MarketTrace — reproducible data reliability

A reproducible, **synthetic** BTC-USD order-book incident study. It asks a practical question: when a market update disappears, which current quotes and historical calculations can we still trust?

## Verified release status (December 26, 2026)

- **Snowflake v4:** two synthetic replay runs, 209 delivered events reconciled with zero mismatches and all 197 analytical windows matching the local reference after forced duplicate staged ingestion. [Pinned CSV/SQL evidence](docs/v4-evidence/live_snowflake/) remains unchanged.
- **Structural holdouts:** three new hand-specified fault schedules (98 deliveries), exact deterministic Python/C++/Rust parity, and 267 SQLite analytical rows verified for each engine. [Acceptance gate and results](docs/v5-evidence/structural_holdouts.md).
- **Scale validation:** 1M faulted CLI fixture, two repetitions per engine with canonical parity; 1M additional gRPC deliveries across ten bounded 100k streams, all transport records matched. [Raw benchmarks and precise measurement scope](benchmarks/V5_SCALE_VALIDATION.md).
- **Scope:** offline synthetic replay, local loopback gRPC, and verified staged Snowflake ingestion. No live exchange feed, real Snowpipe Streaming SDK execution, deployed native Streamlit, Cortex or production latency/cost claim.

## Problem and case study

An order-book stream advances by sequence number. If update `inc_0060` disappears and `inc_0061` arrives, a consumer that simply continues may report plausible but unsupported prices and rolling risk measures. A later snapshot can establish a usable **current** book; it does not recreate the missing history.

The fixture holds back one generated update at second 60. Both the C++20 baseline and the independent Rust replay reject the next update and label the book `INCOMPLETE` until a synthetic snapshot reset plus bid and ask rebuild it at second 80. Historical 11-sample volatility windows remain incomplete through that gap; after 11 uninterrupted valid one-second update samples, a new window at second 91 becomes valid. A separate controlled branch puts the exact withheld event back into its original position and recalculates its results. For example:

| Window ending | Complete branch | Damaged branch | Repaired branch |
|---|---|---|---|
| `inc_0059` | VALID | VALID | VALID |
| `inc_0060` | VALID | MISSING | VALID |
| `inc_0061` | VALID | INCOMPLETE | VALID |
| `inc_0079` | VALID | INCOMPLETE | VALID |
| `inc_0081` | INCOMPLETE (new sample window) | INCOMPLETE | INCOMPLETE |
| `inc_0091` | VALID | VALID | VALID |

The displayed volatility is the sample standard deviation of **10 log returns from 11 one-second midpoint observations**, with no forward filling. It is not a trading signal. Midpoints retain half-tick precision; one price tick is $0.01 in this fixture. This is a controlled synthetic demonstration, not proof about exchange feeds or a production order book.

## Components and provenance

- `reference/`: Python oracle and deterministic generators, including the retained event and clean/damaged/repaired incident fixtures. The legacy seed-101 holdout uses the same fault schedule; v5 adds an independently specified three-scenario family under `fixtures/structural_holdout/`.
- `engine/`: preserved C++20 baseline with sequence checks, book state, snapshots, replay decisions, and JSON output. Rejection of malformed or missing updates blocks incremental updates until a complete snapshot. C++, Rust and Python agree on the checked fixture decisions and metrics; common specification errors remain possible.
- `rust-engine/`: independent memory-safe Rust engine with typed Serde input, deterministic ordered maps, exact integer metrics (widened midpoint arithmetic), CLI export, and adversarial/fixture tests.
- `rust-service/`: Tokio + Tonic bidirectional gRPC streaming replay; a protobuf Start/Event/Record envelope carries canonical JSON events/records, with bounded sessions and private book state. Local loopback only, not a production network service.
- `benchmarks/`: Criterion in-memory Rust benchmarks and paired release C++/Rust CLI performance experiments. See [benchmark methodology](benchmarks/README.md).
- `warehouse/`: SQLite stores evidence, engine/reference checkpoints, and locally computed midpoint, spread, and rolling volatility. Checkpoints are replay outputs, so comparing SQLite midpoints with those same inputs does **not** independently validate book reconstruction. A separate formula check validates selected volatility windows. The December 25 live Snowsight demo loaded 104 raw events and 104 Rust replay records, then independently verified all 98 Snowflake volatility windows (59 valid, 39 incomplete). See the [actual CSV evidence](docs/snowflake-evidence/README.md) and [manual reproduction workflow](docs/snowflake-parity.md). The dashboard remains local; later v4 staged ingestion verification is described above. Real SDK streaming is unverified.
- `depgraph/`: typed, temporal dependency graph adapted from the idea of [Vishnu's DepGraph](https://github.com/VISHNU07202003/DepGraph). It explains impact and produces a topological recomputation **plan**. The v2 graph itself emits a plan; v3/v4 add a persisted revision ledger and local selective recomputation. Cloud incremental cost reduction has not been measured.
- `app/`: original lightweight HTML/JavaScript dashboard for run overview, event/decision/lineage inspection, and calculated branch comparison. It labels whether displayed replay records came from Rust, C++ or the Python reference; SQLite calculations are always local.
- `app-react/`: real React/Vite investigation interface with precise integer handling, event filtering, source labels, lineage and recovery comparisons.

## Run it locally

**Windows quick start:** Extract the project, install Python 3.10+, stable Rust/Cargo (Rustup), and Node.js 22+ with npm, then double-click `launch_markettrace.bat`. It builds the Rust engine, verifies and generates the three Rust replay branches, builds React and opens the local dashboard. First-time dependency installation needs internet; the dashboard only binds to loopback and does not require Snowflake credentials. Ctrl+C stops it.

Prerequisites: Python 3.10+, a stable Rust toolchain (Cargo), a C++20 compiler, and CMake 3.20+. Run from the repository root on Linux:

```sh
python -m pip install -e .
python -m pytest -q
cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug
cmake --build build
ctest --test-dir build --output-on-failure

cargo test --locked --manifest-path rust-engine/Cargo.toml
cargo build --release --locked --manifest-path rust-engine/Cargo.toml
cargo test --locked --manifest-path rust-service/Cargo.toml

# Compare all seven fixture pairs, then generate three dashboard branches.
python scripts/verify_engines.py --cpp build/markettrace_cli
python scripts/verify_structural_holdouts.py --cpp build/markettrace_cli --rust rust-engine/target/release/markettrace-rs --require-both
python scripts/replay_all.py --engine cpp --binary build/markettrace_cli
python scripts/replay_all.py --engine rust
python -m warehouse.snowflake_runner --engine rust
MARKETTRACE_ENGINE=rust python -m app.server
```

Open `http://127.0.0.1:8080`. Use `MARKETTRACE_ENGINE=cpp` for the original C++ path or `reference` for bundled golden records. The default `auto` prefers a complete set of Rust exports, then a complete C++ set; an earlier single C++ result may be displayed with its own source label. Explicit Rust/C++ selection rejects missing or mismatching results rather than silently falling back. The dashboard only accepts validated fixture records. On Windows adapt the executable suffix/path and environment-variable syntax. Do not set Snowflake credentials for this offline demo.

For the React interface, install Node.js 22+, then build it once and start the same Python API:
```sh
npm --prefix app-react ci
npm --prefix app-react run build
MARKETTRACE_ENGINE=rust python -m app.server
```
Open `http://127.0.0.1:8080/react/`. The original interface remains available at `/`. See [React UI commands](app-react/README.md) for development and browser smoke tests.

For the real localhost gRPC demo, follow [rust-service/README.md](rust-service/README.md). For performance experiments, see [benchmarks/README.md](benchmarks/README.md). The [task checklist](docs/markettrace-v2-checklist.md) records the verified implementation and verified results and remaining boundaries; the [interview walkthrough](docs/interview-guide.md) explains how to demo and defend the engineering.

To regenerate fixtures (this changes the checked-in expected files), run `python -m reference.generator` and `python -m reference.incident`, then rebuild and rerun the tests. See [CODEX_PHASE9_AUDIT.md](CODEX_PHASE9_AUDIT.md) for this review's exact environment, test commands, findings, and remaining gates.

## What this demonstrates and what remains (original v2 context)

The original v2 engineering idea is an **explainable fault investigation across event processing, data quality, historical windows, and UI**. Later v4/v5 verification supersedes the earlier pending gates where explicitly stated. This is a credible small portfolio project when presented as an offline prototype. It is not a novel market-data algorithm, a trading engine, an FPGA project, a production low-latency product, or a production-integrated Snowflake service. Automated Snowflake ingestion, a real feed adapter, independent scenario-family holdouts, durable revisioned recomputation, and a production-scale or live-feed performance study remain future work. No hiring outcome or superiority over Snowflake's native tooling is implied.

## v3 upgrade: immutable warehouse repair ledger

The offline-first [v3 warehouse upgrade](warehouse/v3/README.md) adds content-addressed staging, versioned run/incident/window evidence and deterministic before/after repair planning while retaining the v2 C++/Rust baseline. Run `python -m unittest warehouse.v3.test_pipeline -v` and `python -m warehouse.v3.pipeline --out outputs/v3-demo`. Snowflake deployment SQL is included and awaits live validation; no v3 cloud execution is claimed.

## v4 candidate: recoverable streaming and incremental investigation

See [v4 verification and release plan](warehouse/v4/version_update.md). Offline-tested named-channel mock, selective window reuse/recalculation and grounded incident queries supplement the v3 evidence ledger. Cloud SDK adapter, SQL, native Streamlit source and cost queries await validation. No streaming performance or cloud cost claims.

### Actual Snowflake staged validation (Dec 26, 2026)

Live isolated warehouse validation reconciled 209 deliveries across two runs, zero reconciliation mismatches, 197/197 windows matching the local reference after forced duplicate re-ingestion. 29 window changes, including 19 existing recovered and one new window. See [actual exported evidence](docs/v4-evidence/live_snowflake/live_verification.json) and [release instructions](version_update.md). The mock offset rows were staged, not sent via the real streaming SDK. Native Streamlit, Cortex, SDK and cloud performance gates remain unrun.
