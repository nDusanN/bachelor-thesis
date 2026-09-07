# Prompts

`prompts/` contains model-evaluation prompts and the calibration exemplar
manifest. Private-reference annotation prompts live under
`data/dataset/prompts/`, separated into pilot v1.0 and frozen v1.1.

- `calibration_pool/manifest.json` records public provenance metadata without
  embedding private calibration programs.
- `system_prompt.txt` is the benchmark review instruction.

Prompt changes can invalidate the experiment lock. Do not edit frozen versions
without intentionally creating a new methodology version.
