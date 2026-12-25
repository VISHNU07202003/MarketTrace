use markettrace_engine::*;
use std::{fs, path::PathBuf};

fn fixture(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../fixtures")
        .join(name)
}

#[test]
fn all_seven_golden_fixtures_match_exactly() {
    let pairs = [
        ("clean_run.json", "expected_clean_metrics.json"),
        ("faulted_run.json", "expected_faulted_metrics.json"),
        (
            "holdout_clean_run.json",
            "expected_holdout_clean_metrics.json",
        ),
        (
            "holdout_faulted_run.json",
            "expected_holdout_faulted_metrics.json",
        ),
        (
            "incident_clean.json",
            "expected_incident_clean_metrics.json",
        ),
        (
            "incident_damaged.json",
            "expected_incident_damaged_metrics.json",
        ),
        (
            "incident_repaired.json",
            "expected_incident_repaired_metrics.json",
        ),
    ];
    let mut count = 0;
    for (input, expected) in pairs {
        let events: Vec<EventEnvelope> =
            serde_json::from_slice(&fs::read(fixture(input)).unwrap()).unwrap();
        let expected: Vec<ReplayRecord> =
            serde_json::from_slice(&fs::read(fixture(expected)).unwrap()).unwrap();
        let actual = replay(&events, "BTC-USD");
        assert_eq!(actual.len(), expected.len(), "{input}");
        for (index, (actual, expected)) in actual.iter().zip(&expected).enumerate() {
            assert_eq!(actual, expected, "{input} record {index}");
        }
        assert_eq!(replay(&events, "BTC-USD"), actual, "repeat {input}");
        count += actual.len();
    }
    assert_eq!(count, 774);
}

fn event(
    kind: MessageKind,
    side: Side,
    price: i64,
    size: i64,
    seq: Option<i64>,
    time: i64,
) -> EventEnvelope {
    EventEnvelope {
        run_id: "test".into(),
        delivery_id: format!("{kind:?}-{side:?}-{price}-{time}"),
        source: "test".into(),
        source_session: "session".into(),
        instrument: "BTC-USD".into(),
        message_kind: kind,
        provider_event_id: None,
        provider_sequence: seq,
        provider_time_ns: None,
        receive_time_ns: time,
        replay_time_ns: time,
        side,
        price_ticks: price,
        size_units: size,
        payload_hash: "test".into(),
    }
}

fn seeded(sequence: i64, time: i64) -> OrderBook {
    let mut book = OrderBook::new("BTC-USD");
    book.process(&event(
        MessageKind::Snapshot,
        Side::None,
        0,
        0,
        Some(sequence),
        time,
    ));
    book.process(&event(
        MessageKind::Snapshot,
        Side::Bid,
        100,
        1,
        Some(sequence),
        time,
    ));
    let record = book.process(&event(
        MessageKind::Snapshot,
        Side::Ask,
        103,
        1,
        Some(sequence),
        time,
    ));
    assert_eq!(record.metrics.midpoint_ticks, Some(101));
    assert_eq!(record.metrics.midpoint_half_ticks, Some(203));
    assert_eq!(record.metrics.spread_ticks, Some(3));
    book
}

