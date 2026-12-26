# Offline replay benchmarks

These are deterministic **synthetic** deliveries, not live exchange traffic or a trading venue throughput estimate. The two workloads differ in book depth and fault mix, so compare engines within each workload (not between workloads). Every delivery produces a checkpoint.

- **clean**: 16 levels per side, price/size modifications and deeper-level deletions.
- **faulted**: 64 levels per side, deeper-level deletions, sequence duplicates and gaps, timer staleness, and explicit snapshot recovery. Recovery does not repair historical gaps.
- Sizes: 10,000 and 100,000 deliveries per workload, including snapshots and timers. Seed 42.

From the repository root, build both optimized executables:

```sh
cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
cmake --build build-release --config Release
cargo build --release --manifest-path rust-engine/Cargo.toml
python benchmarks/compare.py --cpp build-release/markettrace_cli \
    --rust rust-engine/target/release/markettrace-rs \
    --output benchmarks/runs/comparison.json
```

The paired comparison covers process startup, JSON decode, replay with all output records, pretty JSON export and exit. It excludes fixture generation, validation, deleting prior output and fsync; output is written to a temporary directory. OS caching can affect measurements. Each engine gets two warmups followed by twenty measured invocations; order is shuffled deterministically within each pair. Runs are not concurrent; run on an otherwise idle host for meaningful measurements. Build paths are caller-supplied so confirm release flags independently. Each invocation is compared against identical ordered canonical record fields via a JSON digest (reason strings must be nonempty but wording is excluded because diagnostics differ across implementations), plus delivery IDs/count/timestamps and decision/state totals; mismatch aborts the benchmark. This is **cross-engine agreement**, not an independent correctness oracle. The repository's existing independent reference tests are still required.

The JSON report records raw measurements, binary and fixture hashes, p50 (median), p95 (nearest rank), median deliveries per second, and child-process peak RSS (KiB via wait4 on Linux/macOS; null where unavailable). Wall-time quantiles are **per entire replay**, not per-event latency; RSS includes parsing and serialization and may be bounded below by pre-exec memory inherited from the Python harness. In the recorded run, identical 10k RSS observations demonstrate this limitation; do not infer an engine-only memory reduction. The C++ and Rust programs use different JSON libraries and buffering; CLI results therefore measure implementations end-to-end, not intrinsic language performance.

For a quick smoke check, use `--sizes 2000 --warmups 1 --repetitions 2`; do not interpret its p95 as robust.

## Rust in-memory Criterion benchmark

```sh
python benchmarks/workloads.py --output benchmarks/runs/fixtures
cargo bench --manifest-path benchmarks/Cargo.toml --bench replay
```

The Criterion benchmark deserializes once before timing and measures fresh replay including result vector allocation and destruction. It excludes parsing, input/output and process overhead. Criterion reports sampling distributions and estimated throughput; it is **Rust-only** and not directly comparable with the CLI wall-time numbers. It uses the same synthetic fixtures as the paired process benchmark. Set `MARKETTRACE_BENCH_FIXTURES` to override the input directory.

## Tests

```sh
cd benchmarks
python -m unittest -v test_benchmarks
```

## Recorded CLI run (December 25, 2026)

Raw 20-repetition samples and parity digests: [results/cli-comparison.json](results/cli-comparison.json). Both optimized executables processed every workload with canonical parity.

| Workload | C++ median deliveries/s | Rust median deliveries/s | C++ p50 / p95 wall time (s) | Rust p50 / p95 wall time (s) |
|---|---:|---:|---:|---:|
| Clean 10k | 37,477 | 231,347 | 0.267 / 1.123 | 0.043 / 0.087 |
| Faulted 10k | 35,235 | 276,595 | 0.284 / 0.956 | 0.036 / 0.049 |
| Clean 100k | 31,365 | 303,215 | 3.188 / 4.077 | 0.330 / 1.205 |
| Faulted 100k | 33,590 | 262,711 | 2.977 / 3.704 | 0.388 / 0.981 |

Shared Linux x86-64 host, 9 logical CPUs; initial 1-minute load average was 11.84. Results are observed wall-clock performance under these conditions, not an isolated language benchmark. No per-event latency, production workload, or memory reduction claim is made. The p95 is the 19th sorted observation of 20 (nearest rank), so the tail is only coarsely resolved.

## Isolated peak RSS

On Linux, an additional memory-only pass uses a minimal C process to fork/exec the engine and collect its `wait4` high-water RSS in KiB. Unlike the Python parent in the CLI measurement, the helper does not load a fixture or keep a large Python heap. This measurement includes all engine process memory, not individual allocations; it is Linux-specific and not a direct measure of the data structures alone.

```sh
mkdir -p benchmarks/runs
gcc -O2 -Wall -Wextra -Werror benchmarks/peak_rss.c -o benchmarks/runs/peak_rss
python benchmarks/memory.py --helper benchmarks/runs/peak_rss \
    --cli-report benchmarks/results/cli-comparison.json \
    --fixture-dir benchmarks/runs/fixtures \
    --output benchmarks/results/peak-rss.json --repetitions 3
```

The pass verifies binary and fixture hashes and canonical parity for each run against the earlier CLI report. Timing from this pass is intentionally not reported.

Recorded isolated process peak RSS, median of three Linux helper runs; all 24 runs matched canonical parity. Raw observations: [results/peak-rss.json](results/peak-rss.json).

| Workload | C++ peak RSS median (KiB) | Rust peak RSS median (KiB) |
|---|---:|---:|
| Clean 10k | 36,972 | 12,580 |
| Faulted 10k | 36,960 | 12,752 |
| Clean 100k | 335,620 | 115,168 |
| Faulted 100k | 335,508 | 116,836 |

These are observed process high-water measurements of the respective implementations, not a general claim about the languages.

## Recorded Criterion run (December 25, 2026)

100 samples per workload, 3-second warmup, 5-second target measurement (automatically extended when necessary). Raw samples, estimates and outlier boundaries: [results/criterion.json](results/criterion.json).

| Workload | Estimated Rust replay time (95% confidence interval, center estimate) | Estimated deliveries/s (center) |
|---|---:|---:|
| Clean 10k | 2.070–2.544 ms (2.280 ms) | 4,385,900 |
| Faulted 10k | 2.549–3.594 ms (2.992 ms) | 3,342,200 |
| Clean 100k | 26.122–32.302 ms (28.843 ms) | 3,467,000 |
| Faulted 100k | 32.908–37.272 ms (35.004 ms) | 2,856,800 |

Criterion estimates batch replay time for the in-memory Rust core, not per-delivery tail latency. No C++ in-memory result was collected by this harness, so no cross-language core speedup is claimed.

## v5 bounded scale extension

See [v5 scale and gRPC validation](V5_SCALE_VALIDATION.md) for larger paired workloads, isolated RSS, and measured local transport with exact record checks. Existing v4 evidence is retained separately.
