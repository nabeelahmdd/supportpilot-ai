# Status

SP-000 provides FastAPI, the React console, PostgreSQL, migrations and CI.

SP-001 is in review on feature/sp-001-implementation. Read the [code walkthrough](REVIEW.md) before enabling external services.

- Local verification of the new tests passed 21 offline cases and one integration case against Redis 6.2.14. The Redis case held one recovery call open while eight competing calls were rejected.
- A mocked Gemini response exercised the real adapter and parser. The adapter requested one SDK attempt and a 10,000 ms provider timeout. This measures configuration, not live provider behavior.
- The evaluation command was exercised with synthetic responses, including a deliberately malformed reply. Live accuracy, latency, spend and remote LangSmith ingestion remain unverified.
- Only synthetic data is appropriate. Authentication, membership checks, business tools and retrieval are still pending. Demo tenant metadata is not authorization.
