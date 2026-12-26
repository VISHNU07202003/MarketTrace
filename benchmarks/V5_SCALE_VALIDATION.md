# MarketTrace v5: bounded scale and transport validation

The existing Criterion, paired-CLI, and isolated RSS experiments remain in the repository. This addendum extends the **synthetic** workload scale and separately measures the actual Rust/Tonic gRPC loopback path. No production, exchange-feed, cloud, network-WAN, or intrinsic language speed claim is made.

## Reproduction (release builds, Linux/macOS shell)
Run from repository root, on a quiet machine. Use the CMake release executable or equivalent `g++ -std=c++20 -O3 -DNDEBUG -Iengine/include engine/src/{envelope,order_book,replay,main}.cpp -o build-release/markettrace_cli`. On Windows adapt executable paths; the isolated RSS pass requires Linux. The CLI JSON arrays at 1M deliveries may consume several GB in memory and disk, so put TMPDIR on disk, not a small RAM-backed /tmp.

```sh
cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
cmake --build build-release --config Release
cargo build --locked --release --manifest-path rust-engine/Cargo.toml
cargo build --locked --release --manifest-path rust-service/Cargo.toml
cargo test --locked --manifest-path rust-service/Cargo.toml --all-targets
(cd benchmarks && python -m unittest -v test_benchmarks)
mkdir -p benchmarks/runs/v5/tmp
export TMPDIR="$PWD/benchmarks/runs/v5/tmp"
# Small gate and bounded scale runs. Keep the two engine invocations sequential.
python benchmarks/compare.py --cpp build-release/markettrace_cli --rust rust-engine/target/release/markettrace-rs --sizes 100000 --warmups 1 --repetitions 3 --fixture-dir benchmarks/runs/v5/fixtures --output benchmarks/runs/v5/cli-100k.json
python benchmarks/compare.py --cpp build-release/markettrace_cli --rust rust-engine/target/release/markettrace-rs --sizes 1000000 --workloads faulted --warmups 0 --repetitions 2 --fixture-dir benchmarks/runs/v5/fixtures --output benchmarks/runs/v5/cli-1m.json
gcc -O2 -Wall -Wextra -Werror benchmarks/peak_rss.c -o benchmarks/runs/v5/peak_rss
python benchmarks/memory.py --helper benchmarks/runs/v5/peak_rss --cli-report benchmarks/runs/v5/cli-100k.json --fixture-dir benchmarks/runs/v5/fixtures --output benchmarks/runs/v5/rss-100k.json --repetitions 2
python benchmarks/memory.py --helper benchmarks/runs/v5/peak_rss --cli-report benchmarks/runs/v5/cli-1m.json --fixture-dir benchmarks/runs/v5/fixtures --output benchmarks/runs/v5/rss-1m.json --repetitions 1
# Each stream has no more than 100k deliveries. Ten separate streams = 1M measured deliveries.
python benchmarks/grpc.py --binary rust-service/target/release/benchmark --fixture benchmarks/runs/v5/fixtures/faulted_100000.json --repetitions 10 --warmups 1 --window 32 --output benchmarks/runs/v5/grpc-1m.json
```

CLI timing includes process launch, parse, replay, serialization and output write, not fixture generation or parity checking. p50/p95/p99 are **whole replay wall times**; with two or three observations p95/p99 are essentially maxima, not reliable tail estimates. Use more repetitions if a statistically useful tail estimate is required. The RSS helper isolates peak process memory (not object allocations). C++ and Rust differ in JSON implementations, so comparisons measure complete implementations rather than language performance. The scripts retain every individual run, canonical parity digest, decision/state counts, fixture SHA-256 and binary SHA-256.

gRPC measures the existing service on an ephemeral loopback TCP port in the same process/runtime as the benchmark client (TCP_NODELAY on both ends, matching the standalone server’s default behavior). It starts the actual Tonic server, sends a bounded cohort of at most 32 frames at a time and drains their responses, verifies every ordinal and full typed record against the independent invocation of the local Rust engine, and checks clean EOF. This is a transport parity check, not an independent correctness oracle; the separate C++/Python/SQLite holdout gate is still required. Each repetition starts a fresh session; 1M accumulated deliveries are **not** one 1M-delivery stream. The existing 100k delivery cap, eight-session limit, and message-size limits remain unchanged. Window 1 can optionally measure sequential closed-loop round trips; window 32 includes batching, transport, and client-side queueing. Per-delivery latency is measured from before serialization/send to client receipt, including earlier-response processing; exact record checking occurs in measured stream throughput. Fixture loading, local oracle replay, connection handshake, and latency sorting are excluded. Each repetition has its own empirical p50/p95/p99, computed over every delivery. The Python launcher adds provenance and times out if a process stalls.

