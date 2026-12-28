# ADR 001 · One local workspace

Accepted for the local experiment. A single Python process exposes a loopback
FastAPI listener and the same dispatch code to the CLI. This keeps policy
inputs testable and leaves one owner for retries. Anonymous synthetic demo
runs use process memory and temporary IDs. Durable requests require an isolated
PostgreSQL database, transactional reservations and a separate verifier.
Assume one trusted operator. Cross-tenant use, remote inference, streaming,
automatic promotion and paid experiments are excluded. Keep fixed mock-b
until an independent experiment and an operator decision justify a change.