#[test]
fn strict_structural_parsing() {
    let good = event(MessageKind::Update, Side::Bid, 100, 1, None, 0);
    let good_json = serde_json::to_value(&good).unwrap();
    for (key, bad) in [
        ("message_kind", serde_json::json!("UNKNOWN")),
        ("side", serde_json::json!("invalid")),
        ("price_ticks", serde_json::json!(1.25)),
        ("receive_time_ns", serde_json::json!("1")),
        ("size_units", serde_json::json!(u64::MAX)),
    ] {
        let mut obj = good_json.clone();
        obj[key] = bad;
        assert!(
            serde_json::from_value::<EventEnvelope>(obj).is_err(),
            "{key}"
        );
    }
    let mut missing = good_json.clone();
    missing.as_object_mut().unwrap().remove("delivery_id");
    assert!(serde_json::from_value::<EventEnvelope>(missing).is_err());
    let mut missing_optional = good_json.clone();
    missing_optional
        .as_object_mut()
        .unwrap()
        .remove("provider_sequence");
    assert!(serde_json::from_value::<EventEnvelope>(missing_optional).is_ok());
    let mut unknown = good_json;
    unknown["typo"] = serde_json::json!(1);
    assert!(serde_json::from_value::<EventEnvelope>(unknown).is_err());
    for input in ["null", "{}", "", "[1]", "[null]"] {
        assert!(serde_json::from_str::<Vec<EventEnvelope>>(input).is_err());
    }
    assert!(replay(&[], "BTC-USD").is_empty());
}

#[test]
fn gap_requires_authoritative_recovery_and_rejects_crossed_or_negative_updates() {
    let mut book = seeded(10, 1);
    for (seq, code) in [
        (10, DecisionCode::DroppedDuplicate),
        (12, DecisionCode::RejectedOutOfSequence),
        (11, DecisionCode::RejectedOutOfSequence),
    ] {
        let result = book.process(&event(MessageKind::Update, Side::Bid, 101, 1, Some(seq), 2));
        assert_eq!(result.decision.code, code);
        assert_eq!(result.metrics.best_bid_ticks, Some(100));
    }
    assert_eq!(book.state(), QualityState::Incomplete);
    assert_eq!(book.metrics().midpoint_ticks, None);
    for (side, price) in [(Side::None, 0), (Side::Bid, 90), (Side::Ask, 95)] {
        assert_eq!(
            book.process(&event(
                MessageKind::Snapshot,
                side,
                price,
                if price > 0 { 1 } else { 0 },
                Some(20),
                3
            ))
            .decision
            .code,
            DecisionCode::Accepted
        );
    }
    assert_eq!(book.state(), QualityState::Valid);
    assert_eq!(book.metrics().midpoint_half_ticks, Some(185));

    for (side, price, size, code) in [
        (Side::Bid, 103, 1, DecisionCode::RejectedInvalidPrice),
        (Side::Ask, 0, 1, DecisionCode::RejectedInvalidPrice),
        (Side::Bid, 100, -1, DecisionCode::RejectedInvalidSize),
        (Side::None, 100, 1, DecisionCode::RejectedUnknownSide),
    ] {
        let mut book = seeded(10, 1);
        let result = book.process(&event(MessageKind::Update, side, price, size, Some(11), 2));
        assert_eq!(result.decision.code, code);
        assert_eq!(
            result.decision.resulting_book_state,
            QualityState::Incomplete
        );
        assert_eq!(result.metrics.best_bid_ticks, Some(100));
        assert_eq!(result.metrics.best_ask_ticks, Some(103));
        assert_eq!(result.metrics.midpoint_ticks, None);
    }
}

#[test]
fn timer_exact_threshold_and_zero_timestamp_then_fresh_update() {
    let mut book = seeded(10, 0);
    for (time, state) in [
        (5_000_000_000, QualityState::Valid),
        (5_000_000_001, QualityState::Stale),
    ] {
        let result = book.process(&event(MessageKind::Timer, Side::None, 0, 0, None, time));
        assert_eq!(result.decision.code, DecisionCode::Accepted);
        assert_eq!(result.decision.resulting_book_state, state);
    }
    assert_eq!(book.metrics().midpoint_ticks, None);
    let result = book.process(&event(
        MessageKind::Update,
        Side::Ask,
        103,
        2,
        Some(11),
        5_000_000_002,
    ));
    assert_eq!(result.decision.resulting_book_state, QualityState::Valid);
    assert_eq!(result.metrics.midpoint_half_ticks, Some(203));
}

