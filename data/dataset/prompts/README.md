# Annotation prompts

All prompts used to construct private reference annotations live here:

- `pilot-v1.0/`: historical teacher, critic, and adjudicator prompts used for
  the 15-sample calibration pilot;
- `frozen-v1.1/`: post-pilot teacher, critic, and adjudicator prompts frozen
  before the 200-sample benchmark annotation pass.

Files are retained byte-for-byte from their previous `prompts/reference/`
location. Evaluation prompts used by models under test remain under the
repository-level `prompts/` directory because they are not annotation prompts.
