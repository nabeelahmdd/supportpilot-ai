# Delivery plan

Each milestone gets a branch, tests, a short trade-off note and a PR. Update STATUS.md with measured evidence.

| ID | Build | Evidence |
|---|---|---|
| SP-001 | Typed LLM gateway and LangChain adapter | Offline success, timeout and invalid output tests |
| SP-002 | Tenant identity and synthetic orders | Cross-tenant access denied |
| SP-003 | Policy ingestion, chunking and pgvector | Reindex without duplicates |
| SP-004 | Cited RAG, BM25, fusion and reranking | Compare Recall@5, latency and abstention on fixed questions |
| SP-005 | Order tools and MCP | Reject unauthorized arguments |
| SP-006 | LangGraph approval and checkpoints | Resume after a crash without duplicate returns |
| SP-007 | Memory, tracing and evaluations | Redacted traces and regression cases |
| SP-008 | Deployment and recovery | Load test, failure drill and rollback |
