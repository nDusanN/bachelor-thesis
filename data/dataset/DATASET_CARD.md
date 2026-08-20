# Dataset card

## Purpose

This private research dataset supports controlled evaluation of local LLMs as
Python code reviewers. It contains student solutions from ETF's Algorithms and
Data Structures 1 course.

## Current release

- Version: `0.1.0`
- Raw samples: 100
- Language: Python
- Assignment family: ASP1 DZ1
- Labels: intentionally absent from the raw split
- Access: restricted research use

The first 68 samples were recovered from the original malformed draft. Another
32 samples are selected deterministically and approximately evenly across the
available 2019/20, 2020/21, and 2021/22 Drive cohorts. Exact duplicate programs
are removed by SHA-256.

## Annotation protocol

1. A strong teacher model proposes issue-level labels.
2. Two independent critic models review each proposal.
3. Conflicts are adjudicated into a frozen gold label.
4. A stratified 30-sample subset is independently reviewed by the author.
5. Agreement and correction rates are reported; model-generated labels are not
   presented as human ground truth.

The raw JSONL therefore uses `annotation.status = "unlabeled"` and
`ground_truth = null`. Empty issue arrays must only mean that an adjudicated
review found no issue.

## Ethics and release

Sample identifiers do not contain student identifiers or archive paths. The
source code remains restricted because anonymization does not establish
permission to redistribute submissions. Do not commit or publish raw,
annotated, or adjudicated JSONL files without explicit authorization.
