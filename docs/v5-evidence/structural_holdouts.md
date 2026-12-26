# v5 structural holdout acceptance gate

The earlier seed-101 holdout varies prices and sizes but uses the same fault
positions as the development fixture. This additional family does not call the
existing generator or oracle to construct expectations. The fixed event rows and
hand-specified decision, state and best bid/ask values are frozen in
`fixtures/structural_holdout/`. Derived exact midpoint/spread fields follow the
contract; SQLite expectations are computed independently using the authored
truth rows and Python statistics.

| Scenario | Deliveries | Fault structure | Valid / incomplete volatility windows |
|---|---:|---|---:|
| burst | 44 | multiple missing sequence messages; repeated and late arrivals while incomplete; independent gap after snapshot recovery | 9 / 26 |
| restart | 27 | two session discontinuities separated by a new authoritative snapshot; earlier-session stale sequence dropped after recovery | 5 / 13 |
| cross | 27 | crossed bid at ask and crossed ask below bid; rejected prices; subsequent/late updates blocked until full snapshot | 4 / 14 |
| Total | 98 | three structurally different schedules | 18 / 53 |

These are bounded **synthetic contract tests**, not provider-independent
real market tests. Session labels alone are not treated as restart detection:
the restart cases deliberately jump sequence numbers. Old-sequence processing
after recovery follows the existing duplicate contract. A fresh snapshot
restores the current book, not historically missing messages; volatility
resumes only with 11 consecutive valid one-second update samples.

Regenerate frozen files only when intentionally changing the test specification:

    python -m reference.structural_holdout

Run the Python+SQLite gate (no credentials):

    python scripts/verify_structural_holdouts.py

Run the full gate (paths are the built executables for your platform):

    python scripts/verify_structural_holdouts.py --cpp build/markettrace_cli --rust rust-engine/target/release/markettrace-rs --require-both

Every engine output is compared on all deterministic quote fields, decisions,
delivery identities and times, with nonempty diagnostic reasons. For each engine
the actual SQLite loader, checkpoint population, and analytical calculations are
checked against independently computed expected status, numeric values, exact
timestamps and evidence-delivery lineage for all 267 output analytical rows.
Volatility compares within rel_tol=1e-8 and abs_tol=1e-15; all other fields are
exact. The negative cases use explicit snapshots and do not rewrite any earlier
event or decision.

This gate is separate from v4's recorded Snowflake validation; it makes no new
Snowflake, real exchange, production latency, or cloud cost claim.