Do not compare these gRPC latency figures with the CLI wall-time quantiles or Criterion estimates. These are synthetic local measurements, without a WAN, a production service process, authentication, TLS, or live market data.

## Recorded validation (Dec 26, 2026)

Linux x86_64 virtual host, AMD EPYC 9V74 host CPU, 9 logical CPUs visible to Python, GCC 14.2.0, Rust stable 1.101.0, Python 3.12.16. C++ built with `g++ -std=c++20 -O3 -DNDEBUG -Iengine/include engine/src/{envelope,order_book,replay,main}.cpp`; both Rust binaries `cargo build --locked --release`. The benchmark host is shared and was not an isolated dedicated performance machine; initial 1-minute load was 4.82 for 100k CLI, 2.26 for transport. A short benchmark recompilation/2k smoke check occurred during the 100k paired run, another reason not to infer language speed ratios. No WAN or production claim.

100k measurements, three measured CLI repetitions per engine and workload (one warmup), two isolated RSS samples per engine/workload. Each invocation passed ordered canonical checkpoint parity; reasons were required but diagnostic wording excluded, as in v4.

| Workload | Engine | Median deliveries/s | p50 whole-run wall s | p95 / p99 whole-run wall s | Isolated peak RSS median KiB |
|---|---|---:|---:|---:|---:|
| Clean 100k | C++ | 30,066 | 3.326 | 3.403 / 3.403 | 335,454 |
| Clean 100k | Rust | 267,863 | 0.373 | 0.728 / 0.728 | 115,254 |
| Faulted 100k | C++ | 39,964 | 2.502 | 3.020 / 3.020 | 335,496 |
| Faulted 100k | Rust | 319,912 | 0.313 | 0.431 / 0.431 | 116,914 |

Evidence: [CLI 100k](results/v5-cli-100k.json), [RSS 100k](results/v5-rss-100k.json).

**gRPC: 1,000,000 measured deliveries**, in ten sequential fresh 100k faulted streams with one additional warmup stream (excluded). All 1M measured ordinals and full typed records matched the local Rust replay; every RPC ended cleanly. Aggregate observed throughput 40,730 deliveries/s, with per-stream throughput ranging 29,642 to 61,093/s. Median across the ten independent streams' event-latency quantiles: p50 0.328 ms, p95 1.272 ms, p99 3.615 ms. These are medians of stream quantiles, **not pooled quantiles**. Their ranges are 0.245–0.465 ms, 1.040–2.114 ms, and 2.474–5.419 ms, respectively. Each stream measured all event latencies; the stored raw observations are individual stream summaries, not the million underlying timestamps. See [gRPC 1M stream results](results/v5-grpc-1m.json).

The one-million **faulted** CLI fixture (401 MiB input, seed 42, depth 64) was processed by both engines in two measured repetitions each (4M processed deliveries total), with exact ordered canonical parity across all four invocations. Decisions: 994,038 accepted / 4,188 duplicate drops / 1,774 out-of-sequence rejections per replay. Initial one-minute host load 2.04.

| Workload | Engine | Median deliveries/s | p50 whole-run wall s | p95 / p99 whole-run wall s |
|---|---|---:|---:|---:|
| Faulted 1M | C++ | 38,335 | 26.098 | 26.658 / 26.658 |
| Faulted 1M | Rust | 219,624 | 4.756 | 5.739 / 5.739 |

Evidence: [CLI 1M](results/v5-cli-1m.json). Two repetitions are enough to confirm repeated correctness at this fixture scale; they do not establish robust tail estimates.

The additional isolated 1M RSS pass passed canonical parity for each engine, recording C++ 3,725,888 KiB and Rust 1,160,656 KiB (one observation each). This is a single high-water process measurement, not a distribution or a language-wide memory-efficiency claim. [Raw RSS 1M](results/v5-rss-1m.json).

Validation: five Python benchmark unit tests passed, existing three Rust gRPC integration tests passed, new percentile test passed, and bounded 2k end-to-end loopback smoke matched every record before the final measured 1M gRPC run. All release CLI and RSS runs completed, with no parity failures. v4 Snowflake evidence is unchanged and no new cloud work was performed.
