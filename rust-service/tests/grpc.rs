use markettrace_engine::{replay, EventEnvelope, ReplayRecord};
use markettrace_service::{delivery, grpc_service, start, wire};
use tokio::net::TcpListener;
use tokio::sync::{mpsc, oneshot};
use tokio_stream::wrappers::{ReceiverStream, TcpListenerStream};
use tonic::{transport::Server, Code};

const RUN_ID: &str = "run_incident_damaged_s303";

async fn server() -> (
    String,
    oneshot::Sender<()>,
    tokio::task::JoinHandle<Result<(), tonic::transport::Error>>,
) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let (stop, stopped) = oneshot::channel();
    let task = tokio::spawn(
        Server::builder()
            .add_service(grpc_service())
            .serve_with_incoming_shutdown(TcpListenerStream::new(listener), async {
                let _ = stopped.await;
            }),
    );
    (format!("http://{address}"), stop, task)
}

fn events() -> Vec<EventEnvelope> {
    serde_json::from_str(include_str!("../../fixtures/incident_damaged.json")).unwrap()
}

async fn replay_session(address: String, events: Vec<EventEnvelope>) -> Vec<ReplayRecord> {
    let mut client = wire::replay_service_client::ReplayServiceClient::connect(address)
        .await
        .unwrap();
    let (tx, rx) = mpsc::channel(2);
    tx.send(start(RUN_ID)).await.unwrap();
    let mut responses = client
        .replay(ReceiverStream::new(rx))
        .await
        .unwrap()
        .into_inner();
    let mut got = Vec::new();
    // Request and response are explicitly interleaved; session processing does not wait
    // for EOF, buffer the whole fixture, or reorder deliveries.
    for (index, event) in events.iter().enumerate() {
        tx.send(delivery(event).unwrap()).await.unwrap();
        let message = responses.message().await.unwrap().unwrap();
        assert_eq!(message.ordinal, index as u64 + 1);
        got.push(serde_json::from_slice(&message.record_json).unwrap());
    }
    drop(tx);
    assert!(responses.message().await.unwrap().is_none());
    got
}

#[tokio::test]
async fn live_replay_matches_engine_and_isolates_concurrent_sessions() {
    let (address, stop, server_task) = server().await;
    let data = events();
    let expected = replay(&data, "BTC-USD");
    let (a, b) = tokio::join!(
        replay_session(address.clone(), data.clone()),
        replay_session(address, data)
    );
    assert_eq!(a, expected);
    assert_eq!(b, expected);
    stop.send(()).unwrap();
    server_task.await.unwrap().unwrap();
}

#[tokio::test]
async fn invalid_payload_and_run_mismatch_are_not_replay_decisions() {
    let (address, stop, server_task) = server().await;
    let mut client = wire::replay_service_client::ReplayServiceClient::connect(address.clone())
        .await
        .unwrap();
    let bad = wire::ReplayRequest {
        frame: Some(wire::replay_request::Frame::Event(wire::Event {
            envelope_json: b"{broken".to_vec(),
        })),
    };
    let mut responses = client
        .replay(tokio_stream::iter(vec![start(RUN_ID), bad]))
        .await
        .unwrap()
        .into_inner();
    assert_eq!(
        responses.message().await.unwrap_err().code(),
        Code::InvalidArgument
    );
    let data = events();
    let mut responses = client
        .replay(tokio_stream::iter(vec![
            start("wrong"),
            delivery(&data[0]).unwrap(),
        ]))
        .await
        .unwrap()
        .into_inner();
    assert_eq!(
        responses.message().await.unwrap_err().code(),
        Code::InvalidArgument
    );
    let mut responses = client
        .replay(tokio_stream::iter(vec![delivery(&data[0]).unwrap()]))
        .await
        .unwrap()
        .into_inner();
    assert_eq!(
        responses.message().await.unwrap_err().code(),
        Code::InvalidArgument
    );
    let expected = replay(&data, "BTC-USD");
    assert_eq!(replay_session(address, data).await, expected);
    drop(client);
    stop.send(()).unwrap();
    server_task.await.unwrap().unwrap();
}

#[tokio::test]
async fn oversized_and_duplicate_start_are_rejected() {
    let (address, stop, server_task) = server().await;
    let mut client = wire::replay_service_client::ReplayServiceClient::connect(address)
        .await
        .unwrap();
    let oversized = wire::ReplayRequest {
        frame: Some(wire::replay_request::Frame::Event(wire::Event {
            envelope_json: vec![b' '; markettrace_service::MAX_EVENT_BYTES + 1],
        })),
    };
    let mut responses = client
        .replay(tokio_stream::iter(vec![start(RUN_ID), oversized]))
        .await
        .unwrap()
        .into_inner();
    assert_eq!(
        responses.message().await.unwrap_err().code(),
        Code::ResourceExhausted
    );
    let mut responses = client
        .replay(tokio_stream::iter(vec![start(RUN_ID), start(RUN_ID)]))
        .await
        .unwrap()
        .into_inner();
    assert_eq!(
        responses.message().await.unwrap_err().code(),
        Code::InvalidArgument
    );
    drop(client);
    stop.send(()).unwrap();
    server_task.await.unwrap().unwrap();
}
