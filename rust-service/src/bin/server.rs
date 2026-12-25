use markettrace_service::grpc_service;
use std::net::SocketAddr;
use tonic::transport::Server;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let address: SocketAddr = std::env::var("MARKETTRACE_GRPC_ADDR")
        .unwrap_or_else(|_| "127.0.0.1:50051".into())
        .parse()?;
    if !address.ip().is_loopback() {
        return Err(
            "only loopback addresses are accepted; this service has no TLS or authentication"
                .into(),
        );
    }
    eprintln!("MarketTrace gRPC replay listening on {address}");
    Server::builder()
        .add_service(grpc_service())
        .serve_with_shutdown(address, async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await?;
    Ok(())
}
