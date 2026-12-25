//! Deterministic integer-scaled market-data replay.
//!
//! Decisions follow the Python oracle's reason text and the shared C++/Python
//! code, quality, and metric contract. No sorting or speculative gap recovery.
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum MessageKind {
    Snapshot,
    Update,
    Timer,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum Side {
    None,
    Bid,
    Ask,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum DecisionCode {
    Accepted,
    RejectedInvalidPrice,
    RejectedInvalidSize,
    RejectedUnknownSide,
    RejectedOutOfSequence,
    DroppedDuplicate,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum QualityState {
    Valid,
    Stale,
    Incomplete,
    Blocked,
    Recomputing,
}

/// Required fields must be present with correct types; optional provider
/// metadata may be omitted or null. Unknown keys and enum strings are errors.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EventEnvelope {
    pub run_id: String,
    pub delivery_id: String,
    pub source: String,
    pub source_session: String,
    pub instrument: String,
    pub message_kind: MessageKind,
    pub provider_event_id: Option<String>,
    pub provider_sequence: Option<i64>,
    pub provider_time_ns: Option<i64>,
    pub receive_time_ns: i64,
    pub replay_time_ns: i64,
    pub side: Side,
    pub price_ticks: i64,
    pub size_units: i64,
    pub payload_hash: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProcessingDecision {
    pub delivery_id: String,
    pub code: DecisionCode,
    pub reason: String,
    pub decision_time_ns: i64,
    pub resulting_book_state: QualityState,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BookMetrics {
    pub best_bid_ticks: Option<i64>,
    pub best_ask_ticks: Option<i64>,
    pub midpoint_ticks: Option<i64>,
    // A sum of two positive i64 ticks can exceed i64::MAX. Preserve the exact
    // JSON integer, as in the arbitrary-precision Python reference.
    pub midpoint_half_ticks: Option<i128>,
    pub spread_ticks: Option<i64>,
    pub is_crossed: bool,
    pub is_empty: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ReplayRecord {
    pub delivery_id: String,
    pub decision: ProcessingDecision,
    pub metrics: BookMetrics,
}

pub struct OrderBook {
    instrument: String,
    state: QualityState,
    bids: BTreeMap<i64, i64>,
    asks: BTreeMap<i64, i64>,
    last_sequence: Option<i64>,
    last_update_time_ns: Option<i64>,
}

impl OrderBook {
    pub const FRESHNESS_TIMEOUT_NS: i64 = 5_000_000_000;

    pub fn new(instrument: &str) -> Self {
        Self {
            instrument: instrument.to_owned(),
            state: QualityState::Incomplete,
            bids: BTreeMap::new(),
            asks: BTreeMap::new(),
            last_sequence: None,
            last_update_time_ns: None,
        }
    }

    pub fn state(&self) -> QualityState {
        self.state
    }

    pub fn process(&mut self, event: &EventEnvelope) -> ReplayRecord {
        let (code, reason) = self.apply(event);
        ReplayRecord {
            delivery_id: event.delivery_id.clone(),
            decision: ProcessingDecision {
                delivery_id: event.delivery_id.clone(),
                code,
                reason,
                decision_time_ns: event.receive_time_ns,
                resulting_book_state: self.state,
            },
            metrics: self.metrics(),
        }
    }

    fn reject(&mut self, code: DecisionCode, reason: String) -> (DecisionCode, String) {
        self.state = QualityState::Incomplete;
        (code, reason)
    }

    fn apply(&mut self, event: &EventEnvelope) -> (DecisionCode, String) {
        use DecisionCode::*;
        if event.instrument != self.instrument {
            return (
                RejectedUnknownSide,
                format!(
                    "Instrument mismatch: expected {}, got {}",
                    self.instrument, event.instrument
                ),
            );
        }

        if event.message_kind == MessageKind::Timer {
            // Widen first, avoiding overflow even at opposite i64 extremes.
            let elapsed = self
                .last_update_time_ns
                .map(|last| i128::from(event.receive_time_ns) - i128::from(last));
            if let Some(elapsed) = elapsed {
                if elapsed > i128::from(Self::FRESHNESS_TIMEOUT_NS)
                    && self.state != QualityState::Incomplete
                {
                    self.state = QualityState::Stale;
                    return (
                        Accepted,
                        format!(
                            "Staleness threshold exceeded: elapsed {}ns > {}ns",
                            elapsed,
                            Self::FRESHNESS_TIMEOUT_NS
                        ),
                    );
                }
            }
            return (Accepted, "Timer heartbeat evaluated; feed fresh".into());
        }

        let snapshot = event.message_kind == MessageKind::Snapshot;
        if snapshot && event.side == Side::None && event.price_ticks == 0 && event.size_units == 0 {
            self.bids.clear();
            self.asks.clear();
            self.state = QualityState::Incomplete;
            // A reset with missing provider sequence starts a new sequence
            // baseline (same as C++, unlike the Python oracle outside fixtures).
            self.last_sequence = event.provider_sequence;
            self.last_update_time_ns = None;
            return (Accepted, "Snapshot book reset".into());
        }
        if !snapshot {
            if self.state == QualityState::Incomplete {
                return (
                    RejectedOutOfSequence,
                    "Book is incomplete; authoritative snapshot required".into(),
                );
            }
            if let (Some(actual), Some(last)) = (event.provider_sequence, self.last_sequence) {
                // Compare before incrementing so i64::MAX is safe.
                if actual <= last {
                    return (
                        DroppedDuplicate,
                        format!("Duplicate sequence: {actual} <= {last}"),
                    );
                }
                if i128::from(actual) > i128::from(last) + 1 {
                    return self.reject(
                        RejectedOutOfSequence,
                        format!(
                            "Sequence gap: expected {}, got {actual}",
                            i128::from(last) + 1
                        ),
                    );
                }
            }
        }

        if event.price_ticks <= 0 {
            return self.reject(
                RejectedInvalidPrice,
                if snapshot {
                    format!("Snapshot price must be positive, got {}", event.price_ticks)
                } else {
                    format!("Price ticks must be positive, got {}", event.price_ticks)
                },
            );
        }
        if event.size_units < 0 {
            return self.reject(
                RejectedInvalidSize,
                if snapshot {
                    format!(
                        "Snapshot size must be non-negative, got {}",
                        event.size_units
                    )
                } else {
                    format!("Size units cannot be negative, got {}", event.size_units)
                },
            );
        }

        let crossed = event.size_units > 0
            && match event.side {
                Side::Bid => self
                    .asks
                    .keys()
                    .next()
                    .is_some_and(|&ask| event.price_ticks >= ask),
                Side::Ask => self
                    .bids
                    .keys()
                    .next_back()
                    .is_some_and(|&bid| event.price_ticks <= bid),
                Side::None => false,
            };
        if crossed {
            return self.reject(
                RejectedInvalidPrice,
                if snapshot {
                    "Snapshot level would cross the book"
                } else {
                    "Update would cross the book"
                }
                .into(),
            );
        }
        let levels = match event.side {
            Side::Bid => &mut self.bids,
            Side::Ask => &mut self.asks,
            Side::None => {
                return self.reject(
                    RejectedUnknownSide,
                    if snapshot {
                        "Snapshot side must be BID or ASK"
                    } else {
                        "Update side must be BID or ASK"
                    }
                    .into(),
                )
            }
        };
        if event.size_units == 0 {
            levels.remove(&event.price_ticks);
        } else {
            levels.insert(event.price_ticks, event.size_units);
        }

        if event.provider_sequence.is_some() {
            self.last_sequence = event.provider_sequence;
        }
        self.last_update_time_ns = Some(event.receive_time_ns);
        self.state = if self.bids.is_empty() || self.asks.is_empty() {
            QualityState::Incomplete
        } else {
            QualityState::Valid
        };
        (
            Accepted,
            if snapshot {
                "Snapshot level applied"
            } else {
                "Update applied successfully"
            }
            .into(),
        )
    }

    pub fn metrics(&self) -> BookMetrics {
        let best_bid_ticks = self.bids.keys().next_back().copied();
        let best_ask_ticks = self.asks.keys().next().copied();
        let mut metrics = BookMetrics {
            best_bid_ticks,
            best_ask_ticks,
            midpoint_ticks: None,
            midpoint_half_ticks: None,
            spread_ticks: None,
            is_crossed: false,
            is_empty: best_bid_ticks.is_none() || best_ask_ticks.is_none(),
        };
        if let (Some(bid), Some(ask)) = (best_bid_ticks, best_ask_ticks) {
            metrics.is_crossed = bid >= ask;
            if self.state == QualityState::Valid && !metrics.is_crossed {
                // Both ticks are strictly positive. Their difference and
                // average fit in i64; only the exact half-tick sum needs i128.
                let sum = i128::from(bid) + i128::from(ask);
                metrics.midpoint_ticks = Some((sum / 2) as i64);
                metrics.midpoint_half_ticks = Some(sum);
                metrics.spread_ticks = Some(ask - bid);
            }
        }
        metrics
    }
}

pub fn replay(events: &[EventEnvelope], instrument: &str) -> Vec<ReplayRecord> {
    let mut book = OrderBook::new(instrument);
    events.iter().map(|event| book.process(event)).collect()
}
