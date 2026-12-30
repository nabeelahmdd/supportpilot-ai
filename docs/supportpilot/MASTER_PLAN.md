# Delivery plan

Each milestone gets a branch, tests, a short trade-off note and a PR. Update STATUS.md with measured evidence.

| ID | Build | Evidence |
|---|---|---|
| SP-001 | LangChain classification, streaming and tracing | Offline tests and a separate live evaluation |
| SP-002 | Document ingestion | Extracted text with source and tenant metadata |
| SP-003 | Chunking | Boundary and overlap tests |
| SP-004 | Embeddings | Similarity checks on known examples |
| SP-005 | pgvector | Tenant-scoped search and query plan |
| SP-006 | Grounded RAG | Cited answers and abstention |
| SP-007 | BM25, fusion and reranking | Compare Recall@5 and latency |
| SP-008 | Tools and synthetic business data | Reject unauthorized tool inputs |
| SP-009 | LangGraph | Test branch selection |
| SP-010 | Agent orchestration | Trace handoffs and bounded execution |
| SP-011 | Memory and checkpoints | Resume without cross-tenant leakage |
| SP-012 | MCP | Client and server contract tests |
| SP-013 | Human approvals | Resume without duplicate writes |
| SP-014 | Guardrails | Adversarial input tests |
| SP-015 | Evaluation | Regression report |
| SP-016 | Performance and cost | Measured load and cost comparison |
| SP-017 | Deployment and EngiPilot integration | Authorized sandbox calls and rollback drill |
