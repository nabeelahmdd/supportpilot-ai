import json
import runpy
from pathlib import Path


def test_versioned_smoke_cases_exclude_parser_replies():
    script = Path(__file__).resolve().parents[2] / "scripts/evaluate_classification.py"
    demo = runpy.run_path(str(script))
    cases = json.loads(demo["FIXTURE"].read_text())
    assert all(set(case) == {"ticket", "expected"} for case in cases)
    assert (
        demo["metrics"]([(c["expected"], c["expected"]) for c in cases])["macro_f1"]
        == 1
    )
    scores = demo["metrics"](
        [("policy", "invalid_output"), ("order", "order"), ("escalation", "order")]
    )
    assert scores["invalid_outputs"] == 1
    assert scores["recall"] == {"policy": 0, "order": 1, "escalation": 0}
    assert scores["macro_f1"] == 2 / 9
