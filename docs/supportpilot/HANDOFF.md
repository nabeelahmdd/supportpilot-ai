# SP-001 · LangChain ticket classification

The implementation is in review. Start with the [review lab](REVIEW.md) for current behavior and tests. The original learning sequence follows.

1. Start with [the offline exercise](SP-001.md). Verify all five synthetic replies.
2. Build the model dependency and the ticket prompt, schema and chain. Use absolute imports and expose public names through package exports.
3. Register the classification API and test it with a fake model. Run real model evaluation separately.
4. Add bounded failure handling, SSE chat and LangSmith tracing using synthetic data.

Keep secrets in local environment variables. Review the diff and run the checks before opening the implementation PR.
