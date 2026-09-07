# Private research data boundary

`data/` is reserved for restricted research inputs and annotations. Public,
synthetic examples were moved to [`../examples/`](../examples/README.md) so a
directory name alone no longer leaves their sharing status ambiguous.

The tracked `dataset/README.md` defines canonical paths, while
`dataset/DATASET_CARD.md` documents provenance, limitations, and access rules.
Raw samples, calibration programs, token censuses, annotation stages,
references, summaries, and archived private provenance are ignored and must
remain local.

Do not send this directory as part of a mentor package unless every payload has
separate authorization. The dataset card itself is safe to share.
