**rq3_static_context**

| model | condition | variant | common_valid_n | micro_precision | micro_recall | micro_f1 | macro_f1 | failure_penalized_mean_sample_f1 |
|---|---|---|---|---|---|---|---|---|
| Qwen2.5-Coder 7B | bez primera | model_1_baseline | 109 | 0.132143 | 0.0934343 | 0.109467 | 0.0991153 | 0.101958 |
| Qwen2.5-Coder 7B | statička analiza | model_1_static | 109 | 0.0759494 | 0.0909091 | 0.0827586 | 0.0767515 | 0.0703205 |
| CodeLlama 7B Instruct | bez primera | model_2_baseline | 96 | 0.114286 | 0.0117647 | 0.0213333 | 0.0585648 | 0.0531091 |
| CodeLlama 7B Instruct | statička analiza | model_2_static | 96 | 0.076087 | 0.0205882 | 0.0324074 | 0.0546672 | 0.0481472 |
| Llama 3.1 8B | bez primera | model_3_baseline | 91 | 0.0885781 | 0.117647 | 0.101064 | 0.104586 | 0.083452 |
| Llama 3.1 8B | statička analiza | model_3_static | 91 | 0.088993 | 0.117647 | 0.101333 | 0.0922549 | 0.0777011 |
