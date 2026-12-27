# Architecture

The Vite proxy forwards /api to FastAPI. Shared infrastructure lives in src/supportpilot_ai/core. Add domain modules under src/supportpilot_ai/modules. Register mapped models in models/__init__.py before generating revisions.

## Planned return workflow

1. Resolve the user and tenant from authenticated context.
2. Fetch only customer-owned orders and retrieve tenant-scoped policy sections.
3. Apply eligibility rules in Python. Cite the policy or escalate missing evidence.
4. Bind approval to the exact order and proposed change. Recheck authorization on resume.
5. Execute a simulated return once using an idempotency key. Record the outcome.

Keep model adapters outside business rules. Introduce LangGraph when the workflow needs branching and resumption.
