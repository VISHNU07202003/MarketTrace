# MarketTrace v5 — Antigravity handoff (2026-12-26)

## Objective
Apply the final offline engineering update to the existing MarketTrace repository. Do not rebuild from scratch, overwrite unrelated local edits, alter the verified v4 Snowflake SQL/CSV evidence, consume Snowflake credits, push directly to main or add credentials. Base: `2e92bee25858e8e0c0f3363873535ad7c2c1bf47` (merged PR #1). The source archive was compared byte-for-byte against all 161 tracked files at this commit.

## Already implemented and verified on Linux
- Three new hand-authored synthetic scenario schedules, independent of the legacy seed-only holdout: multi-gap bursts and late arrivals, consecutive restart discontinuities, crossed-book bid/ask rejection and authoritative snapshot recovery. All 98 deliveries match the authored Python/C++/Rust decision and quote expectations; 267 SQLite analytical output rows per engine also match (801 independent comparisons in total), including 18 valid and 53 incomplete volatility windows per engine.
- Larger-scale synthetic CLI replay: clean/faulted 100k, three measured repetitions per engine/workload; faulted 1M, two repetitions per engine; all canonical checkpoints match. Separate process peak RSS measurements (one each at 1M). Whole-run p95/p99 for 2–3 observations are coarse maxima, not robust tail estimates.
- Actual Rust/Tonic loopback gRPC benchmark: ten independent bounded 100k faulted streams, one million measured deliveries. Every response ordinal and typed record matched the local Rust replay and every RPC reached EOF. Aggregate 40,730 deliveries/s; median of stream quantiles p50 0.328 ms, p95 1.272 ms, p99 3.615 ms. These are **same-process local TCP synthetic results**, not production, WAN, pooled quantiles or HFT claims. The existing per-session 100k cap remains intact.
- CI now runs the full structural holdout gate, a small actual gRPC benchmark smoke test, and existing v3/v4 warehouse tests; it does not run resource-heavy one-million-event benchmarks on every PR. Existing fixtures, dashboard, earlier evidence, and feature behavior retained. README now leads with v4 live staged evidence and the new offline results; no new Snowflake run occurred.

**Combined regression verification:** 69 unique tests passed (41 pytest, 10 v3/v4 unittests, 2 C++ suites, 7 Rust core, 3 gRPC integration, 1 new Rust percentile test, 5 Python benchmark tests). Rust-backed pytest repeated 41/41; Vite production build and legacy JavaScript syntax check passed; 774 legacy fixture records, new 98 holdout records, and 104-event gRPC smoke all passed. Existing 197/197 Snowflake export matches rechecked locally. See `docs/v5-evidence/integration_validation.json`. V5 GitHub CI and Windows local rerun are still pending.

## Files to give Antigravity
`MarketTrace-v5-upgrade.patch` and this Markdown file. The full verified source ZIP is a fallback, not something to copy over a working Git repository. Do not stage the patch, ZIP, generated outputs, build artifacts, untracked credentials, or virtual environments. The patch itself adds this version document to the repository. The previous `version_update.md` is retained.

## Apply safely in the original Windows repository
In `V:\MASTER'S\MarketTrace_Antigravity_Prompt`:

```powershell
git status --short
git switch main
git pull --ff-only origin main
git rev-parse HEAD
# Expected main base 2e92bee25858e8e0c0f3363873535ad7c2c1bf47.
# If dirty or base differs, inspect changes and stop rather than overwrite.
git switch -c feature/markettrace-v5-offline-verification
git apply --check MarketTrace-v5-upgrade.patch
git apply MarketTrace-v5-upgrade.patch
git diff --check
git status --short
```

Use your existing CMake generator/compiler, Python and Rustup. If a Cargo target override already exists, adapt binary paths to that directory. Clear localhost proxy interception if required as in the v4 handoff, without persisting unrelated environment changes. Keep the original legacy fixtures and v4 evidence intact.

```powershell
python -m pytest -q
python -m unittest warehouse.v3.test_pipeline warehouse.v4.test_v4 -v
cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug
cmake --build build
ctest --test-dir build --output-on-failure
cargo test --locked --manifest-path rust-engine/Cargo.toml
cargo build --release --locked --manifest-path rust-engine/Cargo.toml
cargo test --locked --manifest-path rust-service/Cargo.toml --all-targets
cargo build --release --locked --manifest-path rust-service/Cargo.toml --bin benchmark
python scripts/verify_engines.py --cpp build/markettrace_cli.exe --rust rust-engine/target/release/markettrace-rs.exe
python scripts/verify_structural_holdouts.py --cpp build/markettrace_cli.exe --rust rust-engine/target/release/markettrace-rs.exe --require-both
Push-Location benchmarks
python -m unittest -v test_benchmarks
Pop-Location
python benchmarks/grpc.py --binary rust-service/target/release/benchmark.exe --fixture fixtures/incident_damaged.json --repetitions 1 --warmups 0 --window 8 --output benchmarks/runs/v5-smoke.json
npm --prefix app-react ci
npm --prefix app-react run build
```

Multi-config CMake (e.g. Visual Studio) may put the executable in `build/Debug` and require `ctest -C Debug`. For prior MinGW checkout, the given path is correct. The final gRPC smoke verifies 104 events. To check the **existing** v4 cloud evidence without credentials, generate local bundles into an ignored directory and compare with the committed export:

```powershell
python -m warehouse.v3.pipeline --out runs/v5-parity
python -m warehouse.v4.verify_export runs/v5-parity docs/v4-evidence/live_snowflake/window_replay.csv
```

Expected: 197 matched windows, zero mismatches; the offline gate does not contact Snowflake. See `benchmarks/V5_SCALE_VALIDATION.md` for optional full scale reproduction instructions, raw reports and exact host metadata. Do not run large memory benchmark automatically on a constrained workstation; 1M C++ process peak was approximately 3.55 GiB and temporary JSON files hundreds of megabytes. RSS helper Linux only. Full benchmarks already executed on Linux, not on your Windows laptop. Do not claim they characterize your laptop until you rerun there.

## Completion gate
Review the diff; stage **only** expected source, docs, frozen fixtures and small JSON evidence. Preserve all previous history. Commit on the feature branch, push that branch, open a PR targeting main, and wait for green CI. Do not claim CI passed for v5 until it actually does. No direct push to `main`. No new production-performance claims, credentials or live SDK/Cortex/Streamlit work. Once merged, freeze MarketTrace and move to TransGIS.
