**rq1_model_comparison**

| model | variant | common_valid_n | micro_precision | micro_recall | micro_f1 | micro_f1_ci95_lower | micro_f1_ci95_upper | macro_f1 | failure_penalized_mean_sample_f1 | eligible_n | failed_outputs |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen2.5-Coder 7B | model_1_baseline | 93 | 0.137652 | 0.104294 | 0.118674 | 0.0814154 | 0.158491 | 0.12011 | 0.102808 | 127 | 4 |
| CodeLlama 7B Instruct | model_2_baseline | 93 | 0.105263 | 0.0122699 | 0.021978 | 0.00511509 | 0.0451467 | 0.0598566 | 0.0565741 | 120 | 3 |
| Llama 3.1 8B | model_3_baseline | 93 | 0.0827586 | 0.110429 | 0.0946124 | 0.0656612 | 0.125471 | 0.0990956 | 0.0847099 | 133 | 25 |
