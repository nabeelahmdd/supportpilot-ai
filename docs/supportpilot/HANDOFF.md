# SP-001 · Typed LLM gateway

Run make check, then create branch feature/sp-001-llm-gateway.

Implement a Python interface in src/supportpilot_ai/modules/llm for classifying a synthetic ticket as policy, order or escalation. Return a validated Pydantic object. Start with an injected fake. Compare a native provider call with a LangChain adapter using the same examples.

- A delivery status question routes to order.
- A general return window question routes to policy.
- Invalid output escalates. A timeout gets at most one retry.
- Tests run without API keys. Never log raw tickets or credentials.

Document where validation belongs and which layer owns retries. Run make check and open a PR with test evidence.
