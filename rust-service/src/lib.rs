//! Local, bounded, session-isolated streaming transport for MarketTrace.
use markettrace_engine::{EventEnvelope, OrderBook};
use std::sync::Arc;
use tokio::sync::{mpsc, Semaphore};
use tokio_stream::wrappers::ReceiverStream;
use tonic::{Request, Response, Status, Streaming};

pub mod wire {
    tonic::include_proto!("markettrace.v1");
}

use wire::replay_request::Frame;
use wire::replay_service_server::{ReplayService, ReplayServiceServer};
use wire::{ReplayRequest, ReplayResponse};

pub const MAX_MESSAGE_BYTES: usize = 256 * 1024;
pub const MAX_EVENT_BYTES: usize = 64 * 1024;
pub const MAX_EVENTS: u64 = 100_000;
pub const MAX_SESSIONS: usize = 8;
const RESPONSE_QUEUE: usize = 8;

#[derive(Clone)]
pub struct ReplayRpc {
    sessions: Arc<Semaphore>,
}

impl Default for ReplayRpc {
    fn default() -> Self {
        Self {
            sessions: Arc::new(Semaphore::new(MAX_SESSIONS)),
        }
    }
}

pub fn grpc_service() -> ReplayServiceServer<ReplayRpc> {
    ReplayServiceServer::new(ReplayRpc::default())
        .max_decoding_message_size(MAX_MESSAGE_BYTES)
        .max_encoding_message_size(MAX_MESSAGE_BYTES)
}

#[tonic::async_trait]
impl ReplayService for ReplayRpc {
    type ReplayStream = ReceiverStream<Result<ReplayResponse, Status>>;

    async fn replay(
        &self,
        request: Request<Streaming<ReplayRequest>>,
    ) -> Result<Response<Self::ReplayStream>, Status> {
        let permit =
            self.sessions.clone().try_acquire_owned().map_err(|_| {
                Status::resource_exhausted("concurrent replay session limit reached")
            })?;
        let mut incoming = request.into_inner();
        let (out, rx) = mpsc::channel(RESPONSE_QUEUE);
        tokio::spawn(async move {
            let _permit = permit;
            // The task owns the engine; no state is shared across streams.
            let result = run_session(&mut incoming, &out).await;
            if let Err(status) = result {
                let _ = out.send(Err(status)).await;
            }
        });
        Ok(Response::new(ReceiverStream::new(rx)))
    }
}

async fn run_session(
    incoming: &mut Streaming<ReplayRequest>,
    out: &mpsc::Sender<Result<ReplayResponse, Status>>,
) -> Result<(), Status> {
    // Cancellation while waiting on an idle inbound stream drops the book promptly.
    let first = tokio::select! {
        _ = out.closed() => return Ok(()),
        next = incoming.message() => next?,
    };
    let (run_id, instrument) = match first.and_then(|request| request.frame) {
        Some(Frame::Start(start))
            if !start.run_id.trim().is_empty()
                && start.run_id.len() <= 128
                && !start.instrument.trim().is_empty()
                && start.instrument.len() <= 128 =>
        {
            (start.run_id, start.instrument)
        }
        _ => return Err(Status::invalid_argument(
            "first frame must be Start with nonempty run_id and instrument (max 128 bytes each)",
        )),
    };
    let mut engine = OrderBook::new(&instrument);
    let mut ordinal = 0;
    loop {
        let next = tokio::select! {
            _ = out.closed() => return Ok(()),
            next = incoming.message() => next?,
        };
        let Some(request) = next else {
            return Ok(());
        };
        let bytes = match request.frame {
            Some(Frame::Event(event)) => event.envelope_json,
            _ => return Err(Status::invalid_argument("expected Event after Start")),
        };
        if bytes.len() > MAX_EVENT_BYTES {
            return Err(Status::resource_exhausted(
                "event payload exceeds size limit",
            ));
        }
        if ordinal >= MAX_EVENTS {
            return Err(Status::resource_exhausted(
                "delivery count exceeds session limit",
            ));
        }
        let event: EventEnvelope = serde_json::from_slice(&bytes)
            .map_err(|_| Status::invalid_argument("event payload is not a valid EventEnvelope"))?;
        if event.run_id != run_id {
            return Err(Status::invalid_argument(
                "event run_id differs from session run_id",
            ));
        }
        let record = engine.process(&event);
        let record_json = serde_json::to_vec(&record)
            .map_err(|_| Status::internal("cannot encode replay record"))?;
        if record_json.len() > MAX_MESSAGE_BYTES - 32 {
            return Err(Status::resource_exhausted(
                "replay record exceeds size limit",
            ));
        }
        ordinal += 1;
        // Backpressure: the bounded queue must drain before consuming another delivery.
        if out
            .send(Ok(ReplayResponse {
                ordinal,
                record_json,
            }))
            .await
            .is_err()
        {
            return Ok(());
        }
    }
}

pub fn start(run_id: impl Into<String>) -> ReplayRequest {
    ReplayRequest {
        frame: Some(Frame::Start(wire::Start {
            run_id: run_id.into(),
            instrument: "BTC-USD".into(),
        })),
    }
}

pub fn delivery(event: &EventEnvelope) -> Result<ReplayRequest, serde_json::Error> {
    Ok(ReplayRequest {
        frame: Some(Frame::Event(wire::Event {
            envelope_json: serde_json::to_vec(event)?,
        })),
    })
}
