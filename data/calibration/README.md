# Калибрациони пакет

Овај директоријум садржи канонски pilot скуп од 15 Python програма којим су
пре benchmark анотације проверена и изведена правила за prompt-ове и schema
контракте верзије 1.0.0. Калибрациони програми су одвојени од 200 benchmark
програма и не учествују у scoring-у.

- `samples.jsonl` садржи 15 калибрационих програма.
- `teacher-proposals.jsonl` садржи proposal запис за свих 15 програма.
- `critic-reviews.jsonl` садржи critic запис за свих 15 програма.
- `adjudication-reviews.jsonl` садржи 3 записа за програме са спорним
  кандидатима. У та три записа налази се укупно 5 коначних candidate-level
  одлука; осталих 12 програма није захтевало adjudication запис.
- `teacher-prompt-v1.0.0.txt`, `critic-prompt-v1.0.0.txt` и
  `adjudicator-prompt-v1.0.0.txt` су стварни pilot prompt-ови.
- Три `*-schema-v1.0.0.json` фајла су JSON Schema контракти одговарајућих
  фаза.
- `summary.json` бележи бројеве, верзије и SHA-256 сажетке.

Засебан заједнички annotation system prompt v1.0.0 није постојао као изворни
артефакт. Фазни prompt-ови зато садрже комплетне инструкције и овде није додат
измишљени `system-prompt-v1.0.0.txt`. Коренски `data/system-prompt.txt` припада
benchmark evaluation моделима и није annotation prompt.

Пакет не садржи few-shot изводе, pilot input manifest, audit summary, batch
датотеке ни друге међукораке.
