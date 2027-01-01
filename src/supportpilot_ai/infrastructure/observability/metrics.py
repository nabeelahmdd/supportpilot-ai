"""Low-cardinality streaming metrics. No prompts, user IDs or credentials."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

registry = CollectorRegistry()


def counter(name: str, description: str, *labels: str) -> Counter:
    return Counter(
        "supportpilot_stream_" + name, description, labels, registry=registry
    )


def seconds(name: str, description: str) -> Histogram:
    return Histogram(
        "supportpilot_stream_" + name + "_seconds",
        description,
        registry=registry,
        buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
    )


active = Gauge("supportpilot_stream_active", "Active SSE responses", registry=registry)
rejections = counter("rejections", "Requests denied before streaming", "reason")
outcomes = counter("outcomes", "Terminated SSE responses", "outcome")
chunks = counter("chunks", "Successfully sent text events")
partial_failures = counter("partial_failures", "Error event following visible text")
fallbacks = counter("fallbacks", "Secondary streams started before first text")
first_text = seconds("first_text", "Request entry to first completed text write")
duration = seconds("duration", "Request entry to stream teardown")
send_time = seconds("send", "ASGI write duration including interrupted writes")
queue_wait = seconds("queue_wait", "Time waiting for room in a full text queue")
