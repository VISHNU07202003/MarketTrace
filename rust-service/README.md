# MarketTrace local streaming replay (Rust, Tokio, Tonic)

This is a loopback-only gRPC transport for the independent Rust engine. It does not alter the existing C++ or Python reference paths, connect to a market feed, provide authentication/TLS, or deploy to cloud infrastructure. Input is synthetic fixture data.

## Run

From this directory, after installing a current Rust toolchain:

```sh
cargo test --all-targets
cargo run --bin server
```

In another shell, from this directory:

```sh
cargo run --bin client -- ../fixtures/incident_damaged.json run_incident_damaged_s303 > /tmp/grpc-replay.jsonl
```

Server defaults to `127.0.0.1:50051`; set `MARKETTRACE_GRPC_ADDR` to another loopback socket address if occupied. The client takes an optional third parameter such as `http://127.0.0.1:50052`. Non-loopback binds are rejected.

## Wire contract

`proto/replay.proto` describes a bidirectional streaming RPC. The first frame specifies a nonempty run ID and instrument (up to 128 bytes each; CLI uses BTC-USD). Later frames carry the canonical engine `EventEnvelope` as UTF-8 JSON; outbound frames have a one-based ordinal and canonical `ReplayRecord` JSON. This deliberate JSON sub-envelope preserves enum spellings, optional fields, nanosecond timestamps and wide integer arithmetic exactly as serialized by the engine. Ordinals are transport order, not provider sequence.

Each RPC creates a private order book; it reads and processes events sequentially. The bounded eight-response queue applies backpressure before reading further input. Each session is capped at 100,000 deliveries, with eight concurrent sessions, a 64 KiB event payload limit and 256 KiB gRPC message limit. These are local operational guardrails, not capacity or latency guarantees. A client may receive valid record frames before a terminal stream error; do not mistake partial output for a successful complete replay. Missing starts, invalid JSON, repeated starts and mismatched run IDs return INVALID_ARGUMENT; capacity/size limits return RESOURCE_EXHAUSTED. Business-level decisions remain replay records rather than transport errors.

The provided CLI loads the finite fixture into memory and writes JSONL; it is not a live ingestion client. Tests open real TCP connections to an ephemeral localhost port, interleave async sends/receives, compare every record to the engine, run two sessions concurrently, and verify invalid inputs do not contaminate subsequent sessions. Vendored protoc is used at build time.

## Offline gRPC benchmark

See [v5 scale and transport validation](../benchmarks/V5_SCALE_VALIDATION.md). The benchmark opens an actual loopback TCP service with fresh bounded sessions, checks every ordinal/record against local replay and reports true client-observed latency quantiles. The 100k-delivery cap is preserved.
