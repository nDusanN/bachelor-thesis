# Non-canonical private archive

This ignored directory retains annotation batch fragments, retry outputs,
partial merges, exported work packets, human-audit planning/provenance, and
other private work artifacts that are scientifically relevant but not
canonical inputs.

The migration tool preserves original relative paths beneath a dated
`legacy-layout-YYYYMMDD/` directory and verifies byte hashes. Nothing here is
loaded by the experiment runner or reference consolidator. Do not delete or
share these files merely because they are non-canonical.
