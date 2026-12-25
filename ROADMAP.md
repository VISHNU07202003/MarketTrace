# MarketTrace roadmap (reviewed 2026-12-25)

| Stage | State | Next gate |
|---|---|---|
| Deterministic oracle and fixtures | Offline verified | Add genuinely distinct fault schedule and adversarial hand-worked cases |
| C++20 baseline and independent Rust replay | Offline verified on seven synthetic fixture pairs | Define real feed snapshot/sequence semantics before any adapter |
| Tokio / Tonic gRPC | Local streaming transport implemented and tested | Production authentication, network limits and deployment are out of scope |
| SQLite historical metrics | Offline verified for incident contract | Add lineage/source hashes and independent SQL/book checks |
| DepGraph and dashboard | Local prototype | Persist verified recomputation revisions and benchmark selective work |
| Snowflake warehouse | Live Rust demo verified: 104+104 loaded rows, 98/98 windows match | Automated cloud loading and production data integration remain open |
| Live feed | Not implemented | Verify exchange protocol and capture terms, then bounded capture |
| Performance evidence | Reproducible Criterion and paired release-mode CLI benchmark harness | Repeat on dedicated hardware before production performance claims |
| Publication | Original GitHub main preserved; v2 isolated candidate | Review changes before merging to main |

The original `project.md` is the phase blueprint; its acceptance gates are not proof that a phase passed.
