# Јавни канонски скуп података

`data/` садржи два одвојена дела: коначни benchmark од 200 Python програма и
pilot калибрацију од 15 програма. Калибрација је коришћена пре benchmark фазе
за проверу и извођење prompt/schema правила; није део benchmark scoring-а.

```text
data/
├── rawSamples.jsonl
├── system-prompt.txt
├── README.md
├── manifest.json
├── calibration/
│   ├── samples.jsonl
│   ├── teacher-proposals.jsonl
│   ├── critic-reviews.jsonl
│   ├── adjudication-reviews.jsonl
│   ├── teacher-prompt-v1.0.0.txt
│   ├── critic-prompt-v1.0.0.txt
│   ├── adjudicator-prompt-v1.0.0.txt
│   ├── teacher-schema-v1.0.0.json
│   ├── critic-schema-v1.0.0.json
│   ├── adjudication-schema-v1.0.0.json
│   ├── summary.json
│   └── README.md
├── phase-1-proposal/
│   ├── annotations.jsonl
│   ├── prompt.txt
│   ├── schema.json
│   └── summary.json
├── phase-2-critic/
│   ├── annotations.jsonl
│   ├── prompt.txt
│   ├── schema.json
│   └── summary.json
└── phase-3-adjudication/
    ├── annotations.jsonl
    ├── prompt.txt
    ├── reference.jsonl
    ├── schema.json
    └── summary.json
```

## Benchmark

- `rawSamples.jsonl` садржи тачно 200 изабраних програма. Главна поља су
  `sample_id`, `code`, `code_sha256`, `dataset_version`, `language`, `metadata`,
  `provenance` и почетно `annotation` стање.
- `system-prompt.txt` је заједнички prompt за benchmark evaluation моделе.
- `phase-1-proposal/annotations.jsonl` садржи proposal записе за свих 200
  програма.
- `phase-2-critic/annotations.jsonl` садржи независне critic записе за истих
  200 програма.
- `phase-3-adjudication/annotations.jsonl` садржи 153 записа за програме са
  спорним кандидатима и укупно 286 candidate-level одлука. Преосталих 47
  програма није захтевало adjudication запис.
- `phase-3-adjudication/reference.jsonl` је коначна frozen scoring референца и
  покрива свих 200 програма.

Скупови `sample_id` вредности фазе 1, фазе 2 и коначне референце једнаки су
benchmark скупу. Скуп фазе 3 је његов подскуп од 153 програма. `code_sha256`
повезује сваки фазни запис са непромењеним изворним програмом.

## Калибрација

`calibration/` садржи 15 програма и proposal/critic запис за сваки од њих.
Adjudication фајл има 3 записа за спорне случајеве, са укупно 5 одлука.
Калибрациони prompt-ови су комплетне v1.0.0 инструкције; засебан заједнички
annotation system prompt није постојао и није додат. Детаљи су у
[`calibration/README.md`](calibration/README.md).

`manifest.json` бележи бројеве записа, верзије и SHA-256 сажетке. Пакет не
садржи batch JSONL датотеке од 25 записа, few-shot изводе, audit summary ни
друге међукораке.
