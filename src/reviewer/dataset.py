"""Load student code samples and matching ground-truth JSON."""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from typing import List
from .schema import GroundTruth


@dataclass
class Sample:
    sample_id: str
    path: Path
    code: str
    ground_truth: GroundTruth


def load_samples(samples_dir: str, ground_truth_dir: str) -> List[Sample]:
    samples: List[Sample] = []
    sdir = Path(samples_dir)
    gdir = Path(ground_truth_dir)
    for py in sorted(sdir.glob("*.py")):
        gt_path = gdir / f"{py.stem}.json"
        if not gt_path.exists():
            print(f"[dataset] WARN: no ground truth for {py.name}, skipping")
            continue
        gt = GroundTruth.model_validate(json.loads(gt_path.read_text()))
        samples.append(
            Sample(sample_id=py.stem, path=py, code=py.read_text(), ground_truth=gt)
        )
    return samples
