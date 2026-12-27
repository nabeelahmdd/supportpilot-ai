# SupportPilot AI

Build a customer support assistant one tested pull request at a time. The first end-to-end scenario is "Can I return this order?" It needs both a cited policy and an authorized order lookup. All actions use simulated data.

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

The console checks API liveness. [Readiness](http://127.0.0.1:8000/api/v1/ready) also checks PostgreSQL. `make check` separately tests PostgreSQL on localhost:5436 and verifies Alembic metadata. There are no application tables yet. Use `make db-down` to stop PostgreSQL without deleting the volume. Local defaults work without a .env file. Keep overrides and secrets out of Git.

## Development

Start with [SP-001](docs/supportpilot/HANDOFF.md). See [plan](docs/supportpilot/MASTER_PLAN.md), [architecture](docs/supportpilot/ARCHITECTURE.md) and [status](docs/supportpilot/STATUS.md).

Project tooling adapted from [EngiPilot AI](https://github.com/nabeelahmdd/engipilot-ai). SupportPilot has independent migration history and storage.
