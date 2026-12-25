# MarketTrace 2.0 task checklist

Scope: finish the agreed Rust/Tokio/gRPC/Criterion upgrade while preserving the C++20 baseline, Python oracle, SQLite/DepGraph/dashboard, and Snowflake verification work. Base commit: `ca7d9f2` on the original repository. The local December Snowflake parity patch is carried forward.

| Task | Acceptance gate | Status |
|---|---|---|
| 1. Existing baseline audit | Verify original upstream, inspect prior changes, run Python and C++ baseline tests | Complete: 35 original + 5 integration/evidence tests; 2 C++ Debug suites |
| 2. Independent Rust engine | Typed event validation, deterministic arrival-order replay, same decision and metric results across fixtures, CLI export | Complete: 774/774 exact Python records; C++ fields match except reason wording |
| 3. Fault coverage | Missing/duplicate/malformed events, cross-book rejection, stale timer, snapshot recovery, integer edge cases | Complete: 7 Rust integration tests |
| 4. Tokio/Tonic streaming | Real loopback streaming RPC, isolated book per request, bounded queues/order/errors, fixture comparison | Complete: 3 real TCP tests; 104 CLI/gRPC records identical |
| 5. Warehouse and dashboard | Both engines export clean/damaged/repaired branches, verified source label and same SQLite metrics/API | Complete: both 104 records, 306 analytics rows and 59 valid/39 incomplete volatility windows |
| 5a. React dashboard | Build actual React frontend against existing HTTP API; preserve legacy UI | Complete: Vite build and real Chromium smoke; 104 damaged, 105 clean, 99 recovery rows/20 affected; exact ns and mobile check |
| 6. Benchmark | Rust Criterion in-memory replay plus paired optimized CLI wall time and peak RSS; store raw measurements and disclose methodology | Complete: 176 CLI runs, 24 standalone RSS runs, 400 Criterion samples; raw data in benchmarks/results |
| 7. Reproducibility | Lockfiles, CI gates, run instructions, actual test results | Local checks passed; CI workflow prepared, hosted CI not yet observed |
| 8. Live Snowflake parity | Genuine Snowsight CSV of all 98 windows and read-only verifier | Complete: new isolated demo; 104+104 input/output rows, 4/4 incident states, 98/98 volatility windows match; warehouse suspended |

Not in the agreed v2 migration scope: a live market feed, production TLS/auth/service deployment, automated Snowflake loading, or claim of minimal recomputation. No real trading data or high-frequency trading claims.
