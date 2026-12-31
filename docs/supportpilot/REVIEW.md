# Runtime configuration and verification

## Provider selection

A deployment uses one primary model for chat and classification. Classification can also use one fallback. Set model names in the deployment environment or an untracked `.env` file. Requests cannot select providers.

| Model prefix | Credential | SDK max_retries |
|---|---|---|
| `google_genai:` | `GOOGLE_API_KEY` | 1 total attempt |
| `openai:` | `OPENAI_API_KEY` | 0 additional attempts |

The default is Gemini with fallback disabled. For OpenAI primary and Gemini fallback, configure both credentials and set these values.

```dotenv
LLM_MODEL=openai:gpt-4.1-mini
LLM_FALLBACK_MODEL=google_genai:gemini-3.1-flash-lite
```

Swap the two names to reverse the order. Clear `LLM_FALLBACK_MODEL` to disable fallback. Restart all workers after changing models or rotating credentials. Use models that support JSON Schema classification. The [provider configuration](../../src/supportpilot_ai/modules/llm/providers.py) checks the provider and credentials locally. Availability and account permissions require a live call.

Each worker constructs configured clients on first use. A missing fallback key or duplicate model fails configuration before inference. Redis keys include the environment, feature and provider-qualified primary name. Switching providers isolates their circuit states even for identical model names.

## Request processing

1. [HTTP router](../../src/supportpilot_ai/api/v1/routers/tickets.py) and [schema](../../src/supportpilot_ai/modules/ticket_classification/schemas.py). Pydantic rejects empty queries and unexpected fields. FastAPI can resolve dependencies before body validation. The guarantee is zero model invocations for invalid requests.
2. [Dependencies](../../src/supportpilot_ai/modules/ticket_classification/dependencies.py) and [model](../../src/supportpilot_ai/modules/llm/model.py). A worker reuses model clients and the compiled chain. Every request supplies a new payload. Restart workers after configuration changes.
3. [Service](../../src/supportpilot_ai/modules/ticket_classification/services.py) and [chain](../../src/supportpilot_ai/modules/ticket_classification/chain.py). LangChain formats the prompt and validates the model result. The API routes malformed output to escalation and logs a distinct event. A valid but wrong category still passes schema validation.
4. [Execution](../../src/supportpilot_ai/modules/llm/execution.py) and [retry](../../src/supportpilot_ai/modules/llm/resilience.py). Each model defaults to a 10-second provider timeout and one SDK attempt. A transient error allows one LangChain retry after 250–750 ms. A single retry uses only the first backoff interval. Optional LLM_FALLBACK_MODEL gets one attempt using the same schema. Three full 10-second calls plus backoff cannot fit in 30 seconds. The overall deadline wins and cancellation does not guarantee the remote server stops billing.
5. [Redis breaker](../../src/supportpilot_ai/modules/llm/breaker.py). With REDIS_URL set, five consecutive exhausted transient failures open the classification primary for 30 seconds. The next worker takes a probe lease and calls the primary once. Other requests use fallback or get 503. Generation tokens reject stale completions. Failure to read Redis skips the primary. Failure to write logs a warning. A second model sharing the same account may share its quota outage.
6. [Tracing](../../src/supportpilot_ai/core/tracing.py). The middleware creates a request ID. ContextVar carries it into execution and resets it afterward. The server supplies a single demo tenant ID. Use authenticated membership before supporting multiple tenants. Tracing is off by default. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT together for synthetic data. Inputs and outputs are hidden, but errors and metadata may still contain sensitive details.
7. [Chat](../../src/supportpilot_ai/api/v1/routers/chat.py). POST /api/v1/chat/stream uses a separate text chain. Each token event contains a text chunk, which can span several tokens. Expect exactly one done or handled error event on a connected stream. A timeout after headers cannot change HTTP 200 to 504. Never replay partial text. Chat shares the execution deadline and tracing. It can switch to the configured fallback once before the first nonempty text. Classification retries and its circuit breaker do not apply to chat.

