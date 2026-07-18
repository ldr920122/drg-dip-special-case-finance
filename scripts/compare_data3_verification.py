#!/usr/bin/env python3
"""Compare primary Data 3 outputs with two independently authored checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT = Path(__file__).resolve().parents[1]
MAIN_SUMMARY = PROJECT / "analysis-output" / "summary_metrics.json"
MAIN_GATE = PROJECT / "analysis-output" / "diagnostics" / "model_gate.json"
MAIN_UNIVARIATE = PROJECT / "analysis-output" / "tables" / "table3_univariable_models.csv"
MAIN_ADJUSTED = PROJECT / "analysis-output" / "tables" / "table3_adjusted_model.csv"
MAIN_DATA31 = PROJECT / "analysis-output" / "data" / "analysis_dataset_31.csv"
INDEPENDENT_DESC = PROJECT / "verification" / "independent_descriptive_check.json"
INDEPENDENT_REG = PROJECT / "verification" / "independent_regression_check.json"
OUT_JSON = PROJECT / "verification" / "data3_crosscheck_report.json"
OUT_MD = PROJECT / "verification" / "data3_crosscheck_report.md"

DESC_TOL = 1e-10
REG_TOL = 1e-8


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def compare(records: list[dict[str, Any]], name: str, primary: float, independent: float, tolerance: float) -> None:
    difference = abs(float(primary) - float(independent))
    records.append(
        {
            "metric": name,
            "primary": float(primary),
            "independent": float(independent),
            "absolute_difference": difference,
            "tolerance": tolerance,
            "pass": difference <= tolerance,
        }
    )


def main() -> None:
    primary = load_json(MAIN_SUMMARY)
    primary_gate = load_json(MAIN_GATE)
    independent_desc = load_json(INDEPENDENT_DESC)
    independent_reg = load_json(INDEPENDENT_REG)
    primary_uni = pd.read_csv(MAIN_UNIVARIATE)
    primary_adj = pd.read_csv(MAIN_ADJUSTED)
    primary_data31 = pd.read_csv(MAIN_DATA31)
    records: list[dict[str, Any]] = []

    national_map = {
        "national.ratio_official": (
            primary["national"]["supplemental_to_fund_ratio_official_denominator"],
            independent_desc["national"]["supplemental_to_fund_ratio_official_denominator_pct"] / 100,
        ),
        "national.ratio_row_sum": (
            primary["national"]["supplemental_to_fund_ratio_row_sum_denominator"],
            independent_desc["national"]["supplemental_to_fund_ratio_province_sum_denominator_pct"] / 100,
        ),
        "national.approval_rate": (
            primary["national"]["approval_rate"],
            independent_desc["national"]["approval_rate_pct"] / 100,
        ),
        "national.additional_per_approved": (
            primary["national"]["additional_per_approved_cny"],
            independent_desc["national"]["additional_cny_per_approved_case"],
        ),
    }
    for name, (left, right) in national_map.items():
        compare(records, name, left, right, DESC_TOL)

    distribution_map = {
        "supplemental_to_fund_ratio": "supplemental_to_fund_ratio_pct",
        "approval_rate": "approval_rate_pct",
        "additional_per_approved_cny": "additional_cny_per_approved_case",
        "fund_per_approved_cny": "fund_expenditure_cny_per_approved_case",
    }
    for primary_name, independent_name in distribution_map.items():
        for statistic in ["mean", "median", "q1", "q3", "iqr", "minimum", "maximum"]:
            left = primary["distributions"][primary_name][statistic]
            right = independent_desc["jurisdiction_distribution_summaries"][independent_name][statistic]
            if independent_name.endswith("_pct"):
                right /= 100
            compare(records, f"distribution.{primary_name}.{statistic}", left, right, DESC_TOL)

    for distribution in ["approved_cases", "additional_settlement", "approved_case_fund_expenditure"]:
        for metric in ["cr4", "cr8", "hhi", "effective_n", "gini"]:
            compare(
                records,
                f"concentration.{distribution}.{metric}",
                primary["concentration"][distribution][metric],
                independent_desc["concentration"][distribution][metric],
                DESC_TOL,
            )
        compare(
            records,
            f"concentration.{distribution}.normalized_hhi",
            primary["concentration"][distribution]["normalized_hhi"],
            independent_desc["concentration"][distribution]["standardized_hhi"],
            DESC_TOL,
        )
    compare(
        records,
        "mismatch.total_variation_d",
        primary["mismatch_total_variation_d"],
        independent_desc["shares_and_mismatch"]["approved_vs_additional_share_mismatch_d"],
        DESC_TOL,
    )

    loo_map = {
        "median_supplemental_to_fund_ratio": ("median_supplemental_to_fund_ratio_pct", 100),
        "gini_additional_settlement": ("gini_additional_settlement", 1),
        "hhi_additional_settlement": ("hhi_additional_settlement", 1),
        "mismatch_total_variation_d": ("approved_vs_additional_share_mismatch_d", 1),
    }
    for primary_name, (independent_name, scale) in loo_map.items():
        for endpoint in ["minimum", "maximum"]:
            compare(
                records,
                f"loo.{primary_name}.{endpoint}",
                primary["descriptive_leave_one_out_stability"][primary_name][endpoint],
                independent_desc["leave_one_out_ranges"][independent_name][endpoint]["value"] / scale,
                DESC_TOL,
            )

    standardized_map = {
        "applications_per_10k_prior_discharges": ("applications_per_10k_prior_year_discharges", 1),
        "approved_per_10k_prior_discharges": ("approved_per_10k_prior_year_discharges", 1),
        "applications_per_100k_prior_enrolled": ("applications_per_10k_insured", 10),
        "approved_per_100k_prior_enrolled": ("approved_per_10k_insured", 10),
        "additional_cny_per_prior_discharge": ("additional_cny_per_prior_year_discharge", 1),
        "additional_cny_per_prior_enrolled": ("additional_cny_per_insured", 1),
    }
    for primary_name, (independent_name, scale) in standardized_map.items():
        series = primary_data31[primary_name]
        observed = {
            "mean": series.mean(),
            "median": series.median(),
            "q1": series.quantile(0.25),
            "q3": series.quantile(0.75),
            "minimum": series.min(),
            "maximum": series.max(),
        }
        for statistic, left in observed.items():
            right = independent_desc["linked_31province_standardized_summaries"][independent_name][statistic] * scale
            compare(
                records,
                f"standardized_31.{primary_name}.{statistic}",
                left,
                right,
                DESC_TOL,
            )

    name_alias = {"z_health_beds_per_1000": "z_beds_per_1000"}
    for model in independent_reg["univariable_models"]:
        coefficient = model["coefficients"][1]
        predictor_ind = coefficient["term"]
        predictor_main = name_alias.get(predictor_ind, predictor_ind)
        row = primary_uni.loc[primary_uni["predictor"] == predictor_main].iloc[0]
        for main_field, independent_field in [
            ("beta", "estimate"),
            ("hc3_se", "std_error_hc3"),
            ("p_value", "p_value"),
            ("holm_adjusted_p_value", "p_value_holm"),
        ]:
            compare(
                records,
                f"univariable.{predictor_main}.{main_field}",
                row[main_field],
                coefficient[independent_field],
                REG_TOL,
            )

    independent_adj_coefficients = {
        item["term"]: item
        for item in independent_reg["adjusted_model"]["coefficients"]
        if item["term"] != "const"
    }
    for predictor_ind, coefficient in independent_adj_coefficients.items():
        predictor_main = name_alias.get(predictor_ind, predictor_ind)
        row = primary_adj.loc[primary_adj["predictor"] == predictor_main].iloc[0]
        for main_field, independent_field in [
            ("beta", "estimate"),
            ("hc3_se", "std_error_hc3"),
            ("p_value", "p_value"),
        ]:
            compare(
                records,
                f"adjusted.{predictor_main}.{main_field}",
                row[main_field],
                coefficient[independent_field],
                REG_TOL,
            )

    independent_vif = {
        name_alias.get(item["predictor"], item["predictor"]): item["vif"]
        for item in independent_reg["diagnostics"]["vif_adjusted_predictors"]
    }
    for item in primary_gate["vif"]:
        compare(
            records,
            f"diagnostic.vif.{item['predictor']}",
            item["vif"],
            independent_vif[item["predictor"]],
            REG_TOL,
        )

    independent_influence = independent_reg["diagnostics"]["influence_adjusted_model"]
    categorical_checks = {
        "cook_flagged_jurisdictions": sorted(primary_gate["cook_flagged_jurisdictions"])
        == sorted(independent_influence["cook_flagged_jurisdictions"]),
        "leverage_flagged_jurisdictions": sorted(primary_gate["leverage_flagged_jurisdictions"])
        == sorted(independent_influence["leverage_flagged_jurisdictions"]),
        "regression_gate_final": primary_gate["eligible_for_main_table"]
        == independent_reg["regression_gate"]["pass_for_stable_main_text_association_interpretation"],
    }
    independent_loo = {
        name_alias.get(item["predictor"], item["predictor"]): item
        for item in independent_reg["leave_one_out"]["by_predictor"]
    }
    for item in primary_gate["leave_one_out_by_covariate"]:
        peer = independent_loo[item["predictor"]]
        compare(
            records,
            f"loo_regression.{item['predictor']}.max_relative_change",
            item["max_relative_change"],
            peer["maximum_relative_change_pct"] / 100,
            REG_TOL,
        )
        categorical_checks[f"loo_regression.{item['predictor']}.sign_flip_count"] = (
            item["sign_flip_count"] == peer["sign_change_count"]
        )
        categorical_checks[f"loo_regression.{item['predictor']}.exceeds_30pct_count"] = (
            item["exceeds_30pct_count"] == peer["relative_change_gt_30pct_count"]
        )

    numeric_pass = all(item["pass"] for item in records)
    categorical_pass = all(categorical_checks.values())
    payload = {
        "schema_version": "data3_crosscheck_report.v1",
        "independence": {
            "primary_script": "scripts/run_data3_analysis.py",
            "independent_descriptive_script": "verification/independent_descriptive_check.py",
            "independent_regression_script": "verification/independent_regression_check.py",
            "primary_did_not_import_independent_outputs": True,
        },
        "tolerances": {"descriptive": DESC_TOL, "regression": REG_TOL},
        "numeric_comparisons": records,
        "categorical_checks": categorical_checks,
        "numeric_check_count": len(records),
        "numeric_max_absolute_difference": max(item["absolute_difference"] for item in records),
        "all_numeric_checks_pass": numeric_pass,
        "all_categorical_checks_pass": categorical_pass,
        "overall_pass": numeric_pass and categorical_pass,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    failed = [item for item in records if not item["pass"]]
    lines = [
        "# Data 3 Independent Cross-check",
        "",
        f"- 结论：**{'PASS' if payload['overall_pass'] else 'FAIL'}**",
        f"- 数值比较：{len(records)}项；失败{len(failed)}项",
        f"- 最大绝对差：`{payload['numeric_max_absolute_difference']:.3e}`",
        f"- 描述/集中度容差：`{DESC_TOL:.0e}`；回归容差：`{REG_TOL:.0e}`",
        "- 主分析脚本未读取独立复算结果；本文件只在两路结果冻结后比较。",
        "",
        "## 分类门禁一致性",
        "",
    ]
    lines.extend(f"- {'PASS' if ok else 'FAIL'}：`{name}`" for name, ok in categorical_checks.items())
    lines.extend(
        [
            "",
            "## 裁决",
            "",
            (
                "两路独立复算与主分析在预设容差内一致；回归LOO稳定性门禁的失败结论亦一致。"
                if payload["overall_pass"]
                else "存在超过容差或分类门禁不一致；解决前Data 3不得通过。"
            ),
            "",
        ]
    )
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"overall_pass": payload["overall_pass"], "checks": len(records)}, ensure_ascii=False))
    if not payload["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
