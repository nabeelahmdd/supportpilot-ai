# SupportPilot architecture

## Running today

React calls FastAPI through the Vite /api proxy. GET /api/v1/health checks process liveness without touching PostgreSQL. GET /api/v1/ready probes PostgreSQL with a two-second timeout and returns a generic 503 on failure. Readiness also checks required model initialization and pings Redis when shared limits are enabled or the breaker has no fallback. No inference runs during probes. Each FastAPI process owns one async engine and disposes it on shutdown. A request ID correlates normal responses and handled failures.

| Path | Responsibility |
|---|---|
| src/supportpilot_ai/main.py | Application factory, lifecycle, middleware and router registration |
| src/supportpilot_ai/api | Cross-module HTTP endpoints |
| src/supportpilot_ai/core | Configuration, database infrastructure and shared base |
| src/supportpilot_ai/models | Import workflow models for Alembic discovery |
| apps/web/src | main mounts React, App composes the UI, services handle HTTP |
| tests/unit | Isolated failure and lifecycle tests |
| tests/integration | Real PostgreSQL through the API |

Run make bootstrap and make check. For isolated API tests run `uv run --locked pytest tests/unit`.

## Planned boundaries

Follow [EngiPilot's ownership decision](https://github.com/nabeelahmdd/engipilot-ai/blob/b2edd177be17b9324e80a4d8c4ab6b3a7018e945/docs/architecture/django-foundation.md). Add modules with their first tested use case.

- Django/DRF in apps/backend will own users, tenant memberships, orders, tickets and returns. Organize each domain under modules/<domain> with separate models, serializers, views, permissions and transactional services. Put shared Django utilities in modules/core. Use Django migrations.
- FastAPI will own retrieval, model calls and orchestration. In src/supportpilot_ai/modules/<domain>, keep HTTP contracts in api/v1/schemas, routes in api/v1, use cases in services, vendor clients in adapters and workflow persistence in models and repositories. Alembic manages only workflow storage.
- FastAPI must call authorized business APIs using the caller's scoped identity. Never read or mutate Django tables directly. Use separate database credentials. Model output cannot grant permissions.
- React adds routes, pages, layouts, components, hooks and store as screens require them. Centralize HTTP transport in services.

## Return scenario and release criteria

1. Verify tenant and customer, then fetch the owned order. Test cross-tenant denial before passing data to a model.
2. Retrieve scoped policy passages. Cite the applicable version or escalate insufficient evidence.
3. Evaluate eligibility in deterministic business logic. Bind approval to actor, order and requested change.
4. Recheck permissions on resume. Simulate the return once using an idempotency key. Test a crash after execution and before checkpoint persistence.
5. Record retrieval quality, p95 latency, model cost and database pool usage under a documented load. Compare against a baseline before choosing caching, indexes or pool sizes.

This is a development foundation. Authentication, production secret handling, tenant isolation, audit events, deployment controls and load measurements remain open.

