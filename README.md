# SupportPilot AI

SupportPilot AI classifies support tickets and streams chat responses through a FastAPI backend. It uses LangChain for structured model calls, Redis for optional circuit breaking and LangSmith for optional tracing. The demo uses synthetic tickets. Policy retrieval and authorized order lookup are planned.

## Run locally

Install uv, Python 3.12, Node 22.12+ with npm, Docker Compose v2 and Make.

```sh
git clone https://github.com/nabeelahmdd/supportpilot-ai.git
cd supportpilot-ai
make bootstrap
make check
make api
```

In another terminal in the same directory run `make web`. Open [the console](http://127.0.0.1:5173) and check [API docs](http://127.0.0.1:8000/docs). Stop other services on ports 8000 and 5173 first.

The console checks API liveness. [Readiness](http://127.0.0.1:8000/api/v1/ready) checks PostgreSQL, required AI startup state and Redis when required for admission or primary-only classification. `make check` separately tests PostgreSQL on localhost:5436 and verifies Alembic metadata. The [SP-002 PostgreSQL walkthrough](docs/supportpilot/SP-002.md) covers migrations, policy imports and revision history. Use `make db-down` to stop PostgreSQL without deleting the volume. Health checks work without a .env file. The default Gemini model uses `GOOGLE_API_KEY`. OpenAI models use `OPENAI_API_KEY`. See [provider selection](docs/supportpilot/REVIEW.md#provider-selection) to configure the primary and fallback models. Keep overrides and secrets out of Git.

## Development

See the [service overview](docs/supportpilot/HANDOFF.md), [plan](docs/supportpilot/MASTER_PLAN.md), [architecture](docs/supportpilot/ARCHITECTURE.md) and [status](docs/supportpilot/STATUS.md).

Project tooling adapted from [EngiPilot AI](https://github.com/nabeelahmdd/engipilot-ai). SupportPilot has independent migration history and storage.
