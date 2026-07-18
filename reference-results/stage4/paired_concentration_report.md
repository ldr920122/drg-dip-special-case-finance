# Stage 4 paired concentration robustness report

## Analysis question

Do the paired differences `additional settlement concentration − approved-case concentration` retain their direction when each jurisdiction is deleted in turn and when the additional-settlement amounts are allowed to vary within the source table's displayed precision?

## Frozen input and independent implementation

- Input: `data/raw_v1.csv` (32 units; SHA-256 `5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1`).
- Approved-case counts are treated as the displayed integer counts. Only the additional-settlement field is varied for rounding sensitivity.
- The monetary field is displayed to 0.01 hundred million CNY. Each value is therefore placed in the conservative closed interval `displayed ± 0.005` hundred million CNY; no probability model or extra measurement precision is assumed.
- The script uses only the Python standard library, has no random component, checks the frozen input hash, and reproduces the four published full-sample pairs to absolute tolerance `1e-12`.

## Formulas

For distribution values `x_i`, shares are `p_i=x_i/Σx_i`; CR4 and CR8 are the sums of the four and eight largest shares; `HHI=Σp_i²`; and `Gini=Σ_iΣ_j|x_i−x_j|/(2nΣ_i x_i)`. Each paired difference is the additional-settlement value minus the approved-case value. Negative values mean lower geographic concentration for additional settlements on that index.

## Full 32-unit paired estimates

| Metric | Approved cases | Additional settlements | Difference (additional − approved) | Direction |
|---|---:|---:|---:|---|
| CR4 | 0.410710 | 0.367043 | -0.043667 | additional lower |
| CR8 | 0.593906 | 0.585632 | -0.008274 | additional lower |
| HHI | 0.068853 | 0.060464 | -0.008389 | additional lower |
| Gini | 0.499232 | 0.495278 | -0.003954 | additional lower |

## Leave-one-jurisdiction-out paired differences

The ranges below are observed deletion ranges, not confidence intervals.

| Metric | Minimum difference | Maximum difference | Negative deletions | Positive deletions | Closest-to-zero deletion |
|---|---:|---:|---:|---:|---|
| CR4 | -0.059095 | -0.021315 | 32/32 | 0/32 | 广西 (-0.021315) |
| CR8 | -0.027894 | 0.008562 | 28/32 | 4/32 | 北京 (-0.000166) |
| HHI | -0.011893 | -0.003354 | 32/32 | 0/32 | 四川 (-0.003354) |
| Gini | -0.022475 | 0.014437 | 26/32 | 6/32 | 北京 (-0.000000) |

Observed LOO reversals:

- CR8 point-direction reversals: 天津, 河南, 广西, 四川.
- Gini point-direction reversals: 天津, 吉林, 河南, 广西, 海南, 四川.

## Display-rounding sensitivity

CR4/CR8 bounds are exact over the independent rounding box whenever top-k membership is stable; the script verifies this for every reported context. HHI and Gini use rigorous conservative bounds, so their endpoints need not be jointly attainable. A negative upper bound is therefore sufficient to establish direction across every admissible rounding value.

| Metric | Full-sample difference interval | Combined full + 32 LOO conservative envelope | Contexts guaranteed additional lower |
|---|---:|---:|---:|
| CR4 | [-0.043909, -0.043424] | [-0.059333, -0.021055] | 33/33 |
| CR8 | [-0.008603, -0.007945] | [-0.028214, 0.008926] | 28/33 |
| HHI | [-0.008495, -0.008282] | [-0.011999, -0.003240] | 33/33 |
| Gini | [-0.004841, -0.003047] | [-0.023334, 0.015437] | 26/33 |

Contexts in which the rounding interval does not guarantee an additional-lower direction:

- CR8: without 北京 (direction_not_guaranteed); without 天津 (additional_higher_for_all_admissible_roundings); without 河南 (additional_higher_for_all_admissible_roundings); without 广西 (additional_higher_for_all_admissible_roundings); without 四川 (additional_higher_for_all_admissible_roundings).
- Gini: without 北京 (direction_not_guaranteed); without 天津 (additional_higher_for_all_admissible_roundings); without 吉林 (additional_higher_for_all_admissible_roundings); without 河南 (additional_higher_for_all_admissible_roundings); without 广西 (additional_higher_for_all_admissible_roundings); without 海南 (direction_not_guaranteed); without 四川 (additional_higher_for_all_admissible_roundings).

## Directional conclusion

- Direction retained in all 32 point-estimate LOO analyses: CR4, HHI.
- Direction guaranteed across the full sample and every LOO set under the rounding bounds: CR4, HHI.

Recommended manuscript wording:

> In the full 32-unit snapshot, point estimates for additional settlements were lower than those for approved cases on CR4, CR8, HHI and Gini.

Wording boundary: Direction was jointly robust to deletion and display rounding for CR4, HHI; do not claim universal robustness for CR8, Gini.

Do not convert this comparison into a fairness, adequacy, profitability, redistribution, or causal statement. Geographic concentration is driven by the observed administrative distributions and is not an equity concentration measure.

## Reproducibility

Run from the project root:

```bash
python3 analysis-output/stage4/run_stage4_paired_concentration.py
```

Generated files:

- `analysis-output/stage4/paired_concentration_robustness.csv`
- `analysis-output/stage4/rounding_sensitivity.csv`
- `analysis-output/stage4/paired_concentration_report.md`

Machine-readable CSV values retain computational precision for exact rerun comparison; they do not imply greater source-data precision than the displayed integer counts and two-decimal monetary amounts.
