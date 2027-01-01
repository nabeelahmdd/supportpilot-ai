# Status

SP-000 provides FastAPI, the React console, PostgreSQL, migrations and CI.

SP-001 covers synthetic classification and streaming only. See [runtime configuration and verification](REVIEW.md).

- Local checks include a Uvicorn socket disconnect, stalled ASGI writes and Redis 6.2.14 integration. One of six competing stream admissions acquired the final shared lease. Breaker checks verified provider isolation and a single recovery probe.
- Mocked HTTP 503 failures verified failover in both directions between OpenAI and Gemini. A mocked Gemini response exercised the real adapter and parser. The adapter requested one SDK attempt and a 10,000 ms provider timeout. This measures configuration, not live provider behavior.
- The evaluation command was exercised with synthetic responses, including a deliberately malformed reply. Live accuracy, latency, spend and remote LangSmith ingestion remain unverified.
- Only synthetic data is appropriate. Authentication, membership checks, business tools and retrieval are still pending. Demo tenant metadata is not authorization.

## SP-001 verification scope

- Lifespan tests cover overlapping applications, concurrent requests and failed startup. Shared capacity limits require a Redis URL at startup. Readiness probes do not perform inference.
- Deadline and Redis tests cover insufficient retry time, fallback in both provider orders, delayed writes, stale completions, cancellation and recovery probes.
- Streaming tests cover partial output, disconnects, blocked writes, full queues, independent producer cancellation and orphan lease expiry.
- Contract tests cover refusal, configuration, upstream rejection, throttling, timeouts and invalid output escalation. CI requires PostgreSQL, Redis and zero skipped tests.
- Monthly quota reservation is a standalone component. The API and CLI do not enforce monthly spending limits. Live evaluation, tenant authorization and durable reconciliation remain outside this demo.
