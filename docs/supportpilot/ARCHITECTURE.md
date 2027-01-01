# SupportPilot architecture

## Running today

React calls FastAPI through the Vite /api proxy. GET /api/v1/health checks process liveness without touching PostgreSQL. GET /api/v1/ready probes PostgreSQL with a two-second timeout and returns a generic 503 on failure. Readiness also checks required model initialization and pings Redis when shared limits are enabled or the breaker has no fallback. No inference runs during probes. Each FastAPI process owns one async engine and disposes it on shutdown. A request ID correlates normal responses and handled failures.

| Path | Responsibility |
|---|---|
| src/supportpilot_ai/main.py | Application factory, lifecycle, middleware and router registration |
| src/supportpilot_ai/api | Cross-module HTTP endpoints |
| src/supportpilot_ai/core | Settings and application errors |
| src/supportpilot_ai/infrastructure | Database, Redis, admission leases and observability |
| src/supportpilot_ai/ai/llm | Model factories, client cleanup, execution budgets and resilience |
| src/supportpilot_ai/modules | Feature prompts, contracts, chains and services |
| src/supportpilot_ai/runtime.py | Resource ownership shared by API and CLI |
| src/supportpilot_ai/models | Import workflow models for Alembic discovery |
| apps/web/src | main mounts React, App composes the UI, services handle HTTP |
| tests/unit | Isolated failure and lifecycle tests |
| tests/integration | Database readiness, Redis leases, circuit recovery and HTTP disconnects |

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


## Import and execution boundaries

Use public package exports when calling another feature or shared capability. Within a package, import directly from the file that defines the symbol. Keep FastAPI dependencies in the API layer. The runtime assembles resources without importing the web application.

Features choose the breaker operation name. Use stable server-defined names so Redis keys remain consistent across deployments. Classification admission runs once in the shared service, covering retries and fallback for both HTTP and evaluation. Chat admission stays around the SSE response so its lease covers socket writes.

Run `uv run pytest -q tests/unit/test_architecture.py` to check static imports. This check does not inspect dynamic imports.

## Monthly token quota policy

[Quota policy](../../src/supportpilot_ai/modules/quotas/policy.py) evaluates a trusted tenant ID, subscription, usage snapshot, proposed token count and current time. The billing system supplies the plan allowance and the exact monthly period, including its start and excluding its end. Store timestamps with a time zone. Never accept the allowance or usage records from the chat payload.

The available balance is the plan allowance minus consumed tokens and outstanding reservations, floored at zero. An exact fit is allowed. A missing snapshot denies access. At renewal, supply an explicit snapshot for the new period, even when its counters are zero.

The policy is read-only. For concurrent spending, use [TokenReservations](../../src/supportpilot_ai/modules/quotas/reservations.py) with the current trusted subscription and the runtime Redis client. The API and evaluation CLI do not yet enforce monthly quotas. Existing concurrency limits and output caps remain independent.

## Atomic token reservations

1. Provision a tenant period once with `initialize` and trusted opening usage. Repeated initialization leaves the existing ledger unchanged. Missing state during a request must stop inference. Never recreate a lost ledger from an empty balance.
2. Call `reserve` with a server-issued ID unique to the provider attempt and a conservative token estimate. Reuse the ID when retrying the Redis operation. Only `ReservationResult.RESERVED` authorizes a new inference. A duplicate cannot authorize a second call. A new billable fallback or retry needs its own reservation.
3. Call `settle` on the original period with actual usage. Overages are recorded even if they exhaust the plan. Call `release` only for confirmed zero-cost failures. Replaying a completed operation is harmless. Conflicting finalizations require investigation.
4. Leave unknown usage pending after a timeout, disconnect or worker crash. Reconcile with the same ID once usage is known. Redis connection errors propagate. Never treat an ambiguous Redis result as permission to spend.

The [Lua script](../../src/supportpilot_ai/infrastructure/token_ledger.py) uses one hash per environment, tenant and billing period. Redis time determines admission. Request records share the hash lifetime and expire seven days after the period ends, allowing late settlement. Memory grows with accepted attempts. Plan changes require fresh subscription data on every worker. Durable recovery, automated reconciliation and authenticated subscription lookup remain prerequisites for live billing.
