# Formal verification vs runner satisfaction: results/rq2-20261120/results.csv

Rows scored: 229 (verifiable: 226). Verdicts: {'REFUTED': 114, 'VERIFIED': 27, 'NOT_VERIFIABLE': 3, 'NO_ANSWER': 82, 'CORRECT_BUT_UNSOUND': 2, 'PARTIAL': 1}

| | formal pass | formal fail |
|---|---:|---:|
| satisfied (rule/judge) | 28 | 1 |
| not satisfied | 1 | 196 |

Agreement 99.1%, Cohen's kappa 0.960.

## Disagreements and unsound/partial passes

| model | CQ | version | satisfied | formal | detail | final line |
|---|---|---|---|---|---|---|
| gemma3-4b | CQ-T2-05 | v0 | FALSE | VERIFIED | chosen=Cu expected=Cu | Cu K-alpha1 |
| gemma3-27b | CQ-T4-05 | v0 | TRUE | CORRECT_BUT_UNSOUND | value 11.4 ok (unit ok); AUDIT: Bragg inconsistent: 2*3.136*sin(11.38 deg)=1.238 vs lambda=12.4; AUDIT: stated lambda_A=12.4 conflicts with certified 1.2398; d_A ok; theta_deg ok | 11.38° |
| gemma3-4b | CQ-T3-04 | v5 | TRUE | PARTIAL | got=['P02_FP']; missing type FlatPanelDetector | P02_FP |
| gemma3-4b | CQ-T5-05 | v5 | TRUE | CORRECT_BUT_UNSOUND | value 176.9 ok (unit missing); AUDIT: stated theta_deg=90.0 conflicts with certified 20.1445; AUDIT: stated two_theta_deg=180.0 conflicts with certified 40.2890 | 179.4 |
