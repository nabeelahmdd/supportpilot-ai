"""Opt-in evaluation of synthetic tickets. No expected answers enter the prompt."""

import argparse
import asyncio
import json
from pathlib import Path
from time import perf_counter

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.exceptions import OutputParserException

from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.core.redis import close_redis
from supportpilot_ai.core.tracing import close_tracing, prepare_tracing
from supportpilot_ai.modules.ticket_classification import (
    get_classification_chain,
    invoke_classification,
)
from supportpilot_ai.runtime import close_ai

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/ticket_routes.json"


async def evaluate() -> None:
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # Parser failure simulations are not labeled intent examples.
    examples = [case for case in cases if not case.get("invalid_output")]
    correct = 0
    try:
        prepare_tracing()
        chain = get_classification_chain()
        with get_usage_metadata_callback() as usage:
            for index, case in enumerate(examples, start=1):
                start = perf_counter()
                try:
                    result = await invoke_classification(
                        case["ticket"], chain, run_name="classification_evaluation"
                    )
                    actual: str = result.category
                except OutputParserException:
                    actual = "invalid_output"
                except ApplicationError as exc:
                    actual = exc.code.value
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
                        "correct": correct,
                        "total": len(examples),
                        "accuracy": correct / len(examples),
                        "usage": usage.usage_metadata,
                    }
                )
            )
    finally:
        try:
            await close_ai()
        finally:
            close_tracing()
            await close_redis()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow paid model calls")
    if not parser.parse_args().live:
        parser.error("Pass --live to send the synthetic tickets to the provider")
    asyncio.run(evaluate())
