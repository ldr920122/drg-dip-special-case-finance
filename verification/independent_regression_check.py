#!/usr/bin/env python3
"""Independent Data3 regression reproduction for the frozen DRG/DIP SAP.

Allowed analytical inputs are limited to:
  * statistical_analysis_plan.md
  * sap_amendment_1_multisource.md
  * data/linked_raw_v2.csv

The two Markdown files define the frozen analysis contract. This script reads
only the linked data file at runtime and does not import or inspect any primary
analysis code or result artifact.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
import scipy
import statsmodels
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor


SCRIPT_PATH = Path(__file__).resolve()
BASE_DIR = SCRIPT_PATH.parents[1]
DATA_PATH = BASE_DIR / "data" / "linked_raw_v2.csv"
SAP_PATH = BASE_DIR / "statistical_analysis_plan.md"
AMENDMENT_PATH = BASE_DIR / "sap_amendment_1_multisource.md"
JSON_PATH = SCRIPT_PATH.with_suffix(".json")
CSV_PATH = SCRIPT_PATH.with_suffix(".csv")

N_EXPECTED = 31
MIN_COMPLETE_CASES = 28
Z_DDOF = 1
ALPHA = 0.05
VIF_THRESHOLD = 5.0
CORRELATION_THRESHOLD = 0.70
LOO_RELATIVE_CHANGE_THRESHOLD_PCT = 30.0
SIGN_ZERO_TOL = 1e-12

OUTCOME_S = "settlement_to_fund_expenditure_ratio"
OUTCOME_LOG_S = "log_settlement_to_fund_expenditure_ratio"

PREDICTOR_LABELS = {
    "z_log_gdp_per_capita": "z(log GDP per capita)",
    "z_elderly_dependency_ratio": "z(elderly dependency ratio)",
    "z_health_beds_per_1000": "z(health-institution beds per 1,000 residents)",
    "z_log_resident_population": "z(log resident population)",
}

ALL_PREDICTORS = list(PREDICTOR_LABELS)
ADJUSTED_PREDICTORS = ALL_PREDICTORS[:3]

CSV_COLUMNS = [
    "record_type",
    "model_name",
    "outcome",
    "jurisdiction_name_cn",
    "variable",
    "variable_2",
    "n",
    "k_predictors",
    "estimate",
    "std_error",
    "statistic",
    "df_resid",
    "p_value",
    "p_value_holm",
    "ci95_low",
    "ci95_high",
    "exp_percent_change",
    "exp_ci95_low_percent_change",
    "exp_ci95_high_percent_change",
    "sign",
    "full_estimate",
    "loo_estimate",
    "full_sign",
    "loo_sign",
    "relative_change_pct",
    "threshold",
    "value",
    "value_2",
    "flag",
    "note",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def finite_float(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def sign_label(value: float) -> str:
    if value > SIGN_ZERO_TOL:
        return "positive"
    if value < -SIGN_ZERO_TOL:
        return "negative"
    return "zero"


def standardize(series: pd.Series) -> tuple[pd.Series, dict[str, float]]:
    mean = float(series.mean())
    sd = float(series.std(ddof=Z_DDOF))
    if not math.isfinite(sd) or sd <= 0:
        raise ValueError(f"Cannot standardize {series.name}: non-positive SD {sd}")
    return (series - mean) / sd, {"mean": mean, "sample_sd": sd, "ddof": Z_DDOF}


def exp_percent(beta: float) -> float:
    return 100.0 * math.expm1(beta)


def fit_ols(
    y: pd.Series,
    predictors: pd.DataFrame,
    *,
    model_name: str,
    outcome_name: str,
    exponentiate_predictors: bool,
) -> tuple[Any, dict[str, Any]]:
    design = sm.add_constant(predictors, has_constant="add")
    fit = sm.OLS(y, design).fit(cov_type="HC3", use_t=True)
    ci = fit.conf_int(alpha=ALPHA)
    coefficients: list[dict[str, Any]] = []

    for term in design.columns:
        beta = float(fit.params[term])
        low = float(ci.loc[term, 0])
        high = float(ci.loc[term, 1])
        is_predictor = term != "const"
        coefficient = {
            "term": term,
            "label": "Intercept" if term == "const" else PREDICTOR_LABELS[term],
            "estimate": beta,
            "std_error_hc3": float(fit.bse[term]),
            "t_statistic": float(fit.tvalues[term]),
            "df_resid": float(fit.df_resid),
            "p_value": float(fit.pvalues[term]),
            "ci95_low": low,
            "ci95_high": high,
            "sign": sign_label(beta),
            "exp_percent_change": (
                exp_percent(beta) if exponentiate_predictors and is_predictor else None
            ),
            "exp_ci95_low_percent_change": (
                exp_percent(low) if exponentiate_predictors and is_predictor else None
            ),
            "exp_ci95_high_percent_change": (
                exp_percent(high) if exponentiate_predictors and is_predictor else None
            ),
        }
        coefficients.append(coefficient)

    result = {
        "model_name": model_name,
        "outcome": outcome_name,
        "predictors": list(predictors.columns),
        "n": int(fit.nobs),
        "k_predictors": int(predictors.shape[1]),
        "covariance": "HC3",
        "reference_distribution": "two-sided t with residual degrees of freedom",
        "df_resid": float(fit.df_resid),
        "r_squared": float(fit.rsquared),
        "adjusted_r_squared": float(fit.rsquared_adj),
        "aic": float(fit.aic),
        "bic": float(fit.bic),
        "coefficients": coefficients,
    }
    return fit, result


def coefficient_by_term(model: dict[str, Any], term: str) -> dict[str, Any]:
    return next(item for item in model["coefficients"] if item["term"] == term)


def fit_huber_rlm(
    y: pd.Series, predictors: pd.DataFrame, *, model_name: str, outcome_name: str
) -> tuple[Any, dict[str, Any]]:
    design = sm.add_constant(predictors, has_constant="add")
    fit = sm.RLM(y, design, M=sm.robust.norms.HuberT()).fit()
    ci = fit.conf_int(alpha=ALPHA)
    coefficients: list[dict[str, Any]] = []

    for term in design.columns:
        beta = float(fit.params[term])
        low = float(ci.loc[term, 0])
        high = float(ci.loc[term, 1])
        is_predictor = term != "const"
        coefficients.append(
            {
                "term": term,
                "label": "Intercept" if term == "const" else PREDICTOR_LABELS[term],
                "estimate": beta,
                "std_error": float(fit.bse[term]),
                "z_statistic": float(fit.tvalues[term]),
                "p_value_normal_approximation": float(fit.pvalues[term]),
                "ci95_low_normal_approximation": low,
                "ci95_high_normal_approximation": high,
                "sign": sign_label(beta),
                "exp_percent_change": exp_percent(beta) if is_predictor else None,
                "exp_ci95_low_percent_change": exp_percent(low) if is_predictor else None,
                "exp_ci95_high_percent_change": exp_percent(high) if is_predictor else None,
            }
        )

    iteration = fit.fit_history.get("iteration")
    result = {
        "model_name": model_name,
        "outcome": outcome_name,
        "predictors": list(predictors.columns),
        "n": int(len(y)),
        "k_predictors": int(predictors.shape[1]),
        "estimator": "statsmodels RLM with HuberT norm",
        "scale_estimator": "MAD default",
        "scale": float(fit.scale),
        "iterations": int(iteration) if iteration is not None else None,
        "inference_note": "RLM uncertainty uses statsmodels' asymptotic normal approximation.",
        "coefficients": coefficients,
    }
    return fit, result


def blank_csv_record(record_type: str, **updates: Any) -> dict[str, Any]:
    record = {column: "" for column in CSV_COLUMNS}
    record["record_type"] = record_type
    record.update(updates)
    return record


def model_to_csv_records(model: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for coefficient in model["coefficients"]:
        is_rlm = "std_error" in coefficient and "std_error_hc3" not in coefficient
        records.append(
            blank_csv_record(
                "model_coefficient",
                model_name=model["model_name"],
                outcome=model["outcome"],
                variable=coefficient["term"],
                n=model["n"],
                k_predictors=model["k_predictors"],
                estimate=coefficient["estimate"],
                std_error=(
                    coefficient["std_error"] if is_rlm else coefficient["std_error_hc3"]
                ),
                statistic=(
                    coefficient["z_statistic"] if is_rlm else coefficient["t_statistic"]
                ),
                df_resid="" if is_rlm else coefficient["df_resid"],
                p_value=(
                    coefficient["p_value_normal_approximation"]
                    if is_rlm
                    else coefficient["p_value"]
                ),
                p_value_holm=coefficient.get("p_value_holm", ""),
                ci95_low=(
                    coefficient["ci95_low_normal_approximation"]
                    if is_rlm
                    else coefficient["ci95_low"]
                ),
                ci95_high=(
                    coefficient["ci95_high_normal_approximation"]
                    if is_rlm
                    else coefficient["ci95_high"]
                ),
                exp_percent_change=coefficient.get("exp_percent_change", ""),
                exp_ci95_low_percent_change=coefficient.get(
                    "exp_ci95_low_percent_change", ""
                ),
                exp_ci95_high_percent_change=coefficient.get(
                    "exp_ci95_high_percent_change", ""
                ),
                sign=coefficient["sign"],
                flag=coefficient.get("holm_reject_alpha_0_05", ""),
                note=(
                    "RLM asymptotic normal inference"
                    if is_rlm
                    else "OLS HC3 with residual-df t inference"
                ),
            )
        )
    return records


def assert_required_data(frame: pd.DataFrame) -> dict[str, Any]:
    required_columns = [
        "jurisdiction_name_cn",
        "nbs_province_order",
        "additional_settlement_100m_cny",
        "approved_case_fund_expenditure_100m_cny",
        "resident_population_10k_2024",
        "gdp_per_capita_cny_2024",
        "health_beds_total_10k_2024",
        "elderly_dependency_ratio_pct_2024",
    ]
    missing_columns = sorted(set(required_columns) - set(frame.columns))
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    duplicate_jurisdictions = frame.loc[
        frame["jurisdiction_name_cn"].duplicated(keep=False), "jurisdiction_name_cn"
    ].tolist()
    numeric_columns = [column for column in required_columns if column != "jurisdiction_name_cn"]
    missing_counts = frame[required_columns].isna().sum().astype(int).to_dict()
    finite = np.isfinite(frame[numeric_columns].to_numpy(dtype=float)).all()
    expected_order = list(range(1, N_EXPECTED + 1))
    observed_order = frame["nbs_province_order"].astype(int).tolist()

    validation = {
        "row_count": int(len(frame)),
        "expected_row_count": N_EXPECTED,
        "jurisdiction_count_unique": int(frame["jurisdiction_name_cn"].nunique()),
        "duplicate_jurisdictions": duplicate_jurisdictions,
        "missing_counts_required_fields": missing_counts,
        "all_required_numeric_values_finite": bool(finite),
        "nbs_order_is_exact_1_to_31": observed_order == expected_order,
    }
    failures = [
        validation["row_count"] != N_EXPECTED,
        validation["jurisdiction_count_unique"] != N_EXPECTED,
        bool(duplicate_jurisdictions),
        any(missing_counts.values()),
        not finite,
        not validation["nbs_order_is_exact_1_to_31"],
    ]
    validation["pass"] = not any(failures)
    if not validation["pass"]:
        raise ValueError(f"Frozen linked data failed validation: {validation}")
    return validation


def prepare_analysis_data(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    data = frame.copy()
    data[OUTCOME_S] = (
        data["additional_settlement_100m_cny"]
        / data["approved_case_fund_expenditure_100m_cny"]
    )
    if (data[OUTCOME_S] <= 0).any():
        offenders = data.loc[data[OUTCOME_S] <= 0, "jurisdiction_name_cn"].tolist()
        raise ValueError(f"Non-positive S prevents log model: {offenders}")
    data[OUTCOME_LOG_S] = np.log(data[OUTCOME_S])

    data["log_gdp_per_capita"] = np.log(data["gdp_per_capita_cny_2024"])
    data["health_beds_per_1000"] = (
        1000.0
        * data["health_beds_total_10k_2024"]
        / data["resident_population_10k_2024"]
    )
    data["log_resident_population"] = np.log(data["resident_population_10k_2024"])

    raw_to_z = {
        "log_gdp_per_capita": "z_log_gdp_per_capita",
        "elderly_dependency_ratio_pct_2024": "z_elderly_dependency_ratio",
        "health_beds_per_1000": "z_health_beds_per_1000",
        "log_resident_population": "z_log_resident_population",
    }
    standardization: dict[str, Any] = {}
    for raw, standardized in raw_to_z.items():
        data[standardized], parameters = standardize(data[raw])
        standardization[standardized] = {
            "source_variable": raw,
            **parameters,
            "z_mean_check": float(data[standardized].mean()),
            "z_sample_sd_check": float(data[standardized].std(ddof=Z_DDOF)),
        }

    required_analysis_columns = [OUTCOME_S, OUTCOME_LOG_S, *ALL_PREDICTORS]
    complete_case_count = int(data[required_analysis_columns].notna().all(axis=1).sum())
    metadata = {
        "standardization": standardization,
        "complete_case_count": complete_case_count,
        "all_S_positive": bool((data[OUTCOME_S] > 0).all()),
        "all_S_at_most_one": bool((data[OUTCOME_S] <= 1).all()),
        "S_min": float(data[OUTCOME_S].min()),
        "S_max": float(data[OUTCOME_S].max()),
    }
    return data, metadata


def build_vif(predictors: pd.DataFrame) -> list[dict[str, Any]]:
    values = predictors.to_numpy(dtype=float)
    output: list[dict[str, Any]] = []
    for index, predictor in enumerate(predictors.columns):
        vif = float(variance_inflation_factor(values, index))
        output.append(
            {
                "predictor": predictor,
                "vif": vif,
                "tolerance": 1.0 / vif,
                "threshold": VIF_THRESHOLD,
                "vif_ge_5": bool(vif >= VIF_THRESHOLD),
            }
        )
    return output


def build_correlations(predictors: pd.DataFrame) -> dict[str, Any]:
    matrix = predictors.corr(method="pearson")
    pairs: list[dict[str, Any]] = []
    columns = list(predictors.columns)
    for left_index, left in enumerate(columns):
        for right in columns[left_index + 1 :]:
            r_value = float(matrix.loc[left, right])
            pairs.append(
                {
                    "predictor_1": left,
                    "predictor_2": right,
                    "pearson_r": r_value,
                    "abs_r_ge_0_70": bool(abs(r_value) >= CORRELATION_THRESHOLD),
                    "both_in_adjusted_model": bool(
                        left in ADJUSTED_PREDICTORS and right in ADJUSTED_PREDICTORS
                    ),
                }
            )
    return {
        "threshold_absolute_r": CORRELATION_THRESHOLD,
        "matrix": {
            row: {column: float(matrix.loc[row, column]) for column in columns}
            for row in columns
        },
        "pairs": pairs,
    }


def build_influence(
    y: pd.Series, predictors: pd.DataFrame, jurisdictions: Iterable[str]
) -> dict[str, Any]:
    design = sm.add_constant(predictors, has_constant="add")
    ordinary_fit = sm.OLS(y, design).fit()
    influence = ordinary_fit.get_influence()
    cooks = np.asarray(influence.cooks_distance[0], dtype=float)
    leverage = np.asarray(influence.hat_matrix_diag, dtype=float)
    n = len(y)
    k = predictors.shape[1]
    cook_threshold = 4.0 / n
    leverage_threshold = 2.0 * (k + 1) / n
    records: list[dict[str, Any]] = []

    for jurisdiction, cook, hat in zip(jurisdictions, cooks, leverage, strict=True):
        records.append(
            {
                "jurisdiction_name_cn": jurisdiction,
                "cook_distance": float(cook),
                "cook_gt_4_over_n": bool(cook > cook_threshold),
                "leverage": float(hat),
                "leverage_gt_2_kplus1_over_n": bool(hat > leverage_threshold),
            }
        )

    return {
        "model": "adjusted_logS_three_covariates",
        "n": n,
        "k_predictors": k,
        "cook_threshold_4_over_n": cook_threshold,
        "leverage_threshold_2_kplus1_over_n": leverage_threshold,
        "cook_flagged_jurisdictions": [
            row["jurisdiction_name_cn"] for row in records if row["cook_gt_4_over_n"]
        ],
        "leverage_flagged_jurisdictions": [
            row["jurisdiction_name_cn"]
            for row in records
            if row["leverage_gt_2_kplus1_over_n"]
        ],
        "records": records,
    }


def build_loo(
    data: pd.DataFrame, full_model: dict[str, Any]
) -> dict[str, Any]:
    full_betas = {
        predictor: float(coefficient_by_term(full_model, predictor)["estimate"])
        for predictor in ADJUSTED_PREDICTORS
    }
    records: list[dict[str, Any]] = []

    for omitted_index, row in data.iterrows():
        retained = data.index != omitted_index
        design = sm.add_constant(data.loc[retained, ADJUSTED_PREDICTORS], has_constant="add")
        fit = sm.OLS(data.loc[retained, OUTCOME_LOG_S], design).fit(cov_type="HC3", use_t=True)
        jurisdiction = str(row["jurisdiction_name_cn"])
        for predictor in ADJUSTED_PREDICTORS:
            full_beta = full_betas[predictor]
            loo_beta = float(fit.params[predictor])
            full_sign = sign_label(full_beta)
            loo_sign = sign_label(loo_beta)
            if abs(full_beta) <= SIGN_ZERO_TOL:
                relative_change_pct = None
                relative_change_gt_30 = True
            else:
                relative_change_pct = 100.0 * abs(loo_beta - full_beta) / abs(full_beta)
                relative_change_gt_30 = (
                    relative_change_pct > LOO_RELATIVE_CHANGE_THRESHOLD_PCT
                )
            records.append(
                {
                    "omitted_jurisdiction": jurisdiction,
                    "predictor": predictor,
                    "full_beta": full_beta,
                    "loo_beta": loo_beta,
                    "full_sign": full_sign,
                    "loo_sign": loo_sign,
                    "sign_changed": full_sign != loo_sign,
                    "relative_change_pct": relative_change_pct,
                    "relative_change_gt_30pct": bool(relative_change_gt_30),
                }
            )

    by_predictor: list[dict[str, Any]] = []
    for predictor in ADJUSTED_PREDICTORS:
        subset = [record for record in records if record["predictor"] == predictor]
        relative_values = [
            record["relative_change_pct"]
            for record in subset
            if record["relative_change_pct"] is not None
        ]
        by_predictor.append(
            {
                "predictor": predictor,
                "full_beta": full_betas[predictor],
                "full_sign": sign_label(full_betas[predictor]),
                "sign_change_count": sum(record["sign_changed"] for record in subset),
                "relative_change_gt_30pct_count": sum(
                    record["relative_change_gt_30pct"] for record in subset
                ),
                "maximum_relative_change_pct": max(relative_values) if relative_values else None,
                "jurisdictions_with_sign_change": [
                    record["omitted_jurisdiction"]
                    for record in subset
                    if record["sign_changed"]
                ],
                "jurisdictions_with_relative_change_gt_30pct": [
                    record["omitted_jurisdiction"]
                    for record in subset
                    if record["relative_change_gt_30pct"]
                ],
            }
        )

    any_sign_change = any(record["sign_changed"] for record in records)
    any_relative_change_gt_30 = any(
        record["relative_change_gt_30pct"] for record in records
    )
    return {
        "model": "adjusted_logS_three_covariates",
        "standardization_during_loo": "fixed at full-sample means and sample SDs",
        "relative_change_definition": "100 * abs(beta_LOO - beta_full) / abs(beta_full)",
        "relative_change_threshold_pct": LOO_RELATIVE_CHANGE_THRESHOLD_PCT,
        "records": records,
        "by_predictor": by_predictor,
        "gate": {
            "any_sign_change": any_sign_change,
            "any_relative_change_gt_30pct": any_relative_change_gt_30,
            "pass_no_sign_change_and_no_relative_change_gt_30pct": not (
                any_sign_change or any_relative_change_gt_30
            ),
        },
    }


def sanitize_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): sanitize_for_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_for_json(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return finite_float(value)
    return value


def main() -> None:
    for required_path in (DATA_PATH, SAP_PATH, AMENDMENT_PATH):
        if not required_path.exists():
            raise FileNotFoundError(required_path)

    frame = pd.read_csv(DATA_PATH)
    validation = assert_required_data(frame)
    data, preparation = prepare_analysis_data(frame)

    univariable_models: list[dict[str, Any]] = []
    raw_target_p_values: list[float] = []
    for predictor in ALL_PREDICTORS:
        model_name = f"univariable_logS__{predictor}"
        _, model = fit_ols(
            data[OUTCOME_LOG_S],
            data[[predictor]],
            model_name=model_name,
            outcome_name=OUTCOME_LOG_S,
            exponentiate_predictors=True,
        )
        univariable_models.append(model)
        raw_target_p_values.append(float(coefficient_by_term(model, predictor)["p_value"]))

    rejected, holm_p_values, _, _ = multipletests(
        raw_target_p_values, alpha=ALPHA, method="holm"
    )
    holm_family: list[dict[str, Any]] = []
    for predictor, model, raw_p, adjusted_p, reject in zip(
        ALL_PREDICTORS,
        univariable_models,
        raw_target_p_values,
        holm_p_values,
        rejected,
        strict=True,
    ):
        coefficient = coefficient_by_term(model, predictor)
        coefficient["p_value_holm"] = float(adjusted_p)
        coefficient["holm_reject_alpha_0_05"] = bool(reject)
        holm_family.append(
            {
                "predictor": predictor,
                "raw_p_value": float(raw_p),
                "holm_adjusted_p_value": float(adjusted_p),
                "reject_at_alpha_0_05": bool(reject),
            }
        )

    _, adjusted_model = fit_ols(
        data[OUTCOME_LOG_S],
        data[ADJUSTED_PREDICTORS],
        model_name="adjusted_logS_three_covariates",
        outcome_name=OUTCOME_LOG_S,
        exponentiate_predictors=True,
    )

    vif = build_vif(data[ADJUSTED_PREDICTORS])
    correlations = build_correlations(data[ALL_PREDICTORS])
    influence = build_influence(
        data[OUTCOME_LOG_S],
        data[ADJUSTED_PREDICTORS],
        data["jurisdiction_name_cn"].astype(str).tolist(),
    )
    loo = build_loo(data, adjusted_model)

    _, huber_model = fit_huber_rlm(
        data[OUTCOME_LOG_S],
        data[ADJUSTED_PREDICTORS],
        model_name="sensitivity_huber_rlm_logS_three_covariates",
        outcome_name=OUTCOME_LOG_S,
    )
    _, raw_s_model = fit_ols(
        data[OUTCOME_S],
        data[ADJUSTED_PREDICTORS],
        model_name="sensitivity_ols_rawS_three_covariates",
        outcome_name=OUTCOME_S,
        exponentiate_predictors=False,
    )

    direction_comparison: list[dict[str, Any]] = []
    for predictor in ADJUSTED_PREDICTORS:
        primary = coefficient_by_term(adjusted_model, predictor)
        huber = coefficient_by_term(huber_model, predictor)
        raw_s = coefficient_by_term(raw_s_model, predictor)
        all_match = primary["sign"] == huber["sign"] == raw_s["sign"]
        direction_comparison.append(
            {
                "predictor": predictor,
                "primary_logS_ols_beta": primary["estimate"],
                "primary_sign": primary["sign"],
                "huber_logS_beta": huber["estimate"],
                "huber_sign": huber["sign"],
                "rawS_ols_beta": raw_s["estimate"],
                "rawS_sign": raw_s["sign"],
                "all_three_directions_match": all_match,
            }
        )

    adjusted_correlation_flags = [
        pair
        for pair in correlations["pairs"]
        if pair["both_in_adjusted_model"] and pair["abs_r_ge_0_70"]
    ]
    regression_gate = {
        "complete_case_count_at_least_28": (
            preparation["complete_case_count"] >= MIN_COMPLETE_CASES
        ),
        "all_S_positive": preparation["all_S_positive"],
        "all_adjusted_vif_below_5": not any(item["vif_ge_5"] for item in vif),
        "no_adjusted_covariate_pair_abs_r_ge_0_70": not adjusted_correlation_flags,
        "loo_gate_pass": loo["gate"][
            "pass_no_sign_change_and_no_relative_change_gt_30pct"
        ],
        "sensitivity_directions_all_match": all(
            item["all_three_directions_match"] for item in direction_comparison
        ),
    }
    regression_gate["pass_for_stable_main_text_association_interpretation"] = all(
        [
            regression_gate["complete_case_count_at_least_28"],
            regression_gate["all_S_positive"],
            regression_gate["all_adjusted_vif_below_5"],
            regression_gate["no_adjusted_covariate_pair_abs_r_ge_0_70"],
            regression_gate["loo_gate_pass"],
        ]
    )

    payload = {
        "schema_version": "independent_regression_check.v1",
        "independence_statement": {
            "analytical_basis": [
                str(SAP_PATH.relative_to(BASE_DIR)),
                str(AMENDMENT_PATH.relative_to(BASE_DIR)),
                str(DATA_PATH.relative_to(BASE_DIR)),
            ],
            "primary_analysis_code_or_results_used": False,
            "note": "This implementation was authored independently from the frozen SAP inputs.",
        },
        "input_fingerprints_sha256": {
            str(SAP_PATH.relative_to(BASE_DIR)): sha256_file(SAP_PATH),
            str(AMENDMENT_PATH.relative_to(BASE_DIR)): sha256_file(AMENDMENT_PATH),
            str(DATA_PATH.relative_to(BASE_DIR)): sha256_file(DATA_PATH),
        },
        "software": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "statsmodels": statsmodels.__version__,
        },
        "analysis_conventions": {
            "standardization": "full-sample z score using sample SD (ddof=1)",
            "ols_covariance": "HC3",
            "ols_reference_distribution": "two-sided t with residual degrees of freedom",
            "univariable_multiple_testing": "Holm correction across four prespecified predictor p-values",
            "coefficient_interpretation_log_outcome": "100 * (exp(beta) - 1) percent change per 1-SD predictor increase",
            "cook_threshold": "4/n",
            "leverage_threshold": "2*(k+1)/n, k excludes intercept",
            "loo_standardization": "full-sample z scores held fixed while each province is omitted",
        },
        "data_validation": validation,
        "analysis_data_summary": preparation,
        "univariable_models": univariable_models,
        "holm_family": {
            "method": "Holm",
            "alpha": ALPHA,
            "family_size": len(holm_family),
            "tests": holm_family,
        },
        "adjusted_model": adjusted_model,
        "diagnostics": {
            "vif_adjusted_predictors": vif,
            "pearson_correlations_all_four_predictors": correlations,
            "influence_adjusted_model": influence,
        },
        "leave_one_out": loo,
        "sensitivity_models": {
            "huber_rlm_logS": huber_model,
            "ols_rawS_hc3": raw_s_model,
            "direction_comparison": direction_comparison,
        },
        "regression_gate": regression_gate,
    }

    csv_records: list[dict[str, Any]] = []
    for standardized, parameters in preparation["standardization"].items():
        csv_records.append(
            blank_csv_record(
                "standardization",
                variable=standardized,
                value=parameters["mean"],
                value_2=parameters["sample_sd"],
                note="value=source mean; value_2=sample SD; ddof=1",
            )
        )

    for model in [*univariable_models, adjusted_model, huber_model, raw_s_model]:
        csv_records.extend(model_to_csv_records(model))

    for item in vif:
        csv_records.append(
            blank_csv_record(
                "vif",
                model_name="adjusted_logS_three_covariates",
                variable=item["predictor"],
                threshold=item["threshold"],
                value=item["vif"],
                value_2=item["tolerance"],
                flag=item["vif_ge_5"],
                note="flag=True means VIF >= 5",
            )
        )

    for pair in correlations["pairs"]:
        csv_records.append(
            blank_csv_record(
                "pearson_correlation",
                variable=pair["predictor_1"],
                variable_2=pair["predictor_2"],
                threshold=CORRELATION_THRESHOLD,
                value=pair["pearson_r"],
                flag=pair["abs_r_ge_0_70"],
                note=(
                    "both adjusted predictors"
                    if pair["both_in_adjusted_model"]
                    else "includes population sensitivity predictor"
                ),
            )
        )

    for row in influence["records"]:
        csv_records.append(
            blank_csv_record(
                "influence_cook",
                model_name=influence["model"],
                jurisdiction_name_cn=row["jurisdiction_name_cn"],
                variable="cook_distance",
                threshold=influence["cook_threshold_4_over_n"],
                value=row["cook_distance"],
                flag=row["cook_gt_4_over_n"],
                note="flag=True means Cook distance > 4/n",
            )
        )
        csv_records.append(
            blank_csv_record(
                "influence_leverage",
                model_name=influence["model"],
                jurisdiction_name_cn=row["jurisdiction_name_cn"],
                variable="leverage",
                threshold=influence["leverage_threshold_2_kplus1_over_n"],
                value=row["leverage"],
                flag=row["leverage_gt_2_kplus1_over_n"],
                note="flag=True means leverage > 2*(k+1)/n",
            )
        )

    for row in loo["records"]:
        csv_records.append(
            blank_csv_record(
                "leave_one_out_coefficient",
                model_name=loo["model"],
                jurisdiction_name_cn=row["omitted_jurisdiction"],
                variable=row["predictor"],
                full_estimate=row["full_beta"],
                loo_estimate=row["loo_beta"],
                full_sign=row["full_sign"],
                loo_sign=row["loo_sign"],
                relative_change_pct=row["relative_change_pct"],
                threshold=LOO_RELATIVE_CHANGE_THRESHOLD_PCT,
                flag=(row["sign_changed"] or row["relative_change_gt_30pct"]),
                note=(
                    f"sign_changed={row['sign_changed']}; "
                    f"relative_change_gt_30pct={row['relative_change_gt_30pct']}"
                ),
            )
        )

    for row in direction_comparison:
        csv_records.append(
            blank_csv_record(
                "sensitivity_direction",
                variable=row["predictor"],
                estimate=row["primary_logS_ols_beta"],
                value=row["huber_logS_beta"],
                value_2=row["rawS_ols_beta"],
                sign=row["primary_sign"],
                flag=not row["all_three_directions_match"],
                note=(
                    f"primary={row['primary_sign']}; huber={row['huber_sign']}; "
                    f"rawS={row['rawS_sign']}; flag=True means mismatch"
                ),
            )
        )

    for gate_name, passed in regression_gate.items():
        csv_records.append(
            blank_csv_record(
                "regression_gate",
                variable=gate_name,
                flag=bool(passed),
                note="For gate rows, flag=True means criterion passed.",
            )
        )

    sanitized_payload = sanitize_for_json(payload)
    JSON_PATH.write_text(
        json.dumps(sanitized_payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    pd.DataFrame(csv_records, columns=CSV_COLUMNS).to_csv(
        CSV_PATH, index=False, encoding="utf-8", lineterminator="\n"
    )

    print(
        json.dumps(
            {
                "json": str(JSON_PATH),
                "csv": str(CSV_PATH),
                "n": len(data),
                "univariable_models": len(univariable_models),
                "adjusted_predictors": len(ADJUSTED_PREDICTORS),
                "loo_records": len(loo["records"]),
                "regression_gate": regression_gate,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
