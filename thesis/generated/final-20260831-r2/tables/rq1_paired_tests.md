**rq1_paired_tests**

| population | comparison | n | mean_f1_difference | ci95_lower | ci95_upper | wilcoxon_p | holm_p | rank_biserial | rank_biserial_ci95_lower | rank_biserial_ci95_upper | nonzero_pairs | identification_lower | identification_upper |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| valid_output | model_1_vs_model_2 | 93 | 0.0602535 | -0.00406671 | 0.123086 | 0.0128074 | 0.102459 | 0.503788 | 0.099979 | 0.859649 | 32 | - | - |
| valid_output | model_1_vs_model_3 | 93 | 0.0210145 | -0.0283285 | 0.0720316 | 0.553882 | 1 | 0.103594 | -0.247344 | 0.436726 | 43 | - | - |
| valid_output | model_2_vs_model_3 | 93 | -0.0392389 | -0.0887636 | 0.0199901 | 0.00668529 | 0.0601676 | -0.532773 | -0.878788 | -0.14611 | 34 | - | - |
| failure_as_zero | model_1_vs_model_2 | 120 | 0.0462335 | -0.00624545 | 0.097639 | 0.00813755 | 0.073238 | 0.485897 | 0.115952 | 0.82322 | 39 | 0.0212335 | 0.0795668 |
| failure_as_zero | model_1_vs_model_3 | 120 | 0.0180976 | -0.0213737 | 0.0593948 | 0.569106 | 1 | 0.0907112 | -0.228513 | 0.402359 | 52 | -0.156902 | 0.051431 |
| failure_as_zero | model_2_vs_model_3 | 120 | -0.0281358 | -0.0722205 | 0.0201142 | 0.009806 | 0.078448 | -0.468293 | -0.810262 | -0.111111 | 40 | -0.203136 | -0.00313583 |
