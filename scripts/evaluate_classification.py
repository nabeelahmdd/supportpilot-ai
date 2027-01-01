"""Opt-in evaluation of synthetic tickets. No expected answers enter the prompt."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from time import perf_counter

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.exceptions import OutputParserException

from supportpilot_ai.core import ApplicationError, get_settings
from supportpilot_ai.modules.ticket_classification import (
    classification_prompt,
    invoke_classification,
)
from supportpilot_ai.runtime import create_runtime

FIXTURE = (
    Path(__file__).resolve().parents[1] / "tests/fixtures/classification_smoke_v1.json"
)


def metrics(results: list[tuple[str, str]]) -> dict[str, object]:
    labels = ("order", "policy", "escalation")
    recall = {}
    f1 = []
    for label in labels:
        correct = sum(expected == actual == label for expected, actual in results)
        total = sum(expected == label for expected, _ in results)
        predicted = sum(actual == label for _, actual in results)
        if not total:
            raise ValueError(f"Missing smoke cases for {label}")
        recall[label] = correct / total
        f1.append(2 * correct / (total + predicted))
    return {
        "recall": recall,
        "macro_f1": sum(f1) / len(labels),
        "invalid_outputs": sum(actual == "invalid_output" for _, actual in results),
    }


async def evaluate() -> None:
    examples = json.loads(FIXTURE.read_text(encoding="utf-8"))
    results: list[tuple[str, str]] = []
    settings = get_settings()
    template = classification_prompt.format(
        company_name="SupportPilot", query="{query}"
    )
    correct = 0
    async with create_runtime(require_ai=True) as runtime:
        chain = runtime.require_ai().classification
        with get_usage_metadata_callback() as usage:
            for index, case in enumerate(examples, start=1):
                start = perf_counter()
                try:
                    result = await invoke_classification(
                        case["ticket"],
                        chain,
                        run_name="classification_evaluation",
                        capacity=runtime.classification_capacity,
                        tracing=runtime.tracing,
                    )
                    actual: str = result.category
                except OutputParserException:
                    actual = "invalid_output"
                except ApplicationError as exc:
                    actual = exc.code.value
                results.append((case["expected"], actual))
                correct += int(actual == case["expected"])
                print(
                    json.dumps(
                        {
                            "case": index,
                            "expected": case["expected"],
                            "actual": actual,
                            "latency_ms": round((perf_counter() - start) * 1000, 1),
                        }
                    )
                )
            print(
                json.dumps(
                    {
                        **metrics(results),
                        "dataset": FIXTURE.stem,
                        "prompt_sha256": hashlib.sha256(template.encode()).hexdigest(),
                        "primary": settings.llm_model,
                        "fallback": settings.llm_fallback_model,
                        "correct": correct,
                        "total": len(examples),
                        "accuracy": correct / len(examples),
                        "usage": usage.usage_metadata,
                    }
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow paid model calls")
    if not parser.parse_args().live:
        parser.error("Pass --live to send the synthetic tickets to the provider")
    asyncio.run(evaluate())
