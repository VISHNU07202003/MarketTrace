//! Bounded offline loopback benchmark; each repetition is a fresh independent stream.
use markettrace_engine::{replay, EventEnvelope, ReplayRecord};
use markettrace_service::{delivery, grpc_service, start, wire, MAX_EVENTS};
use serde_json::{json, Value};
use std::{env, error::Error, fs, time::Instant};
use tokio::{
    net::TcpListener,
    sync::{mpsc, oneshot},
};
use tokio_stream::{
    wrappers::{ReceiverStream, TcpListenerStream},
    StreamExt,
};
use tonic::transport::Server;

fn quantile(sorted: &[u64], p: usize) -> u64 {
    sorted[(p * sorted.len()).div_ceil(100) - 1]
}

async fn measure(
    endpoint: &str,
    events: &[EventEnvelope],
    expected: &[ReplayRecord],
    window: usize,
) -> Result<Value, Box<dyn Error>> {
    let channel = tonic::transport::Endpoint::from_shared(endpoint.to_owned())?
        .tcp_nodelay(true)
        .connect()
        .await?;
    let mut client = wire::replay_service_client::ReplayServiceClient::new(channel);
    let (tx, rx) = mpsc::channel(window);
    let total_start = Instant::now();
    tx.send(start(events[0].run_id.clone())).await?;
    let mut stream = client.replay(ReceiverStream::new(rx)).await?.into_inner();
    let mut latency = Vec::with_capacity(events.len());
    // Batch, then drain: bounded inflight count, FIFO response and no unbounded queue.
    // Window 1 is sequential round-trip, larger windows include client/transport queuing.
    for (index, chunk) in events.chunks(window).enumerate() {
        let offset = index * window;
        let mut submitted = Vec::with_capacity(chunk.len());
        for event in chunk {
            submitted.push(Instant::now());
            tx.send(delivery(event)?).await?;
        }
        for (i, instant) in submitted.into_iter().enumerate() {
            let response = stream.message().await?.ok_or("early stream EOF")?;
            // Stop event latency clock when the complete response becomes available to client.
            latency.push(instant.elapsed().as_nanos().try_into()?);
            let ordinal = offset + i;
            let record: ReplayRecord = serde_json::from_slice(&response.record_json)?;
            if response.ordinal != ordinal as u64 + 1 || record != expected[ordinal] {
                return Err(format!("exact parity failure at ordinal {}", ordinal + 1).into());
            }
        }
    }
    drop(tx);
    if stream.message().await?.is_some() {
        return Err("unexpected trailing response".into());
    }
    let elapsed = total_start.elapsed().as_secs_f64();
    latency.sort_unstable();
    Ok(json!({
        "events": events.len(), "wall_seconds": elapsed,
        "deliveries_per_second": events.len() as f64 / elapsed,
        "p50_client_latency_ns": quantile(&latency, 50),
        "p95_client_latency_ns": quantile(&latency, 95),
        "p99_client_latency_ns": quantile(&latency, 99),
        "min_client_latency_ns": latency[0], "max_client_latency_ns": latency[latency.len()-1],
        "all_records_exact": true
    }))
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = env::args().skip(1).collect();
    if args.len() != 5 {
        return Err("usage: benchmark FIXTURE.json REPETITIONS WARMUPS WINDOW OUTPUT.json".into());
    }
    let repetitions: usize = args[1].parse()?;
    let warmups: usize = args[2].parse()?;
    let window: usize = args[3].parse()?;
    if repetitions == 0 || repetitions > 100 || warmups > 10 || window == 0 || window > 32 {
        return Err("repetitions must be 1..100, warmups 0..10, window 1..32".into());
    }
    let events: Vec<EventEnvelope> = serde_json::from_slice(&fs::read(&args[0])?)?;
    if events.is_empty()
        || events.len() as u64 > MAX_EVENTS
        || events
            .iter()
            .any(|event| event.run_id != events[0].run_id || event.instrument != "BTC-USD")
    {
        return Err("nonempty BTC-USD single-run fixture, at most 100k events required".into());
    }
    let expected = replay(&events, "BTC-USD");
    let listener = TcpListener::bind("127.0.0.1:0").await?;
    let endpoint = format!("http://{}", listener.local_addr()?);
    let (stop, stopped) = oneshot::channel();
    let server = tokio::spawn(
        Server::builder()
            .add_service(grpc_service())
            .serve_with_incoming_shutdown(
                TcpListenerStream::new(listener).map(|socket| {
                    let socket = socket?;
                    socket.set_nodelay(true)?;
                    Ok::<_, std::io::Error>(socket)
                }),
                async {
                    let _ = stopped.await;
                },
            ),
    );
    let mut samples = Vec::new();
    for i in 0..warmups + repetitions {
        let sample = measure(&endpoint, &events, &expected, window).await?;
        eprintln!("stream {}: {}", i + 1, sample);
        if i >= warmups {
            samples.push(sample);
        }
    }
    stop.send(()).map_err(|_| "server stopped prematurely")?;
    server.await??;
    // Aggregate throughput is measured work / sum of measured streams.
    let wall: f64 = samples
        .iter()
        .map(|s| s["wall_seconds"].as_f64().unwrap())
        .sum();
    let total = events.len() * repetitions;
    let report = json!({
        "schema": 1, "fixture": args[0], "repetitions": repetitions, "warmups": warmups,
        "window": window, "measured_events": total, "aggregate_deliveries_per_second": total as f64 / wall,
        "scope": "real local TCP with TCP_NODELAY enabled at both ends, same process server/client Tokio runtime; fresh independent RPC per sample; elapsed includes Start, serialization, exact parity validation, EOF but not connection, fixture decode, oracle replay, or latency sorting",
        "latency_scope": "per delivery, before client JSON serialization/send to complete receipt; includes waiting for previous response checks; closed-loop batch, not scheduled exchange load",
        "input": "synthetic deterministic", "platform": format!("{} {}", env::consts::OS, env::consts::ARCH),
        "logical_cpus": std::thread::available_parallelism()?.get(),
        "samples": samples, "all_records_exact": true
    });
    fs::write(&args[4], serde_json::to_vec_pretty(&report)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn nearest_rank_includes_maximum() {
        assert_eq!(quantile(&[1, 2, 3, 4], 50), 2);
        assert_eq!(quantile(&[1, 2, 3, 4], 99), 4);
    }
}
