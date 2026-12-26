"""Hand-specified scenario family; no FixtureGenerator or oracle used to set truth.

Each row carries expected decision, resulting state and top-of-book explicitly.
The regular tails vary bid/ask prices and include enough observations to verify
that warehouse volatility resumes only after a complete valid window.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "structural_holdout"
GAP = "REJECTED_OUT_OF_SEQUENCE"
CROSS = "REJECTED_INVALID_PRICE"
DUP = "DROPPED_DUPLICATE"
OK = "ACCEPTED"
V, I = "VALID", "INCOMPLETE"
NS = 1_000_000_000


class Scenario:
    def __init__(self, name, bid=6000000, ask=6001000):
        self.name, self.bid, self.ask = name, bid, ask
        self.rows, self.expected = [], []
        self.time = 1_701_000_000_000_000_000

    def row(self, label, seq, kind, side, price, size, expected_code,
            state, bid, ask, *, session="A", dt=NS):
        self.time += dt
        delivery = f"{self.name}_{len(self.rows)+1:03d}"
        event = dict(run_id="structural_"+self.name, delivery_id=delivery,
                     source="synthetic_structural_holdout", source_session=session,
                     instrument="BTC-USD", message_kind=kind, provider_sequence=seq,
                     receive_time_ns=self.time, replay_time_ns=self.time,
                     side=side, price_ticks=price, size_units=size,
                     payload_hash=hashlib.sha256(delivery.encode()).hexdigest()[:16])
        valid = state == V and bid is not None and ask is not None
        mid2 = bid + ask if valid else None
        self.rows.append(event)
        self.expected.append(dict(delivery_id=delivery, checkpoint=label,
            decision=dict(delivery_id=delivery, code=expected_code,
                          decision_time_ns=self.time, resulting_book_state=state),
            metrics=dict(best_bid_ticks=bid, best_ask_ticks=ask,
                         midpoint_ticks=mid2 // 2 if valid else None,
                         midpoint_half_ticks=mid2, spread_ticks=ask-bid if valid else None,
                         is_crossed=False, is_empty=bid is None or ask is None)))

    def snapshot(self, seq, bid, ask, session="A"):
        self.bid, self.ask = bid, ask
        self.row("authoritative reset", seq, "SNAPSHOT", "NONE", 0, 0,
                 OK, I, None, None, session=session)
        self.row("snapshot bid only", seq, "SNAPSHOT", "BID", bid, 10,
                 OK, I, bid, None, session=session, dt=1_000_000)
        self.row("snapshot ask restores current book", seq, "SNAPSHOT", "ASK", ask, 10,
                 OK, V, bid, ask, session=session, dt=1_000_000)

    def update(self, label, seq, code, state, *, session="A", side="BID", price=None):
        price = self.bid if price is None else price
        self.row(label, seq, "UPDATE", side, price, 25, code, state,
                 self.bid, self.ask, session=session)

    def tail(self, seq, session="A", count=14):
        # Each update introduces a new, slightly higher best bid. No oracle.
        for i in range(count):
            self.bid += (i % 3) + 1
            self.update("valid tail higher bid", seq+i, OK, V,
                        price=self.bid, session=session)


def scenarios():
    a = Scenario("burst")
    a.snapshot(1000, a.bid, a.ask)
    a.update("contiguous update", 1001, OK, V)
    a.update("three missing messages", 1005, GAP, I)
    a.update("second gap while incomplete", 1009, GAP, I)
    a.update("late missing sequence cannot heal history", 1002, GAP, I)
    a.update("late arrival again", 1003, GAP, I)
    a.snapshot(1010, 6000200, 6001300)
    a.tail(1011)
    a.update("duplicate after recovery", 1024, DUP, V)
    a.update("new independent gap", 1028, GAP, I)
    a.snapshot(1030, 6000300, 6001800)
    a.tail(1031)

    b = Scenario("restart")
    b.snapshot(900, b.bid, b.ask)
    b.update("contiguous before restart", 901, OK, V)
    b.update("restart discontinuity", 950, GAP, I, session="B")
    b.snapshot(950, 6000050, 6001075, "B")
    b.update("second restart immediately after full snapshot", 990, GAP, I, session="C")
    b.snapshot(990, 6000080, 6001100, "C")
    b.update("old sequence dropped after recovery", 951, DUP, V, session="B")
    b.tail(991, "C")

    c = Scenario("cross")
    c.snapshot(500, c.bid, c.ask)
    c.update("bid equal to ask would cross", 501, CROSS, I, price=c.ask)
    c.update("valid-looking update blocked", 502, GAP, I)
    c.snapshot(510, 6000020, 6001200)
    c.update("ask below bid would cross", 511, CROSS, I, side="ASK", price=c.bid-1)
    c.update("late sequence blocked after crossed update", 510, GAP, I)
    c.snapshot(520, 6000030, 6001400)
    c.tail(521)
    return (a, b, c)


def freeze(path=ROOT):
    path.mkdir(parents=True, exist_ok=True)
    for scenario in scenarios():
        for suffix, value in (("events", scenario.rows), ("expected", scenario.expected)):
            target = path / f"{scenario.name}_{suffix}.json"
            target.write_text(json.dumps(value, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    freeze()
