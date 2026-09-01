**rq2_prompting**

| model | condition | variant | common_valid_n | micro_precision | micro_recall | micro_f1 | macro_f1 | failure_penalized_mean_sample_f1 |
|---|---|---|---|---|---|---|---|---|
| Qwen2.5-Coder 7B | bez primera | model_1_baseline | 111 | 0.134948 | 0.0975 | 0.113208 | 0.109341 | 0.10455 |
| Qwen2.5-Coder 7B | sa primerima | model_1_few | 111 | 0.150943 | 0.08 | 0.104575 | 0.108015 | 0.104997 |
| CodeLlama 7B Instruct | bez primera | model_2_baseline | 85 | 0.0952381 | 0.0135135 | 0.0236686 | 0.0504575 | 0.0523652 |
| CodeLlama 7B Instruct | sa primerima | model_2_few | 85 | 0.162791 | 0.0709459 | 0.0988235 | 0.0912325 | 0.0800802 |
| Llama 3.1 8B | bez primera | model_3_baseline | 93 | 0.0949074 | 0.119883 | 0.105943 | 0.108561 | 0.0841279 |
| Llama 3.1 8B | sa primerima | model_3_few | 93 | 0.148438 | 0.111111 | 0.12709 | 0.119552 | 0.102081 |
