use criterion::{black_box, criterion_group, criterion_main, BenchmarkId, Criterion, Throughput};
use markettrace_engine::{replay, EventEnvelope};
use std::{fs, path::PathBuf};

fn run(c: &mut Criterion) {
    let dir = std::env::var_os("MARKETTRACE_BENCH_FIXTURES")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("runs/fixtures"));
    let mut group = c.benchmark_group("rust_replay_in_memory");
    for name in ["clean_10000", "faulted_10000", "clean_100000", "faulted_100000"] {
        let bytes = fs::read(dir.join(format!("{name}.json")))
            .expect("generate synthetic fixtures with benchmarks/workloads.py first");
        let events: Vec<EventEnvelope> = serde_json::from_slice(&bytes).expect("fixture contract");
        assert!(!events.is_empty());
        assert_eq!(replay(&events, "BTC-USD").len(), events.len());
        group.throughput(Throughput::Elements(events.len() as u64));
        group.bench_with_input(BenchmarkId::new("replay", name), &events, |b, ev| {
            b.iter(|| black_box(replay(black_box(ev), "BTC-USD")));
        });
    }
    group.finish();
}
criterion_group!(benches, run);
criterion_main!(benches);
