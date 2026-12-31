# SP-001 review lab

Start with one ticket. Follow "Where is order 123?" through the files under src/supportpilot_ai. The endpoint chooses a route. No order lookup takes place.

## Read in this order

1. [HTTP router](../../src/supportpilot_ai/api/v1/routers/tickets.py) and [schema](../../src/supportpilot_ai/modules/ticket_classification/schemas.py). Like a DRF serializer, Pydantic rejects empty queries and unexpected fields. FastAPI can resolve dependencies before body validation. The guarantee is zero model invocations for invalid requests.
2. [Dependencies](../../src/supportpilot_ai/modules/ticket_classification/dependencies.py) and [model](../../src/supportpilot_ai/modules/llm/model.py). A worker reuses model clients and the compiled chain. Every request supplies a new payload. Restart workers after configuration changes. The current factory supports Gemini models with a shared API key.
3. [Service](../../src/supportpilot_ai/modules/ticket_classification/services.py) and [chain](../../src/supportpilot_ai/modules/ticket_classification/chain.py). The typed payload resolves the mypy inference problem. LangChain formats the prompt and validates the model result. The API routes malformed output to escalation and logs a distinct event. A valid but wrong category still passes schema validation.
4. [Execution](../../src/supportpilot_ai/modules/llm/execution.py) and [retry](../../src/supportpilot_ai/modules/llm/resilience.py). Gemini gets a 10-second provider timeout and one SDK attempt. A transient error allows one LangChain retry after 250–750 ms. With only one retry you see jitter, but no second backoff interval. Optional LLM_FALLBACK_MODEL gets one attempt using the same schema. Three full 10-second calls plus backoff cannot fit in 30 seconds. The overall deadline wins and cancellation does not guarantee the remote server stops billing.
5. [Redis breaker](../../src/supportpilot_ai/modules/llm/breaker.py). With REDIS_URL set, five consecutive exhausted transient failures open the classification primary for 30 seconds. The next worker takes a probe lease and calls the primary once. Other requests use fallback or get 503. Generation tokens reject stale completions. Failure to read Redis skips the primary. Failure to write logs a warning. A second model sharing the same account may share its quota outage.
6. [Tracing](../../src/supportpilot_ai/core/tracing.py). The middleware creates a request ID. ContextVar carries it into execution and resets it afterward. The server supplies a single demo tenant ID. Use authenticated membership before supporting multiple tenants. Tracing is off by default. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT together for synthetic data. Inputs and outputs are hidden, but errors and metadata may still contain sensitive details.
7. [Chat](../../src/supportpilot_ai/api/v1/routers/chat.py). POST /api/v1/chat/stream uses a separate text chain. Each token event contains a text chunk, which can span several tokens. Expect exactly one done or handled error event on a connected stream. A timeout after headers cannot change HTTP 200 to 504. Never replay partial text. Chat shares the execution deadline and tracing, and deliberately uses one provider call without classification retries, fallback or breaker.

## Run locally

From the repository root with Python 3.12 and uv installed, run the following commands. Keep secrets in an untracked .env file. The offline suite requires no API keys.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src scripts/evaluate_classification.py
uv run --locked pytest -q tests/unit
docker compose up -d redis
TEST_REDIS_URL=redis://127.0.0.1:6379/15 uv run --locked pytest -q tests/integration/test_breaker.py
```

The Redis integration test uses a unique key and skips when TEST_REDIS_URL is unset. To enable the breaker in the application set REDIS_URL=redis://127.0.0.1:6379/0 separately.

## Practice

- Open [the API tests](../../tests/unit/test_classification_api.py). Change the simulated reply to a valid but wrong category. Predict which assertion fails. Restore the fixture after the experiment.
- Read [the Redis test](../../tests/integration/test_breaker.py). Find the line that advances the cooldown without waiting. Explain why the probe bypasses retries.
- Read [the stream tests](../../tests/unit/test_chat_stream.py). Simulate failure after the first chunk and inspect the terminal event.

## Optional live evaluation

With GOOGLE_API_KEY configured, the following command sends three synthetic queries and may incur charges. Retries and an enabled fallback can increase usage. Only the ticket text goes into the prompt. Malformed output is scored as invalid even if the API would escalate it.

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
