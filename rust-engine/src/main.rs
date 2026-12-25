use markettrace_engine::{replay, DecisionCode, EventEnvelope};
use std::{
    error::Error,
    fs,
    io::{self, BufWriter, Write},
    path::PathBuf,
};

fn run() -> Result<(), Box<dyn Error>> {
    let mut fixture = None;
    let mut output = None;
    let mut args = std::env::args_os().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--output" && output.is_none() {
            let path = args.next().ok_or("Missing path after --output")?;
            if path == "--output" || path == "--help" || path == "-h" {
                return Err("Missing path after --output".into());
            }
            output = Some(PathBuf::from(path));
        } else if arg == "--help" || arg == "-h" {
            println!("Usage: markettrace-rs [fixture.json] [--output result.json]");
            return Ok(());
        } else if fixture.is_none() && !arg.to_string_lossy().starts_with('-') {
            fixture = Some(PathBuf::from(arg));
        } else {
            return Err("Usage: markettrace-rs [fixture.json] [--output result.json]".into());
        }
    }
    let fixture = fixture.unwrap_or_else(|| {
        let cwd = PathBuf::from("fixtures/clean_run.json");
        if cwd.exists() {
            cwd
        } else {
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../fixtures/clean_run.json")
        }
    });
    let bytes =
        fs::read(&fixture).map_err(|e| format!("Cannot read {}: {e}", fixture.display()))?;
    let events: Vec<EventEnvelope> = serde_json::from_slice(&bytes)
        .map_err(|e| format!("Invalid fixture {}: {e}", fixture.display()))?;
    let records = replay(&events, "BTC-USD");
    if let Some(path) = output {
        if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
            fs::create_dir_all(parent)?;
        }
        let mut file = BufWriter::new(fs::File::create(path)?);
        serde_json::to_writer_pretty(&mut file, &records)?;
        writeln!(file)?;
        file.flush()?;
    } else {
        let mut stdout = io::stdout().lock();
        serde_json::to_writer_pretty(&mut stdout, &records)?;
        writeln!(stdout)?;
    }
    let accepted = records
        .iter()
        .filter(|r| r.decision.code == DecisionCode::Accepted)
        .count();
    eprintln!(
        "Processed {} | Accepted {} | Rejected/Dropped {}",
        records.len(),
        accepted,
        records.len() - accepted
    );
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("[ERROR] {error}");
        std::process::exit(1);
    }
}
