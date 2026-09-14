# Јавни канонски скуп података

Овај директоријум садржи одобрени, канонски пакет за 200 Python програма
коришћених у евалуацији. Пакет чува стварне спојене артефакте три фазе; не
садржи калибрациони скуп, радне batch датотеке од 25 програма, retry излазе ни
друге међукораке.

## Структура

```text
data/
├── rawSamples.jsonl
├── system-prompt.txt
├── README.md
├── manifest.json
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

- `rawSamples.jsonl` садржи тачно 200 изабраних програма. Главна поља су
  `sample_id`, `code`, `code_sha256`, `dataset_version`, `language`, `metadata`,
  `provenance` и почетно `annotation` стање.
- `system-prompt.txt` је заједнички системски prompt, издвојен једном да се не
  дуплира у директоријумима фаза.
- `phase-1-proposal/annotations.jsonl` садржи предлоге за свих 200 програма.
  Записи носе предложене примарне проблеме, налазе одрживости, eligibility,
  верзије и идентификатор/сажетак изворног кода.
- `phase-2-critic/annotations.jsonl` садржи независне критике за истих 200
  програма: оцене предложених проблема, могуће ревизије/одбацивања и пронађене
  пропусте.
- `phase-3-adjudication/annotations.jsonl` садржи 153 записа, и то само за
  програме са спорним кандидатима које је требало коначно разрешити. Ови записи
  обухватају 286 појединачних одлука; преосталих 47 програма нису захтевали
  adjudication запис.
- `phase-3-adjudication/reference.jsonl` је коначна frozen референца за
  евалуацију и покрива свих 200 програма. Она спаја прихваћене резултате све три
  фазе и представља канонски scoring артефакт.
- Сваки `prompt.txt` садржи само prompt специфичан за ту фазу, а `schema.json`
  њен JSON Schema контракт. `summary.json` чува стварне агрегате и provenance
  спојеног артефакта.
- `manifest.json` бележи бројеве записа, верзије, изворне канонске путање и
  SHA-256 сажетке.

Сви annotation и reference записи користе `sample_id` и `code_sha256` за везу
са `rawSamples.jsonl`. Скупови идентификатора фазе 1, фазе 2 и коначне референце
једнаки су скупу од 200 raw програма; скуп фазе 3 је његов подскуп од 153
програма.

`summary.json` датотеке су сачуване без измена и зато у provenance пољима могу
помињати историјске batch називе. Те batch датотеке нису део овог јавног
пакета. Наслеђени `data/dataset/` остаје засебна радна/приватна граница за
оригиналне експерименталне путање и није канонска јавна структура.
