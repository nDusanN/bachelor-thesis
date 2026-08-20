# Calibration freeze report: annotation methodology v1.1.0

## Scope and outcome

The single permitted post-pilot refinement used the disjoint 15-program
calibration pool. No scored benchmark program or evaluated-model output was
used.

Aggregate stage outcomes:

| Stage outcome | Count |
|---|---:|
| Sol proposed issues | 24 |
| Opus confirmed | 22 |
| Opus revised | 2 |
| Opus rejected | 0 |
| Opus omissions added | 15 |
| Formally disputed candidates | 5 |
| Gemini accepted | 5 |
| Gemini rejected | 0 |

Gemini blind-audited all 15 calibration samples and found no systemic
correlated omission or false-positive pattern. With both Opus revisions and
all disputed candidates accepted, the consolidated issue inventory contains 39
accepted candidates and no rejected candidate.

No private sample identifier, source, issue text, or annotation content appears
in this report.

## Frozen clarifications

The pilot exposed three narrow ambiguities; v1.1.0 resolves them:

1. Unavailable external assignment text does not remove an objective internal
   contract stated by a concrete active menu option, explicit user prompt, or
   explicit local symmetry. `missing_required_behavior` is allowed only when
   the claimed behavior is visible and locally evidenced, never inferred from
   likely assignment intent.
2. An active option wired to an empty/no-op stub is eligible under that internal
   contract.
3. Losing non-persisted interactive state and forcing valid data re-entry is
   medium severity, not low merely because a restart or re-entry workaround
   exists.

Cosmetic output, headings, inactive labels, and vague comments remain
insufficient evidence of a contract.

Critic-added omissions are accepted second-pass findings unless explicitly
listed for adjudication. Critic revise/reject recommendations always require a
complete adjudication decision. This distinction matches the pilot's five
formally disputed candidates and is enforced by the consolidator.

## Version decision

- guideline: `annotation-guidelines-v1.1.0`
- proposal prompt: `reference-proposal-v1.1.0`
- critic prompt: `reference-critic-v1.1.0`
- adjudicator prompt: `reference-adjudicator-v1.1.0`
- reference structural schema: `reference-annotation-v1.0.0`

The structural version remains v1.0.0 because fields and JSON layout are
unchanged. Historical v1.0.0 pilot prompt identifiers remain accepted only so
their provenance is not rewritten; the 200-sample pass must use v1.1.0.

## Leakage controls

- Calibration and benchmark hashes remain disjoint.
- Calibration programs are not scored.
- Few-shot examples may come only from calibration.
- Annotation stages never see evaluated local-model output.
- The report contains aggregate counts only.
- Raw stage files and consolidated references remain ignored private JSONL.
- The full 200-sample pass begins only after this freeze is committed and
  integrated.

The pilot artifacts record the Sol and Opus identities but not the exact Gemini
model identifier. Calibration consolidation therefore uses the explicit
`gemini-model-not-recorded` sentinel. This does not block calibration analysis,
but exact model identifiers must be configured and retained before the
200-sample annotation pass.
