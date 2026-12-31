# Status

SP-000 provides FastAPI, the React console, PostgreSQL, migrations and CI.

SP-001 is in review on feature/sp-001-implementation. See [runtime configuration and verification](REVIEW.md).

- Local verification of the new tests passed 34 offline cases and two integration cases against Redis 6.2.14. One Redis test verified provider isolation. The other held one recovery call open while eight competing calls were rejected.
- Mocked HTTP 503 failures verified failover in both directions between OpenAI and Gemini. A mocked Gemini response exercised the real adapter and parser. The adapter requested one SDK attempt and a 10,000 ms provider timeout. This measures configuration, not live provider behavior.
- The evaluation command was exercised with synthetic responses, including a deliberately malformed reply. Live accuracy, latency, spend and remote LangSmith ingestion remain unverified.
- Only synthetic data is appropriate. Authentication, membership checks, business tools and retrieval are still pending. Demo tenant metadata is not authorization.
