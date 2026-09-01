**operational**

| experiment | attempt_count | attempt_success_rate | completed_count | failed_count | failure_types | intentionally_excluded | json_validity_rate | latency_p50_s | latency_p90_s | mean_completion_tokens | mean_completion_tokens_per_second | mean_prompt_tokens | model | runtime_placements | scheduled_measured | schema_validity_rate | variant |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ablation_context_reduction | 11 | 0.818182 | 9 | 2 | {"JSONDecodeError": 2} | 56 | 0.818182 | 5.13446 | 13.2826 | 687.091 | 121.3 | 6178.27 | qwen2.5-coder:7b | {"gpu": 11} | 67 | 0.818182 | model_1_full |
| ablation_context_reduction | 11 | 0.818182 | 9 | 2 | {"JSONDecodeError": 2} | 56 | 0.818182 | 2.93612 | 12.7237 | 599.818 | 124.647 | 3993.18 | qwen2.5-coder:7b | {"gpu": 11} | 67 | 0.818182 | model_1_reduced |
| primary_matrix | 127 | 0.968504 | 123 | 4 | {"JSONDecodeError": 4} | 6 | 0.968504 | 2.73486 | 7.49529 | 444.087 | 127.76 | 3296.92 | qwen2.5-coder:7b | {"gpu": 127} | 133 | 0.968504 | model_1_baseline |
| primary_matrix | 118 | 0.974576 | 115 | 3 | {"JSONDecodeError": 2, "SourceCoordinateError": 1} | 15 | 0.983051 | 2.93844 | 6.06441 | 384.898 | 126.112 | 4211.41 | qwen2.5-coder:7b | {"gpu": 118} | 133 | 0.983051 | model_1_few |
| primary_matrix | 121 | 0.92562 | 112 | 9 | {"JSONDecodeError": 9} | 12 | 0.92562 | 3.94448 | 12.0588 | 619.579 | 126.63 | 3637.66 | qwen2.5-coder:7b | {"gpu": 121} | 133 | 0.92562 | model_1_static |
| primary_matrix | 120 | 0.975 | 117 | 3 | {"JSONDecodeError": 3} | 13 | 0.975 | 1.64065 | 3.71742 | 214.45 | 116.356 | 3493.26 | codellama:7b-instruct | {"gpu": 120} | 133 | 0.975 | model_2_baseline |
| primary_matrix | 101 | 0.861386 | 87 | 14 | {"JSONDecodeError": 11, "SourceCoordinateError": 3} | 32 | 0.891089 | 4.59938 | 14.1707 | 531.891 | 108.862 | 4339.16 | codellama:7b-instruct | {"gpu": 101} | 133 | 0.891089 | model_2_few |
| primary_matrix | 109 | 0.908257 | 99 | 10 | {"JSONDecodeError": 9, "SourceCoordinateError": 1} | 24 | 0.917431 | 3.24134 | 12.5591 | 410.587 | 115.042 | 3720.45 | codellama:7b-instruct | {"gpu": 109} | 133 | 0.917431 | model_2_static |
| primary_matrix | 133 | 0.81203 | 108 | 25 | {"JSONDecodeError": 25} | 0 | 0.81203 | 7.39004 | 13.4174 | 880.158 | 119.343 | 3125.68 | llama3.1:8b | {"gpu": 133} | 133 | 0.81203 | model_3_baseline |
| primary_matrix | 124 | 0.903226 | 112 | 12 | {"JSONDecodeError": 11, "PredictionSchemaError": 1} | 9 | 0.91129 | 5.00475 | 12.9211 | 642.452 | 118.374 | 3977.04 | llama3.1:8b | {"gpu": 124} | 133 | 0.903226 | model_3_few |
| primary_matrix | 128 | 0.820312 | 105 | 23 | {"JSONDecodeError": 23} | 5 | 0.820312 | 7.21529 | 13.3429 | 896.43 | 118.268 | 3462.66 | llama3.1:8b | {"gpu": 128} | 133 | 0.820312 | model_3_static |
| stability_subset | 51 | 1 | 51 | 0 | {} | 9 | 1 | 1.7863 | 5.64477 | 353.373 | 129.188 | 3008.41 | qwen2.5-coder:7b | {"gpu": 51} | 60 | 1 | model_1_repeat |
| stability_subset | 51 | 1 | 51 | 0 | {} | 9 | 1 | 2.502 | 3.70169 | 156.314 | 118.431 | 3339.53 | codellama:7b-instruct | {"gpu": 51} | 60 | 1 | model_2_repeat |
| stability_subset | 51 | 0.882353 | 45 | 6 | {"JSONDecodeError": 6} | 9 | 0.882353 | 6.26979 | 13.1292 | 802.451 | 119.959 | 2723.47 | llama3.1:8b | {"gpu": 51} | 60 | 0.882353 | model_3_repeat |
