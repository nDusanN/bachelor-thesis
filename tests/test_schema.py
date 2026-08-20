from src.reviewer.schema import ReviewResult, GroundTruth
from src.reviewer.evaluation import evaluate_run


def test_metrics_perfect():
    gt = GroundTruth.model_validate({
        "sample_id": "x",
        "issues": [{"issue_type": "bug", "severity": "high",
                    "line_start": 3, "line_end": 3, "description": "off-by-one"}],
    })
    pred = ReviewResult.model_validate({
        "issues": [{"issue_type": "bug", "severity": "high",
                    "line_start": 3, "line_end": 3,
                    "description": "off-by-one", "explanation": "...", "suggestion": "..."}],
    })
    m = evaluate_run(pred, gt)
    assert m.f1 == 1.0 and m.severity_accuracy == 1.0