## Streaming controls

The first text event is flushed immediately. Later text is combined up to the byte or time limit, whichever comes first. A one-item queue decouples timed flushes from provider reads. The producer waits for space and is cancelled on request teardown. The byte cap applies to each text payload. Serialization, SDK buffers, network buffers and the current provider chunk have separate memory costs.

| Setting | Default | Scope |
|---|---:|---|
| STREAM_BATCH_BYTES | 1024 | Maximum UTF-8 text bytes per event, preserving code points |
| STREAM_FLUSH_MS | 50 | Flush target for buffered text when the connection is writable |
| STREAM_FIRST_TEXT_SECONDS | 5 | Wait for first nonempty text from each provider |
| STREAM_IDLE_SECONDS | 15 | Wait for more provider text after the last chunk enters the buffer |
| STREAM_SEND_SECONDS | 10 | Deadline per ASGI write, including headers |
| STREAM_WORKER_LIMIT | 32 | Simultaneous streams per worker |
| STREAM_GLOBAL_LIMIT | 0 | Optional shared cap per APP_ENV across workers, disabled at zero |
| STREAM_METRICS_ENABLED | false | Enable the per-process Prometheus endpoint at GET /metrics |

The generation budget (LLM_TIMEOUT_SECONDS, default 30 seconds) covers both attempts and time spent waiting for queue space. A transient failure, first-text timeout or empty completion can start one fallback. After any text is accepted, a handled model failure ends with an error event. A stalled socket may close without a terminal event. A server write measures handoff to the ASGI server, not receipt by the browser.

Requests exceeding capacity receive HTTP 503 before any model invocation. The worker limit applies even with Redis disabled. Set REDIS_URL and the same positive STREAM_GLOBAL_LIMIT on every replica to enable shared admission. An unavailable Redis instance then rejects new streams. Redis uses an atomic sorted-set claim per request. The shared slot covers generation and delivery, with a lifetime capped at the generation budget plus one send timeout. A worker releases only its own token. Leases expire two seconds beyond that cap to recover from crashes.

Enable /metrics only behind private ingress. Collect supportpilot_stream_ metrics from each process separately. The endpoint does not aggregate multiple workers. Monitor active streams, rejected admissions, first-text write latency, queue waits, ASGI write times, fallback starts, partial failures and terminal outcomes. Do not treat event counts as token counts. Validate limits with representative traffic and disable reverse proxy buffering for SSE.

## Run locally

From the repository root with Python 3.12 and uv installed, run the following commands. Keep secrets in an untracked .env file. The offline suite requires no API keys.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src scripts/evaluate_classification.py
uv run --locked pytest -q tests/unit
docker compose up -d redis
TEST_REDIS_URL=redis://127.0.0.1:6379/15 uv run --locked pytest -q tests/integration/test_breaker.py tests/integration/test_stream_admission.py
uv run --locked pytest -q tests/integration/test_stream_disconnect.py
```

Redis integration tests use isolated keys and skip when TEST_REDIS_URL is unset. To enable the breaker in the application set REDIS_URL=redis://127.0.0.1:6379/0 separately.

## Optional live evaluation

With the selected providers’ credentials configured, the following command sends three synthetic queries and may incur charges. Retries and an enabled fallback can increase usage. Only the ticket text goes into the prompt. Malformed output is scored as invalid even if the API would escalate it.

```sh
uv run --locked python scripts/evaluate_classification.py --live
```

Record the model, settings, accuracy, per-case latency and provider-reported usage. Missing usage means unknown. Compare with LangSmith and provider billing for cost. Three cases are a smoke test, insufficient for a release decision.

With the API running via make api, try streaming from a second shell. Use fetch for a browser POST client.

```sh
curl -N http://127.0.0.1:8000/api/v1/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"query":"What information should I have ready for customer support?"}'
```
