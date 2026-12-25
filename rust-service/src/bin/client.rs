use markettrace_engine::EventEnvelope;
use markettrace_service::{delivery, start, wire::replay_service_client::ReplayServiceClient};
use std::io::{self, Write};

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let path = args
        .next()
        .ok_or("usage: client FIXTURE.json RUN_ID [http://127.0.0.1:50051]")?;
    let run_id = args.next().ok_or("RUN_ID is required")?;
    let endpoint = args
        .next()
        .unwrap_or_else(|| "http://127.0.0.1:50051".into());
    let events: Vec<EventEnvelope> = serde_json::from_slice(&std::fs::read(path)?)?;
    let frames = std::iter::once(Ok(start(run_id)))
        .chain(events.iter().map(delivery))
        .collect::<Result<Vec<_>, _>>()?;
    let mut client = ReplayServiceClient::connect(endpoint).await?;
    let mut records = client
        .replay(tokio_stream::iter(frames))
        .await?
        .into_inner();
    let mut expected_ordinal = 1;
    let stdout = io::stdout();
    let mut out = stdout.lock();
    while let Some(record) = records.message().await? {
        if record.ordinal != expected_ordinal {
            return Err("server returned an unexpected delivery ordinal".into());
        }
        out.write_all(&record.record_json)?;
        out.write_all(b"\n")?;
        expected_ordinal += 1;
    }
    if expected_ordinal - 1 != events.len() as u64 {
        return Err("server stream ended before all deliveries were acknowledged".into());
    }
    Ok(())
}
