# Prompts

`prompts/` contains the model-evaluation prompt and calibration exemplar
manifest. Public annotation prompts are colocated with their artifacts under
`data/calibration/` (pilot v1.0.0) and the three benchmark phase directories
(frozen v1.1.0).

- `calibration_pool/manifest.json` records frozen exemplar-selection metadata.
- `system_prompt.txt` is the benchmark review instruction.

Prompt changes can invalidate the experiment lock. Do not edit frozen versions
without intentionally creating a new methodology version.