#[test]
fn extreme_sequences_ticks_and_timestamps_never_overflow() {
    let mut book = OrderBook::new("BTC-USD");
    let high = i64::MAX;
    book.process(&event(
        MessageKind::Snapshot,
        Side::Bid,
        high - 1,
        1,
        Some(high),
        i64::MIN,
    ));
    let r = book.process(&event(
        MessageKind::Snapshot,
        Side::Ask,
        high,
        1,
        Some(high),
        i64::MIN,
    ));
    assert_eq!(r.metrics.midpoint_ticks, Some(high - 1));
    assert_eq!(
        r.metrics.midpoint_half_ticks,
        Some(i128::from(high) * 2 - 1)
    );
    assert_eq!(r.metrics.spread_ticks, Some(1));
    let json = serde_json::to_string(&r).unwrap();
    assert!(json.contains("18446744073709551613"));
    assert_eq!(serde_json::from_str::<ReplayRecord>(&json).unwrap(), r);
    let duplicate = book.process(&event(
        MessageKind::Update,
        Side::Bid,
        high - 1,
        1,
        Some(high),
        0,
    ));
    assert_eq!(duplicate.decision.code, DecisionCode::DroppedDuplicate);
    let timer = book.process(&event(MessageKind::Timer, Side::None, 0, 0, None, high));
    assert_eq!(timer.decision.resulting_book_state, QualityState::Stale);
    assert!(timer.decision.reason.contains("18446744073709551615"));
    let mut book = seeded(i64::MIN, 1);
    let gap = book.process(&event(
        MessageKind::Update,
        Side::Bid,
        101,
        1,
        Some(high),
        2,
    ));
    assert_eq!(gap.decision.code, DecisionCode::RejectedOutOfSequence);
}

#[test]
fn reset_without_sequence_clears_old_baseline_and_wrong_instrument_is_nonmutating() {
    let mut book = seeded(100, 1);
    let mut foreign = event(MessageKind::Update, Side::Bid, 101, 1, Some(101), 2);
    foreign.instrument = "ETH-USD".into();
    let result = book.process(&foreign);
    assert_eq!(result.decision.code, DecisionCode::RejectedUnknownSide);
    assert_eq!(result.decision.resulting_book_state, QualityState::Valid);
    assert_eq!(result.metrics.best_bid_ticks, Some(100));
    for (side, price, size) in [(Side::None, 0, 0), (Side::Bid, 100, 1), (Side::Ask, 103, 1)] {
        book.process(&event(MessageKind::Snapshot, side, price, size, None, 2));
    }
    assert_eq!(
        book.process(&event(MessageKind::Update, Side::Bid, 101, 1, Some(1), 3))
            .decision
            .code,
        DecisionCode::Accepted
    );
    let r = book.process(&event(MessageKind::Update, Side::Ask, 103, 0, Some(2), 4));
    assert!(r.metrics.is_empty);
    assert_eq!(r.decision.resulting_book_state, QualityState::Incomplete);
}

#[test]
fn cli_empty_and_bad_input() {
    let exe = env!("CARGO_BIN_EXE_markettrace-rs");
    // Unique temp directory avoids shared workspace changes and parallel-test races.
    let dir = std::env::temp_dir().join(format!("markettrace-rs-test-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let input = dir.join("empty.json");
    let result = dir.join("nested/output.json");
    fs::write(&input, "[]").unwrap();
    let out = std::process::Command::new(exe)
        .arg(&input)
        .arg("--output")
        .arg(&result)
        .output()
        .unwrap();
    assert!(out.status.success(), "{:?}", out);
    assert_eq!(fs::read_to_string(result).unwrap().trim(), "[]");
    fs::write(&input, "{}").unwrap();
    let out = std::process::Command::new(exe)
        .arg(&input)
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("Invalid fixture"));
    assert!(!std::process::Command::new(exe)
        .arg("--output")
        .output()
        .unwrap()
        .status
        .success());
    fs::remove_dir_all(dir).unwrap();
}
