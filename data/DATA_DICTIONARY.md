# Data dictionary

Both CSV files contain aggregate jurisdiction-level records. There are no person-, patient-, case- or hospital-level observations.

## `raw_v1.csv` — 32-unit descriptive input

| Variable | Type / unit | Meaning and boundary |
|---|---|---|
| `source_row_number` | integer | Row order in the official provincial table; retained for traceability. |
| `jurisdiction_name_cn` | string | Province-level administrative unit in Chinese. |
| `applications_n` | integer, cases | Special-case applications in the official snapshot. |
| `approved_n` | integer, cases | Approved applications; must not exceed applications. |
| `approval_rate_displayed_pct` | numeric, % | Rounded rate printed by the source; retained only for transcription checks. Analyses recompute `approved_n/applications_n`. |
| `additional_settlement_100m_cny` | numeric, CNY 100 million | Additional medical-insurance settlement amount. |
| `approved_case_fund_expenditure_100m_cny` | numeric, CNY 100 million | Medical-insurance fund expenditure for approved cases. The source does not state whether this includes the additional settlement. |

## `linked_raw_v2.csv` — 31-province contextualized input

This file links the 31 provinces in `raw_v1.csv` (excluding the Xinjiang Production and Construction Corps) to lagged 2024 National Bureau of Statistics baselines.

| Variable | Type / unit | Meaning and boundary |
|---|---|---|
| `jurisdiction_name_cn` | string | One-to-one province key. |
| `nhsa_source_row_number` | integer | Matching row in the NHSA table. |
| `nbs_province_order` | integer | Matching order in the NBS tables. |
| `macroregion` | categorical | East, Central, West or Northeast, encoded in Chinese. |
| `applications_n` | integer, cases | Same frozen NHSA value as in `raw_v1.csv`. |
| `approved_n` | integer, cases | Same frozen NHSA value as in `raw_v1.csv`. |
| `approval_rate_displayed_pct` | numeric, % | Rounded official display value; audit only. |
| `additional_settlement_100m_cny` | numeric, CNY 100 million | Same frozen NHSA amount. |
| `approved_case_fund_expenditure_100m_cny` | numeric, CNY 100 million | Same frozen NHSA amount and denominator caveat. |
| `resident_population_10k_2024` | numeric, 10,000 persons | Year-end resident population. |
| `age_sample_total_n_2024` | integer, sampled persons | NBS population-survey sample total; provenance only, not a model covariate. |
| `age_sample_65plus_n_2024` | integer, sampled persons | Sample aged 65 years or older; provenance only, not used to derive the main ageing covariate. |
| `gdp_per_capita_cny_2024` | numeric, CNY/person | Preliminary per-capita regional GDP. |
| `health_beds_total_10k_2024` | numeric, 10,000 beds | All health-care institution beds; not hospital beds alone. |
| `inpatient_discharges_10k_2024` | numeric, 10,000 discharges | Prior-year all-institution inpatient discharges; a lagged service-volume denominator, not a 2025 incidence denominator. |
| `basic_medical_insured_10k_2024` | numeric, 10,000 persons | Year-end basic medical-insurance enrollment; used only for sensitivity standardization. |
| `basic_medical_fund_income_100m_2024` | numeric, CNY 100 million | Total basic medical-insurance fund income; provenance/background only and not a DRG/DIP budget. |
| `basic_medical_fund_expenditure_100m_2024` | numeric, CNY 100 million | Total basic medical-insurance fund expenditure; excluded from models. |
| `elderly_dependency_ratio_pct_2024` | numeric, % | Official elderly dependency ratio, not the share of the population aged 65 years or older. |

## Main derived quantities

- amount ratio: `additional_settlement_100m_cny / approved_case_fund_expenditure_100m_cny`;
- approval rate: `approved_n / applications_n`;
- additional settlement per approved case: `additional_settlement_100m_cny × 10^8 / approved_n`;
- approved-case and additional-settlement national shares;
- share divergence: `0.5 × Σ|additional-settlement share − approved-case share|`;
- CR4, CR8, HHI, normalized HHI, effective number and Gini coefficients;
- lagged contextualized ratios per 10,000 prior-year discharges and per 100,000 prior-year enrollees.

All calculations retain full precision. Display rounding is applied only at reporting.
