"""Issue-level matching and metrics."""
from __future__ import annotations
from dataclasses import dataclass
from typing import List
from ..schema import ReviewResult, GroundTruth, ReviewIssue, GroundTruthIssue


@dataclass
class MatchResult:
    tp: int
    fp: int
    fn: int
    severity_correct: int  # among TPs
    @property
    def precision(self) -> float:
        d = self.tp + self.fp
        return self.tp / d if d else 0.0
    @property
    def recall(self) -> float:
        d = self.tp + self.fn
        return self.tp / d if d else 0.0
    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0
    @property
    def severity_accuracy(self) -> float:
        return self.severity_correct / self.tp if self.tp else 0.0


def _lines_overlap(a: ReviewIssue, g: GroundTruthIssue) -> bool:
    if a.line_start is None:
        return False
    a_end = a.line_end or a.line_start
    return not (a_end < g.line_start or a.line_start > g.line_end)


def _matches(pred: ReviewIssue, gt: GroundTruthIssue) -> bool:
    return pred.issue_type == gt.issue_type and _lines_overlap(pred, gt)


def evaluate_run(result: ReviewResult, gt: GroundTruth) -> MatchResult:
    matched_gt: set[int] = set()
    matched_pred: set[int] = set()
    severity_correct = 0
    for i, pred in enumerate(result.issues):
        for j, g in enumerate(gt.issues):
            if j in matched_gt:
                continue
            if _matches(pred, g):
                matched_gt.add(j)
                matched_pred.add(i)
                if pred.severity == g.severity:
                    severity_correct += 1
                break
    tp = len(matched_pred)
    fp = len(result.issues) - tp
    fn = len(gt.issues) - len(matched_gt)
    return MatchResult(tp=tp, fp=fp, fn=fn, severity_correct=severity_correct)
