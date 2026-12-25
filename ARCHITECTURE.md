# Current architecture (MarketTrace 2.0)

```mermaid
flowchart LR
  F[Synthetic JSON fixtures] --> C[C++20 baseline]
  F --> R[Rust replay / CLI]
  F --> P[Python independent oracle]
  T[Local gRPC client] -->|Protobuf stream / JSON envelope| S[Tokio + Tonic service]
  S --> R
  C --> V[Canonical fixture verification]
  R --> V
  P --> V
  V --> W[Local SQLite historical analytics]
  V --> D[Typed DepGraph lineage]
  W --> U[Dashboard / HTTP API]
  D --> U
```

The Rust engine uses typed Serde events, ordered BTreeMaps and deterministic arrival-order replay. It returns a decision and checkpoint for each event; control-flow errors are explicit and malformed JSON is rejected. Both engines are compared against the Python oracle on the same event IDs, timestamps, codes, quality states and metrics. Diagnostic reason wording may differ. No market connection is made. The local gRPC service owns one isolated book per stream and applies bounded queue backpressure; the protobuf start/event/result transport retains canonical JSON payloads to preserve integer precision. No TLS/authentication or production deployment is claimed.

Local SQLite ingests delivery and decision evidence, checks their association, stores checkpoints, and calculates midpoint, spread and 11-sample rolling volatility. The typed DepGraph models event and time-window dependencies. Both the legacy dashboard and a real React/Vite interface expose branch records, local results and a clean/damaged/repaired comparison with source labels.

Sequence gaps and malformed prices/sizes make the current book incomplete until a reset and valid bid/ask snapshot under the synthetic scenario contract. A fresh snapshot restores current state; historical windows require their own evidence. Separate controlled branch replay computes comparison values. The DepGraph recomputation plan is not an execution engine; durable revisions, minimal recomputation, cross-branch persisted lineage and provider-specific snapshot protocol remain open.

Snowflake: a live, isolated December 25 Rust demo loaded 104 raw events and 104 replay records; the 98-window CSV export matched the independent Python oracle (59 valid, 39 incomplete). The dashboard uses SQLite locally, not a live Snowflake connection. Automated cloud loading and live exchange adapters are absent.
