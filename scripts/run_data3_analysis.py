#!/usr/bin/env python3
"""Run the prespecified Data 3 analysis for the DRG/DIP special-case study.

This script derives all analytical variables from the two frozen raw inputs,
applies the regression eligibility gates, writes machine-readable tables and
source data, and exports publication figures. It does not read any independent
verification output.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pubfig
import scipy
import scipy.stats as st
import statsmodels
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor


PROJECT = Path(__file__).resolve().parents[1]
RAW32 = PROJECT / "data" / "raw_v1.csv"
RAW31 = PROJECT / "data" / "linked_raw_v2.csv"
OUT = PROJECT / "analysis-output"
DATA_OUT = OUT / "data"
TABLE_OUT = OUT / "tables"
FIG_OUT = OUT / "figures"
DIAG_OUT = OUT / "diagnostics"

EXPECTED_SHA256 = {
    RAW32.name: "5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1",
    RAW31.name: "3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942",
}

OFFICIAL_FUND_TOTAL_100M = 612.64
ROUNDING_DELTA_100M = 0.005
MUNICIPALITIES = {"北京", "天津", "上海", "重庆"}

REGION_MAP = {
    "北京": "East",
    "天津": "East",
    "河北": "East",
    "上海": "East",
    "江苏": "East",
    "浙江": "East",
    "福建": "East",
    "山东": "East",
    "广东": "East",
    "海南": "East",
    "山西": "Central",
    "安徽": "Central",
    "江西": "Central",
    "河南": "Central",
    "湖北": "Central",
    "湖南": "Central",
    "内蒙古": "West",
    "广西": "West",
    "重庆": "West",
    "四川": "West",
    "贵州": "West",
    "云南": "West",
    "西藏": "West",
    "陕西": "West",
    "甘肃": "West",
    "青海": "West",
    "宁夏": "West",
    "新疆": "West",
    "辽宁": "Northeast",
    "吉林": "Northeast",
    "黑龙江": "Northeast",
    "兵团": "XPCC",
}

ENGLISH_NAME = {
    "北京": "Beijing",
    "天津": "Tianjin",
    "河北": "Hebei",
    "山西": "Shanxi",
    "内蒙古": "Inner Mongolia",
    "辽宁": "Liaoning",
    "吉林": "Jilin",
    "黑龙江": "Heilongjiang",
    "上海": "Shanghai",
    "江苏": "Jiangsu",
    "浙江": "Zhejiang",
    "安徽": "Anhui",
    "福建": "Fujian",
    "江西": "Jiangxi",
    "山东": "Shandong",
    "河南": "Henan",
    "湖北": "Hubei",
    "湖南": "Hunan",
    "广东": "Guangdong",
    "广西": "Guangxi",
    "海南": "Hainan",
    "重庆": "Chongqing",
    "四川": "Sichuan",
    "贵州": "Guizhou",
    "云南": "Yunnan",
    "西藏": "Tibet",
    "陕西": "Shaanxi",
    "甘肃": "Gansu",
    "青海": "Qinghai",
    "宁夏": "Ningxia",
    "新疆": "Xinjiang",
    "兵团": "XPCC",
}

REGION_COLORS = {
    "East": "#0072B2",
    "Central": "#E69F00",
    "West": "#009E73",
    "Northeast": "#CC79A7",
    "XPCC": "#7F7F7F",
}

MAIN_COVARIATES = [
    "z_log_gdp_per_capita",
    "z_elderly_dependency_ratio",
    "z_beds_per_1000",
]
UNIVARIATE_COVARIATES = MAIN_COVARIATES + ["z_log_resident_population"]
COVARIATE_LABELS = {
    "z_log_gdp_per_capita": "Log GDP per capita (per SD)",
    "z_elderly_dependency_ratio": "Elderly dependency ratio (per SD)",
    "z_beds_per_1000": "Health-care beds per 1,000 (per SD)",
    "z_log_resident_population": "Log resident population (per SD)",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): to_builtin(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if not math.isfinite(float(value)):
            return None
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(to_builtin(payload), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False, encoding="utf-8", float_format="%.17g")


def gini(values: Iterable[float]) -> float:
    x = np.asarray(list(values), dtype=float)
    if len(x) == 0 or np.any(x < 0) or x.sum() <= 0:
        return float("nan")
    return float(np.abs(x[:, None] - x[None, :]).sum() / (2 * len(x) * x.sum()))


def concentration_metrics(values: Iterable[float]) -> dict[str, float]:
    x = np.asarray(list(values), dtype=float)
    shares = x / x.sum()
    descending = np.sort(shares)[::-1]
    hhi = float(np.square(shares).sum())
    n = len(x)
    return {
        "cr4": float(descending[:4].sum()),
        "cr8": float(descending[:8].sum()),
        "hhi": hhi,
        "normalized_hhi": float((hhi - 1 / n) / (1 - 1 / n)),
        "effective_n": float(1 / hhi),
        "gini": gini(x),
    }


def describe(values: Iterable[float]) -> dict[str, float | int]:
    x = np.asarray(list(values), dtype=float)
    q1, median, q3 = np.quantile(x, [0.25, 0.50, 0.75], method="linear")
    p10, p90 = np.quantile(x, [0.10, 0.90], method="linear")
    return {
        "n": int(len(x)),
        "mean": float(np.mean(x)),
        "sd": float(np.std(x, ddof=1)),
        "median": float(median),
        "q1": float(q1),
        "q3": float(q3),
        "iqr": float(q3 - q1),
        "mad": float(np.median(np.abs(x - median))),
        "p10": float(p10),
        "p90": float(p90),
        "p90_p10_ratio": float(p90 / p10) if p10 > 0 else float("nan"),
        "minimum": float(np.min(x)),
        "maximum": float(np.max(x)),
    }


def holm_adjust(pvalues: list[float]) -> list[float]:
    return multipletests(pvalues, method="holm")[1].tolist()


def prepare_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    for input_path in (RAW32, RAW31):
        observed = sha256(input_path)
        expected = EXPECTED_SHA256[input_path.name]
        if observed != expected:
            raise RuntimeError(f"Frozen input hash mismatch: {input_path} {observed} != {expected}")

    raw = pd.read_csv(RAW32)
    linked = pd.read_csv(RAW31)
    if len(raw) != 32 or len(linked) != 31:
        raise RuntimeError("Unexpected analysis-set row count")
    if raw["jurisdiction_name_cn"].duplicated().any() or linked["jurisdiction_name_cn"].duplicated().any():
        raise RuntimeError("Duplicate jurisdiction key")

    numeric_positive = [
        "applications_n",
        "approved_n",
        "additional_settlement_100m_cny",
        "approved_case_fund_expenditure_100m_cny",
    ]
    if (raw[numeric_positive] <= 0).any().any():
        raise RuntimeError("Non-positive core value")
    if (raw["approved_n"] > raw["applications_n"]).any():
        raise RuntimeError("Approved cases exceed applications")

    raw["jurisdiction_name_en"] = raw["jurisdiction_name_cn"].map(ENGLISH_NAME)
    raw["macroregion_en"] = raw["jurisdiction_name_cn"].map(REGION_MAP)
    raw["analysis_set_31"] = raw["jurisdiction_name_cn"].ne("兵团")
    raw["approval_rate"] = raw["approved_n"] / raw["applications_n"]
    raw["supplemental_to_fund_ratio"] = (
        raw["additional_settlement_100m_cny"]
        / raw["approved_case_fund_expenditure_100m_cny"]
    )
    raw["additional_per_approved_cny"] = (
        raw["additional_settlement_100m_cny"] * 1e8 / raw["approved_n"]
    )
    raw["fund_per_approved_cny"] = (
        raw["approved_case_fund_expenditure_100m_cny"] * 1e8 / raw["approved_n"]
    )
    raw["approved_case_share"] = raw["approved_n"] / raw["approved_n"].sum()
    raw["additional_settlement_share"] = (
        raw["additional_settlement_100m_cny"] / raw["additional_settlement_100m_cny"].sum()
    )
    raw["fund_expenditure_share"] = (
        raw["approved_case_fund_expenditure_100m_cny"]
        / raw["approved_case_fund_expenditure_100m_cny"].sum()
    )
    raw["additional_minus_approved_share"] = (
        raw["additional_settlement_share"] - raw["approved_case_share"]
    )
    raw["additional_minus_approved_share_pp"] = 100 * raw["additional_minus_approved_share"]
    raw["additional_to_approved_share_ratio"] = (
        raw["additional_settlement_share"] / raw["approved_case_share"]
    )
    raw["ratio_rounding_lower"] = np.maximum(
        0, raw["additional_settlement_100m_cny"] - ROUNDING_DELTA_100M
    ) / (raw["approved_case_fund_expenditure_100m_cny"] + ROUNDING_DELTA_100M)
    raw["ratio_rounding_upper"] = (
        raw["additional_settlement_100m_cny"] + ROUNDING_DELTA_100M
    ) / (raw["approved_case_fund_expenditure_100m_cny"] - ROUNDING_DELTA_100M)

    linked_names = set(linked["jurisdiction_name_cn"])
    raw_names = set(raw.loc[raw["analysis_set_31"], "jurisdiction_name_cn"])
    if linked_names != raw_names:
        raise RuntimeError("31-province keys do not match the 32-unit core after XPCC exclusion")
    core_columns = [
        "applications_n",
        "approved_n",
        "additional_settlement_100m_cny",
        "approved_case_fund_expenditure_100m_cny",
    ]
    joined_check = linked.merge(
        raw[["jurisdiction_name_cn", *core_columns]],
        on="jurisdiction_name_cn",
        how="left",
        suffixes=("_linked", "_raw"),
        validate="one_to_one",
    )
    for col in core_columns:
        if not np.allclose(joined_check[f"{col}_linked"], joined_check[f"{col}_raw"], atol=0, rtol=0):
            raise RuntimeError(f"Core field mismatch after linkage: {col}")

    linked["jurisdiction_name_en"] = linked["jurisdiction_name_cn"].map(ENGLISH_NAME)
    linked["macroregion_en"] = linked["jurisdiction_name_cn"].map(REGION_MAP)
    linked["approval_rate"] = linked["approved_n"] / linked["applications_n"]
    linked["supplemental_to_fund_ratio"] = (
        linked["additional_settlement_100m_cny"]
        / linked["approved_case_fund_expenditure_100m_cny"]
    )
    linked["additional_per_approved_cny"] = (
        linked["additional_settlement_100m_cny"] * 1e8 / linked["approved_n"]
    )
    linked["fund_per_approved_cny"] = (
        linked["approved_case_fund_expenditure_100m_cny"] * 1e8 / linked["approved_n"]
    )
    linked["beds_per_1000_population_2024"] = (
        1000 * linked["health_beds_total_10k_2024"] / linked["resident_population_10k_2024"]
    )
    linked["applications_per_10k_prior_discharges"] = (
        linked["applications_n"] / linked["inpatient_discharges_10k_2024"]
    )
    linked["approved_per_10k_prior_discharges"] = (
        linked["approved_n"] / linked["inpatient_discharges_10k_2024"]
    )
    linked["applications_per_100k_prior_enrolled"] = (
        10 * linked["applications_n"] / linked["basic_medical_insured_10k_2024"]
    )
    linked["approved_per_100k_prior_enrolled"] = (
        10 * linked["approved_n"] / linked["basic_medical_insured_10k_2024"]
    )
    linked["additional_cny_per_prior_discharge"] = (
        linked["additional_settlement_100m_cny"] * 1e8
        / (linked["inpatient_discharges_10k_2024"] * 1e4)
    )
    linked["additional_cny_per_prior_enrolled"] = (
        linked["additional_settlement_100m_cny"] * 1e8
        / (linked["basic_medical_insured_10k_2024"] * 1e4)
    )
    linked["log_gdp_per_capita"] = np.log(linked["gdp_per_capita_cny_2024"])
    linked["log_resident_population"] = np.log(linked["resident_population_10k_2024"])
    for source, target in [
        ("log_gdp_per_capita", "z_log_gdp_per_capita"),
        ("elderly_dependency_ratio_pct_2024", "z_elderly_dependency_ratio"),
        ("beds_per_1000_population_2024", "z_beds_per_1000"),
        ("log_resident_population", "z_log_resident_population"),
    ]:
        linked[target] = (linked[source] - linked[source].mean()) / linked[source].std(ddof=1)
    linked["log_supplemental_to_fund_ratio"] = np.log(linked["supplemental_to_fund_ratio"])

    write_csv(raw, DATA_OUT / "analysis_dataset_32.csv")
    write_csv(linked, DATA_OUT / "analysis_dataset_31.csv")
    return raw, linked


def build_descriptive_outputs(raw: pd.DataFrame, linked: pd.DataFrame) -> dict[str, Any]:
    total_a = raw["applications_n"].sum()
    total_b = raw["approved_n"].sum()
    total_r = raw["additional_settlement_100m_cny"].sum()
    total_f_rows = raw["approved_case_fund_expenditure_100m_cny"].sum()
    national = {
        "applications_n": int(total_a),
        "approved_n": int(total_b),
        "additional_settlement_100m_cny": float(total_r),
        "approved_case_fund_expenditure_official_100m_cny": OFFICIAL_FUND_TOTAL_100M,
        "approved_case_fund_expenditure_row_sum_100m_cny": float(total_f_rows),
        "approval_rate": float(total_b / total_a),
        "supplemental_to_fund_ratio_official_denominator": float(total_r / OFFICIAL_FUND_TOTAL_100M),
        "supplemental_to_fund_ratio_row_sum_denominator": float(total_r / total_f_rows),
        "additional_per_approved_cny": float(total_r * 1e8 / total_b),
        "fund_per_approved_official_cny": float(OFFICIAL_FUND_TOTAL_100M * 1e8 / total_b),
        "fund_per_approved_row_sum_cny": float(total_f_rows * 1e8 / total_b),
    }
    provenance_rows = [
        {
            "panel": "data_provenance",
            "item": "NHSA outcome table",
            "value": "2025 special-case negotiation results; status as of 2026-05-08",
            "unit_or_definition": "31 provinces plus XPCC; public aggregate administrative data",
        },
        {
            "panel": "data_provenance",
            "item": "NBS baseline tables",
            "value": "China Statistical Yearbook 2025",
            "unit_or_definition": "2024 lagged provincial population, economy and health-service baseline; 31 provinces",
        },
        {
            "panel": "national_totals",
            "item": "Applications",
            "value": total_a,
            "unit_or_definition": "cases; sum of 32 rows",
        },
        {
            "panel": "national_totals",
            "item": "Approved cases",
            "value": total_b,
            "unit_or_definition": "cases; sum of 32 rows",
        },
        {
            "panel": "national_totals",
            "item": "Additional settlements",
            "value": total_r,
            "unit_or_definition": "CNY 100 million; sum of 32 rows",
        },
        {
            "panel": "national_totals",
            "item": "Fund expenditure for approved cases",
            "value": OFFICIAL_FUND_TOTAL_100M,
            "unit_or_definition": "CNY 100 million; official national total (row sum=612.65)",
        },
    ]
    write_csv(
        pd.DataFrame(provenance_rows),
        TABLE_OUT / "table1_provenance_national_totals.csv",
    )

    distribution_specs = [
        ("supplemental_to_fund_ratio", "Supplemental-to-fund ratio", "proportion", national["supplemental_to_fund_ratio_official_denominator"]),
        ("approval_rate", "Approval rate", "proportion", national["approval_rate"]),
        ("additional_per_approved_cny", "Additional settlement per approved case", "CNY per case", national["additional_per_approved_cny"]),
        ("fund_per_approved_cny", "Fund expenditure per approved case", "CNY per case", national["fund_per_approved_official_cny"]),
    ]
    distribution_rows: list[dict[str, Any]] = []
    distributions: dict[str, Any] = {}
    for column, label, unit, national_value in distribution_specs:
        stats = describe(raw[column])
        distributions[column] = stats
        distribution_rows.append(
            {
                "metric": column,
                "label": label,
                "unit": unit,
                **stats,
                "national_aggregate": national_value,
                "national_definition": (
                    "official national denominator"
                    if column in {"supplemental_to_fund_ratio", "fund_per_approved_cny"}
                    else "ratio of national sums"
                ),
            }
        )
    write_csv(pd.DataFrame(distribution_rows), TABLE_OUT / "table1_distribution.csv")

    concentration_specs = [
        ("approved_cases", raw["approved_n"]),
        ("additional_settlement", raw["additional_settlement_100m_cny"]),
        ("approved_case_fund_expenditure", raw["approved_case_fund_expenditure_100m_cny"]),
    ]
    concentration: dict[str, Any] = {}
    concentration_rows = []
    for name, values in concentration_specs:
        metrics = concentration_metrics(values)
        concentration[name] = metrics
        concentration_rows.append({"distribution": name, **metrics})
    mismatch_d = float(0.5 * raw["additional_minus_approved_share"].abs().sum())
    concentration_rows.append(
        {
            "distribution": "approved_cases_vs_additional_settlement",
            "cr4": np.nan,
            "cr8": np.nan,
            "hhi": np.nan,
            "normalized_hhi": np.nan,
            "effective_n": np.nan,
            "gini": np.nan,
            "mismatch_total_variation_d": mismatch_d,
        }
    )
    write_csv(pd.DataFrame(concentration_rows), TABLE_OUT / "table2_concentration_mismatch.csv")

    region_metric_columns = [
        "supplemental_to_fund_ratio",
        "approval_rate",
        "additional_per_approved_cny",
        "fund_per_approved_cny",
        "applications_per_10k_prior_discharges",
        "approved_per_10k_prior_discharges",
        "applications_per_100k_prior_enrolled",
        "approved_per_100k_prior_enrolled",
    ]
    region_rows = []
    for region in ["East", "Central", "West", "Northeast"]:
        subset = linked.loc[linked["macroregion_en"] == region]
        for metric in region_metric_columns:
            region_rows.append({"region": region, "metric": metric, **describe(subset[metric])})
    xpcc = raw.loc[raw["jurisdiction_name_cn"] == "兵团"].iloc[0]
    for metric in [
        "supplemental_to_fund_ratio",
        "approval_rate",
        "additional_per_approved_cny",
        "fund_per_approved_cny",
    ]:
        value = float(xpcc[metric])
        region_rows.append(
            {
                "region": "XPCC (separate)",
                "metric": metric,
                "n": 1,
                "mean": value,
                "sd": np.nan,
                "median": value,
                "q1": value,
                "q3": value,
                "iqr": 0.0,
                "mad": 0.0,
                "p10": value,
                "p90": value,
                "p90_p10_ratio": 1.0,
                "minimum": value,
                "maximum": value,
            }
        )
    write_csv(pd.DataFrame(region_rows), TABLE_OUT / "table2_region_summary.csv")

    s1_columns = [
        "source_row_number",
        "jurisdiction_name_cn",
        "jurisdiction_name_en",
        "macroregion_en",
        "analysis_set_31",
        "applications_n",
        "approved_n",
        "approval_rate_displayed_pct",
        "approval_rate",
        "additional_settlement_100m_cny",
        "approved_case_fund_expenditure_100m_cny",
        "supplemental_to_fund_ratio",
        "ratio_rounding_lower",
        "ratio_rounding_upper",
        "additional_per_approved_cny",
        "fund_per_approved_cny",
        "approved_case_share",
        "additional_settlement_share",
        "fund_expenditure_share",
        "additional_minus_approved_share_pp",
        "additional_to_approved_share_ratio",
    ]
    write_csv(raw[s1_columns], TABLE_OUT / "supplement_table_s1_jurisdictions.csv")

    s2_columns = [
        "jurisdiction_name_cn",
        "jurisdiction_name_en",
        "macroregion_en",
        "resident_population_10k_2024",
        "gdp_per_capita_cny_2024",
        "log_gdp_per_capita",
        "elderly_dependency_ratio_pct_2024",
        "health_beds_total_10k_2024",
        "beds_per_1000_population_2024",
        "inpatient_discharges_10k_2024",
        "basic_medical_insured_10k_2024",
        "applications_per_10k_prior_discharges",
        "approved_per_10k_prior_discharges",
        "applications_per_100k_prior_enrolled",
        "approved_per_100k_prior_enrolled",
        "z_log_gdp_per_capita",
        "z_elderly_dependency_ratio",
        "z_beds_per_1000",
        "z_log_resident_population",
    ]
    write_csv(linked[s2_columns], TABLE_OUT / "supplement_table_s2_covariates.csv")
    s2_metadata = pd.DataFrame(
        [
            {
                "variable": "log_gdp_per_capita",
                "role": "main macro covariate",
                "definition": "Natural log of 2024 GDP per capita",
                "source": "National Bureau of Statistics of China, China Statistical Yearbook 2025",
                "year": 2024,
                "missing_n": int(linked["log_gdp_per_capita"].isna().sum()),
            },
            {
                "variable": "elderly_dependency_ratio_pct_2024",
                "role": "main macro covariate",
                "definition": "Official elderly population dependency ratio (%)",
                "source": "National Bureau of Statistics of China, China Statistical Yearbook 2025",
                "year": 2024,
                "missing_n": int(linked["elderly_dependency_ratio_pct_2024"].isna().sum()),
            },
            {
                "variable": "beds_per_1000_population_2024",
                "role": "main macro covariate",
                "definition": "All health-care-institution beds per 1,000 residents",
                "source": "National Bureau of Statistics of China, China Statistical Yearbook 2025",
                "year": 2024,
                "missing_n": int(linked["beds_per_1000_population_2024"].isna().sum()),
            },
            {
                "variable": "applications_per_10k_prior_discharges",
                "role": "secondary implementation-intensity proxy",
                "definition": "2025 applications per 10,000 all-health-care-institution discharges in 2024",
                "source": "NHSA 2025 outcome linked to NBS 2024 lagged denominator",
                "year": "2025/2024",
                "missing_n": int(linked["applications_per_10k_prior_discharges"].isna().sum()),
            },
            {
                "variable": "approved_per_10k_prior_discharges",
                "role": "secondary implementation-intensity proxy",
                "definition": "2025 approved cases per 10,000 all-health-care-institution discharges in 2024",
                "source": "NHSA 2025 outcome linked to NBS 2024 lagged denominator",
                "year": "2025/2024",
                "missing_n": int(linked["approved_per_10k_prior_discharges"].isna().sum()),
            },
            {
                "variable": "applications_per_100k_prior_enrolled",
                "role": "sensitivity implementation-intensity proxy",
                "definition": "2025 applications per 100,000 persons enrolled at year-end 2024",
                "source": "NHSA 2025 outcome linked to NBS 2024 year-end stock denominator",
                "year": "2025/2024",
                "missing_n": int(linked["applications_per_100k_prior_enrolled"].isna().sum()),
            },
            {
                "variable": "approved_per_100k_prior_enrolled",
                "role": "sensitivity implementation-intensity proxy",
                "definition": "2025 approved cases per 100,000 persons enrolled at year-end 2024",
                "source": "NHSA 2025 outcome linked to NBS 2024 year-end stock denominator",
                "year": "2025/2024",
                "missing_n": int(linked["approved_per_100k_prior_enrolled"].isna().sum()),
            },
        ]
    )
    write_csv(s2_metadata, TABLE_OUT / "supplement_table_s2_covariate_metadata.csv")

    return {
        "national": national,
        "distributions": distributions,
        "concentration": concentration,
        "mismatch_total_variation_d": mismatch_d,
        "largest_absolute_share_gaps": raw.loc[
            raw["additional_minus_approved_share"].abs().nlargest(5).index,
            ["jurisdiction_name_cn", "additional_minus_approved_share_pp"],
        ].to_dict(orient="records"),
    }


def fit_ols(data: pd.DataFrame, outcome: str, predictors: list[str]) -> tuple[Any, Any]:
    x = sm.add_constant(data[predictors], has_constant="add")
    model = sm.OLS(data[outcome], x).fit()
    robust = model.get_robustcov_results(cov_type="HC3")
    return model, robust


def robust_rows(
    model_name: str,
    model: Any,
    robust: Any,
    predictors: list[str],
    publication_role: str,
) -> list[dict[str, Any]]:
    names = model.model.exog_names
    ci = np.asarray(robust.conf_int())
    rows = []
    for predictor in predictors:
        idx = names.index(predictor)
        beta = float(robust.params[idx])
        lower = float(ci[idx, 0])
        upper = float(ci[idx, 1])
        rows.append(
            {
                "model": model_name,
                "publication_role": publication_role,
                "predictor": predictor,
                "predictor_label": COVARIATE_LABELS[predictor],
                "beta": beta,
                "hc3_se": float(robust.bse[idx]),
                "ci95_lower": lower,
                "ci95_upper": upper,
                "p_value": float(robust.pvalues[idx]),
                "relative_change_pct": 100 * (math.exp(beta) - 1),
                "relative_change_ci95_lower_pct": 100 * (math.exp(lower) - 1),
                "relative_change_ci95_upper_pct": 100 * (math.exp(upper) - 1),
                "n": int(model.nobs),
                "r_squared": float(model.rsquared),
            }
        )
    return rows


def run_regression(linked: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame, pd.DataFrame, Any]:
    n = len(linked)
    all_positive = bool((linked["supplemental_to_fund_ratio"] > 0).all())
    complete = bool(linked[["log_supplemental_to_fund_ratio", *UNIVARIATE_COVARIATES]].notna().all().all())

    univariable_models: list[tuple[str, Any, Any]] = []
    univariable_rows: list[dict[str, Any]] = []
    raw_pvalues = []
    for covariate in UNIVARIATE_COVARIATES:
        model, robust = fit_ols(linked, "log_supplemental_to_fund_ratio", [covariate])
        univariable_models.append((covariate, model, robust))
        row = robust_rows("univariable", model, robust, [covariate], "conditional")[0]
        raw_pvalues.append(row["p_value"])
        univariable_rows.append(row)
    adjusted_pvalues = holm_adjust(raw_pvalues)
    for row, p_holm in zip(univariable_rows, adjusted_pvalues):
        row["holm_adjusted_p_value"] = p_holm

    adjusted_model, adjusted_robust = fit_ols(
        linked, "log_supplemental_to_fund_ratio", MAIN_COVARIATES
    )
    x_adjusted = sm.add_constant(linked[MAIN_COVARIATES], has_constant="add")
    vif_rows = []
    for index, name in enumerate(x_adjusted.columns):
        if name == "const":
            continue
        vif_rows.append(
            {"predictor": name, "vif": float(variance_inflation_factor(x_adjusted.values, index))}
        )
    vif_frame = pd.DataFrame(vif_rows)
    corr = linked[MAIN_COVARIATES].corr(method="pearson")
    corr_long = (
        corr.rename_axis("predictor_1")
        .reset_index()
        .melt(id_vars="predictor_1", var_name="predictor_2", value_name="pearson_r")
    )
    corr_pairs = corr_long.loc[corr_long["predictor_1"] < corr_long["predictor_2"]].copy()
    max_abs_corr = float(corr_pairs["pearson_r"].abs().max())

    influence = adjusted_model.get_influence()
    cooks = influence.cooks_distance[0]
    leverage = influence.hat_matrix_diag
    cook_threshold = 4 / n
    leverage_threshold = 2 * x_adjusted.shape[1] / n
    influence_frame = pd.DataFrame(
        {
            "jurisdiction_name_cn": linked["jurisdiction_name_cn"],
            "jurisdiction_name_en": linked["jurisdiction_name_en"],
            "fitted_log_ratio": adjusted_model.fittedvalues,
            "residual": adjusted_model.resid,
            "studentized_internal_residual": influence.resid_studentized_internal,
            "leverage": leverage,
            "cooks_distance": cooks,
            "cook_flag": cooks > cook_threshold,
            "leverage_flag": leverage > leverage_threshold,
        }
    )
    write_csv(vif_frame, DIAG_OUT / "adjusted_model_vif.csv")
    write_csv(corr_long, DIAG_OUT / "adjusted_model_correlations.csv")
    write_csv(influence_frame, DIAG_OUT / "adjusted_model_influence.csv")

    names = adjusted_model.model.exog_names
    full_beta = {cov: float(adjusted_model.params.iloc[names.index(cov)]) for cov in MAIN_COVARIATES}
    loo_rows = []
    for idx, row in linked.reset_index(drop=True).iterrows():
        subset = linked.reset_index(drop=True).drop(index=idx)
        loo_model, _ = fit_ols(subset, "log_supplemental_to_fund_ratio", MAIN_COVARIATES)
        loo_names = loo_model.model.exog_names
        for covariate in MAIN_COVARIATES:
            beta = float(loo_model.params.iloc[loo_names.index(covariate)])
            reference = full_beta[covariate]
            relative_change = (
                abs(beta - reference) / abs(reference) if abs(reference) > 1e-12 else float("inf")
            )
            sign_flip = bool(np.sign(beta) != np.sign(reference))
            loo_rows.append(
                {
                    "removed_jurisdiction_cn": row["jurisdiction_name_cn"],
                    "removed_jurisdiction_en": row["jurisdiction_name_en"],
                    "predictor": covariate,
                    "full_beta": reference,
                    "loo_beta": beta,
                    "relative_change": relative_change,
                    "relative_change_pct": 100 * relative_change,
                    "sign_flip": sign_flip,
                    "exceeds_30pct": relative_change > 0.30,
                }
            )
    loo_frame = pd.DataFrame(loo_rows)
    write_csv(loo_frame, DIAG_OUT / "adjusted_model_leave_one_out.csv")
    loo_by_covariate = []
    for covariate, group in loo_frame.groupby("predictor", sort=False):
        loo_by_covariate.append(
            {
                "predictor": covariate,
                "max_relative_change": float(group["relative_change"].max()),
                "sign_flip_count": int(group["sign_flip"].sum()),
                "exceeds_30pct_count": int(group["exceeds_30pct"].sum()),
                "stable": bool((~group["sign_flip"]).all() and (group["relative_change"] <= 0.30).all()),
            }
        )

    gate_components = {
        "n_at_least_28": n >= 28,
        "all_main_values_positive": all_positive,
        "complete_case": complete,
        "all_vif_below_5": bool((vif_frame["vif"] < 5).all()),
        "all_pairwise_abs_r_below_0_70": max_abs_corr < 0.70,
        "all_adjusted_coefficients_loo_stable": all(item["stable"] for item in loo_by_covariate),
    }
    eligible_for_main_table = all(gate_components.values())
    publication_role = "main_table_eligible" if eligible_for_main_table else "diagnostics_or_supplement_only"
    adjusted_rows = robust_rows(
        "adjusted_log_ols_hc3", adjusted_model, adjusted_robust, MAIN_COVARIATES, publication_role
    )
    for row in univariable_rows:
        row["publication_role"] = publication_role

    univariable_frame = pd.DataFrame(univariable_rows)
    adjusted_frame = pd.DataFrame(adjusted_rows)
    write_csv(univariable_frame, TABLE_OUT / "table3_univariable_models.csv")
    write_csv(adjusted_frame, TABLE_OUT / "table3_adjusted_model.csv")

    sensitivity_rows: list[dict[str, Any]] = []
    for row in adjusted_rows:
        sensitivity_rows.append(
            {
                "analysis": "adjusted_log_ols_hc3",
                "sample": "31 provinces",
                "predictor": row["predictor"],
                "estimate": row["beta"],
                "estimate_scale": "log ratio beta",
                "n": row["n"],
            }
        )

    raw_model, raw_robust = fit_ols(linked, "supplemental_to_fund_ratio", MAIN_COVARIATES)
    raw_names = raw_model.model.exog_names
    for covariate in MAIN_COVARIATES:
        idx = raw_names.index(covariate)
        sensitivity_rows.append(
            {
                "analysis": "adjusted_raw_ratio_ols_hc3",
                "sample": "31 provinces",
                "predictor": covariate,
                "estimate": float(raw_robust.params[idx]),
                "estimate_scale": "absolute ratio change per SD",
                "n": int(raw_model.nobs),
            }
        )

    rlm_x = sm.add_constant(linked[MAIN_COVARIATES], has_constant="add")
    rlm = sm.RLM(
        linked["log_supplemental_to_fund_ratio"],
        rlm_x,
        M=sm.robust.norms.HuberT(),
    ).fit()
    for covariate in MAIN_COVARIATES:
        sensitivity_rows.append(
            {
                "analysis": "adjusted_log_huber_rlm",
                "sample": "31 provinces",
                "predictor": covariate,
                "estimate": float(rlm.params[covariate]),
                "estimate_scale": "log ratio beta",
                "n": n,
            }
        )

    non_municipality = linked.loc[~linked["jurisdiction_name_cn"].isin(MUNICIPALITIES)].copy()
    municipality_model, municipality_robust = fit_ols(
        non_municipality, "log_supplemental_to_fund_ratio", MAIN_COVARIATES
    )
    municipality_names = municipality_model.model.exog_names
    for covariate in MAIN_COVARIATES:
        idx = municipality_names.index(covariate)
        sensitivity_rows.append(
            {
                "analysis": "adjusted_log_ols_hc3_excluding_municipalities",
                "sample": "27 provinces excluding Beijing, Tianjin, Shanghai, Chongqing",
                "predictor": covariate,
                "estimate": float(municipality_robust.params[idx]),
                "estimate_scale": "log ratio beta",
                "n": int(municipality_model.nobs),
            }
        )

    fractional_logit_fitted = bool(
        (linked["supplemental_to_fund_ratio"] > 0).all()
        and (linked["supplemental_to_fund_ratio"] < 1).all()
    )
    if fractional_logit_fitted:
        glm = sm.GLM(
            linked["supplemental_to_fund_ratio"],
            rlm_x,
            family=sm.families.Binomial(),
        ).fit(cov_type="HC3")
        for covariate in MAIN_COVARIATES:
            sensitivity_rows.append(
                {
                    "analysis": "adjusted_fractional_logit_hc3",
                    "sample": "31 provinces",
                    "predictor": covariate,
                    "estimate": float(glm.params[covariate]),
                    "estimate_scale": "log-odds coefficient",
                    "n": n,
                }
            )

    sensitivity_frame = pd.DataFrame(sensitivity_rows)
    model_gate = {
        "analysis_set_n": n,
        "outcome": "log(supplemental_to_fund_ratio)",
        "gate_components": gate_components,
        "eligible_for_main_table": eligible_for_main_table,
        "publication_role": publication_role,
        "vif": vif_rows,
        "pairwise_correlations": corr_pairs.to_dict(orient="records"),
        "max_pairwise_absolute_correlation": max_abs_corr,
        "cook_threshold": cook_threshold,
        "leverage_threshold": leverage_threshold,
        "cook_flagged_jurisdictions": influence_frame.loc[
            influence_frame["cook_flag"], "jurisdiction_name_cn"
        ].tolist(),
        "leverage_flagged_jurisdictions": influence_frame.loc[
            influence_frame["leverage_flag"], "jurisdiction_name_cn"
        ].tolist(),
        "leave_one_out_by_covariate": loo_by_covariate,
        "fractional_logit_sensitivity_fitted": fractional_logit_fitted,
        "interpretation": (
            "Eligible for conditional main-text Table 3."
            if eligible_for_main_table
            else "Failed at least one prespecified hard gate; regression is not main-text evidence."
        ),
    }
    write_json(DIAG_OUT / "model_gate.json", model_gate)
    return model_gate, univariable_frame, adjusted_frame, sensitivity_frame, adjusted_model


def leave_one_out_descriptive(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    rows = []
    for idx, removed in raw.reset_index(drop=True).iterrows():
        subset = raw.reset_index(drop=True).drop(index=idx).copy()
        approved_share = subset["approved_n"] / subset["approved_n"].sum()
        additional_share = (
            subset["additional_settlement_100m_cny"]
            / subset["additional_settlement_100m_cny"].sum()
        )
        rows.append(
            {
                "removed_jurisdiction_cn": removed["jurisdiction_name_cn"],
                "removed_jurisdiction_en": removed["jurisdiction_name_en"],
                "median_supplemental_to_fund_ratio": float(subset["supplemental_to_fund_ratio"].median()),
                "gini_additional_settlement": gini(subset["additional_settlement_100m_cny"]),
                "hhi_additional_settlement": concentration_metrics(
                    subset["additional_settlement_100m_cny"]
                )["hhi"],
                "mismatch_total_variation_d": float(0.5 * np.abs(additional_share - approved_share).sum()),
            }
        )
    frame = pd.DataFrame(rows)
    write_csv(frame, DIAG_OUT / "descriptive_leave_one_out.csv")
    stability = {}
    for metric in [
        "median_supplemental_to_fund_ratio",
        "gini_additional_settlement",
        "hhi_additional_settlement",
        "mismatch_total_variation_d",
    ]:
        stability[metric] = {
            "minimum": float(frame[metric].min()),
            "maximum": float(frame[metric].max()),
        }
    return frame, stability


def build_sensitivity_table(
    raw: pd.DataFrame,
    linked: pd.DataFrame,
    model_sensitivity: pd.DataFrame,
    loo_stability: dict[str, Any],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    total_r = raw["additional_settlement_100m_cny"].sum()
    total_f = raw["approved_case_fund_expenditure_100m_cny"].sum()
    rows.extend(
        [
            {
                "analysis_family": "descriptive",
                "analysis": "national_ratio_official_fund_denominator",
                "sample": "32 units",
                "metric": "supplemental_to_fund_ratio",
                "estimate": total_r / OFFICIAL_FUND_TOTAL_100M,
                "note": "Official national fund total used as primary national denominator",
            },
            {
                "analysis_family": "descriptive",
                "analysis": "national_ratio_sum_of_rows_denominator",
                "sample": "32 units",
                "metric": "supplemental_to_fund_ratio",
                "estimate": total_r / total_f,
                "note": "Sensitivity to 0.01 hundred-million-CNY row-sum discrepancy",
            },
            {
                "analysis_family": "descriptive",
                "analysis": "ratio_of_sums_excluding_xpcc",
                "sample": "31 provinces",
                "metric": "supplemental_to_fund_ratio",
                "estimate": linked["additional_settlement_100m_cny"].sum()
                / linked["approved_case_fund_expenditure_100m_cny"].sum(),
                "note": "XPCC excluded",
            },
            {
                "analysis_family": "rounding",
                "analysis": "median_of_province_lower_rounding_bounds",
                "sample": "32 units",
                "metric": "median_supplemental_to_fund_ratio",
                "estimate": raw["ratio_rounding_lower"].median(),
                "note": "delta=0.005 hundred million CNY",
            },
            {
                "analysis_family": "rounding",
                "analysis": "median_of_province_upper_rounding_bounds",
                "sample": "32 units",
                "metric": "median_supplemental_to_fund_ratio",
                "estimate": raw["ratio_rounding_upper"].median(),
                "note": "delta=0.005 hundred million CNY",
            },
        ]
    )
    for metric, bounds in loo_stability.items():
        rows.append(
            {
                "analysis_family": "leave_one_out",
                "analysis": "leave_one_out_minimum",
                "sample": "31 of 32 units",
                "metric": metric,
                "estimate": bounds["minimum"],
                "note": "Observed range across 32 one-unit deletions",
            }
        )
        rows.append(
            {
                "analysis_family": "leave_one_out",
                "analysis": "leave_one_out_maximum",
                "sample": "31 of 32 units",
                "metric": metric,
                "estimate": bounds["maximum"],
                "note": "Observed range across 32 one-unit deletions",
            }
        )
    for _, row in model_sensitivity.iterrows():
        rows.append(
            {
                "analysis_family": "regression",
                "analysis": row["analysis"],
                "sample": row["sample"],
                "metric": row["predictor"],
                "estimate": row["estimate"],
                "note": row["estimate_scale"],
            }
        )
    frame = pd.DataFrame(rows)
    write_csv(frame, TABLE_OUT / "supplement_table_s3_sensitivity.csv")
    return frame


def setup_plot_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.titlesize": 10,
            "axes.labelsize": 9,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.7,
            "grid.color": "#D9D9D9",
            "grid.linewidth": 0.5,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )


def export_figure(fig: Any, stem: str, height_mm: float) -> list[str]:
    paths = pubfig.batch_export(
        fig,
        FIG_OUT / stem,
        formats=("pdf", "svg", "png"),
        spec="nature",
        width="double",
        height_mm=height_mm,
        dpi=600,
        transparent=False,
        trim=True,
        svg_fonttype="none",
    )
    plt.close(fig)
    return [str(path.relative_to(PROJECT)) for path in paths]


def make_figures(
    raw: pd.DataFrame,
    loo_frame: pd.DataFrame,
    adjusted_frame: pd.DataFrame,
    adjusted_model: Any,
    model_gate: dict[str, Any],
) -> dict[str, Any]:
    setup_plot_style()
    figure_files: dict[str, Any] = {}

    figure1 = raw.sort_values("supplemental_to_fund_ratio").reset_index(drop=True)
    write_csv(
        figure1[
            [
                "jurisdiction_name_cn",
                "jurisdiction_name_en",
                "macroregion_en",
                "supplemental_to_fund_ratio",
            ]
        ],
        FIG_OUT / "figure1_source_data.csv",
    )
    fig, ax = plt.subplots(figsize=(7.2, 9.0))
    y = np.arange(len(figure1))
    ax.hlines(y, 0, 100 * figure1["supplemental_to_fund_ratio"], color="#D0D0D0", lw=0.8)
    for region in ["East", "Central", "West", "Northeast", "XPCC"]:
        mask = figure1["macroregion_en"] == region
        ax.scatter(
            100 * figure1.loc[mask, "supplemental_to_fund_ratio"],
            y[mask.to_numpy()],
            s=26,
            color=REGION_COLORS[region],
            edgecolor="white",
            linewidth=0.35,
            label=region,
            zorder=3,
        )
    national_ratio = raw["additional_settlement_100m_cny"].sum() / OFFICIAL_FUND_TOTAL_100M
    median_ratio = raw["supplemental_to_fund_ratio"].median()
    ax.axvline(100 * national_ratio, color="#000000", lw=1.0, ls="--", label="National weighted ratio")
    ax.axvline(100 * median_ratio, color="#56B4E9", lw=1.0, ls=":", label="Jurisdiction median")
    ax.set_yticks(y, figure1["jurisdiction_name_en"])
    ax.set_xlabel("Additional settlement / fund expenditure for approved cases (%)")
    ax.set_ylabel("")
    ax.set_xlim(left=0)
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False, ncol=2)
    fig.tight_layout()
    figure_files["figure1"] = export_figure(fig, "figure1_sorted_ratio", 225)

    figure2 = raw.copy()
    figure2["approved_case_share_pct"] = 100 * figure2["approved_case_share"]
    figure2["additional_settlement_share_pct"] = 100 * figure2["additional_settlement_share"]
    top5_idx = figure2["additional_minus_approved_share"].abs().nlargest(5).index
    figure2["label_top5_abs_gap"] = figure2.index.isin(top5_idx)
    write_csv(
        figure2[
            [
                "jurisdiction_name_cn",
                "jurisdiction_name_en",
                "macroregion_en",
                "approved_case_share_pct",
                "additional_settlement_share_pct",
                "additional_minus_approved_share_pp",
                "label_top5_abs_gap",
            ]
        ],
        FIG_OUT / "figure2_source_data.csv",
    )
    fig, ax = plt.subplots(figsize=(6.6, 5.6))
    max_axis = 1.07 * max(
        figure2["approved_case_share_pct"].max(),
        figure2["additional_settlement_share_pct"].max(),
    )
    ax.plot([0, max_axis], [0, max_axis], color="#666666", ls="--", lw=0.9, zorder=1)
    for region in ["East", "Central", "West", "Northeast", "XPCC"]:
        subset = figure2.loc[figure2["macroregion_en"] == region]
        ax.scatter(
            subset["approved_case_share_pct"],
            subset["additional_settlement_share_pct"],
            s=42,
            color=REGION_COLORS[region],
            edgecolor="white",
            linewidth=0.5,
            label=region,
            zorder=3,
        )
    offsets = [(6, 6), (6, -12), (-48, 7), (6, 7), (-45, -12)]
    for offset, (_, row) in zip(offsets, figure2.loc[top5_idx].iterrows()):
        ax.annotate(
            row["jurisdiction_name_en"],
            (row["approved_case_share_pct"], row["additional_settlement_share_pct"]),
            xytext=offset,
            textcoords="offset points",
            fontsize=7,
            arrowprops={"arrowstyle": "-", "lw": 0.45, "color": "#555555"},
        )
    ax.set_xlim(0, max_axis)
    ax.set_ylim(0, max_axis)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Share of approved cases (%)")
    ax.set_ylabel("Share of additional settlements (%)")
    ax.grid(True)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    figure_files["figure2"] = export_figure(fig, "figure2_share_mismatch", 135)

    figure3 = raw.sort_values("additional_per_approved_cny").copy()
    curve = pd.DataFrame(
        {
            "order": np.arange(1, len(figure3) + 1),
            "jurisdiction_name_cn": figure3["jurisdiction_name_cn"].to_numpy(),
            "jurisdiction_name_en": figure3["jurisdiction_name_en"].to_numpy(),
            "additional_per_approved_cny": figure3["additional_per_approved_cny"].to_numpy(),
            "cumulative_approved_case_share": figure3["approved_n"].cumsum().to_numpy()
            / figure3["approved_n"].sum(),
            "cumulative_additional_settlement_share": figure3[
                "additional_settlement_100m_cny"
            ].cumsum().to_numpy()
            / figure3["additional_settlement_100m_cny"].sum(),
        }
    )
    origin = pd.DataFrame(
        {
            "order": [0],
            "jurisdiction_name_cn": ["起点"],
            "jurisdiction_name_en": ["Origin"],
            "additional_per_approved_cny": [np.nan],
            "cumulative_approved_case_share": [0.0],
            "cumulative_additional_settlement_share": [0.0],
        }
    )
    curve = pd.concat([origin, curve], ignore_index=True)
    write_csv(curve, FIG_OUT / "figure3_source_data.csv")
    fig, ax = plt.subplots(figsize=(6.2, 5.5))
    ax.plot([0, 100], [0, 100], color="#666666", ls="--", lw=0.9, label="45° reference")
    ax.plot(
        100 * curve["cumulative_approved_case_share"],
        100 * curve["cumulative_additional_settlement_share"],
        color="#0072B2",
        lw=1.8,
        marker="o",
        markersize=2.8,
        label="Observed cumulative curve",
    )
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Cumulative share of approved cases (%)")
    ax.set_ylabel("Cumulative share of additional settlements (%)")
    ax.grid(True)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    figure_files["figure3"] = export_figure(fig, "figure3_concentration_curve", 135)

    write_csv(loo_frame, FIG_OUT / "figure_s1_source_data.csv")
    metrics = [
        ("median_supplemental_to_fund_ratio", "Median ratio", 100),
        ("gini_additional_settlement", "Gini of additional settlements", 1),
        ("hhi_additional_settlement", "HHI of additional settlements", 1),
        ("mismatch_total_variation_d", "Mismatch D", 1),
    ]
    full_values = {
        "median_supplemental_to_fund_ratio": raw["supplemental_to_fund_ratio"].median(),
        "gini_additional_settlement": gini(raw["additional_settlement_100m_cny"]),
        "hhi_additional_settlement": concentration_metrics(raw["additional_settlement_100m_cny"])["hhi"],
        "mismatch_total_variation_d": 0.5 * raw["additional_minus_approved_share"].abs().sum(),
    }
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 6.2))
    x = np.arange(len(loo_frame))
    for ax, (metric, label, scale) in zip(axes.flat, metrics):
        ax.scatter(x, scale * loo_frame[metric], s=18, color="#0072B2")
        ax.axhline(scale * full_values[metric], color="#000000", ls="--", lw=0.8)
        ax.set_title(label)
        ax.set_xlabel("Deleted jurisdiction (source order)")
        ax.set_ylabel("%" if scale == 100 else "Index")
        ax.grid(axis="y")
    fig.tight_layout()
    figure_files["figure_s1"] = export_figure(fig, "figure_s1_leave_one_out_stability", 150)

    influence_frame = pd.read_csv(DIAG_OUT / "adjusted_model_influence.csv")
    coefficient_source = adjusted_frame.copy()
    write_csv(coefficient_source, FIG_OUT / "figure_s2_coefficients_source_data.csv")
    write_csv(influence_frame, FIG_OUT / "figure_s2_diagnostics_source_data.csv")
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 7.0))
    coef = adjusted_frame.iloc[::-1].reset_index(drop=True)
    ypos = np.arange(len(coef))
    axes[0, 0].errorbar(
        coef["beta"],
        ypos,
        xerr=np.vstack([coef["beta"] - coef["ci95_lower"], coef["ci95_upper"] - coef["beta"]]),
        fmt="o",
        color="#0072B2",
        ecolor="#0072B2",
        capsize=2,
    )
    axes[0, 0].axvline(0, color="#555555", ls="--", lw=0.8)
    axes[0, 0].set_yticks(ypos, coef["predictor_label"])
    axes[0, 0].set_xlabel("Adjusted beta (95% HC3 CI)")
    axes[0, 0].set_title("Adjusted coefficients")

    axes[0, 1].scatter(
        influence_frame["fitted_log_ratio"],
        influence_frame["residual"],
        s=25,
        color="#009E73",
    )
    axes[0, 1].axhline(0, color="#555555", ls="--", lw=0.8)
    axes[0, 1].set_xlabel("Fitted log ratio")
    axes[0, 1].set_ylabel("Residual")
    axes[0, 1].set_title("Residuals versus fitted")

    st.probplot(adjusted_model.resid, dist="norm", plot=axes[1, 0])
    axes[1, 0].get_lines()[0].set_markerfacecolor("#E69F00")
    axes[1, 0].get_lines()[0].set_markeredgecolor("#E69F00")
    axes[1, 0].get_lines()[1].set_color("#555555")
    axes[1, 0].set_title("Normal Q–Q plot")

    axes[1, 1].stem(
        np.arange(1, len(influence_frame) + 1),
        influence_frame["cooks_distance"],
        linefmt="#0072B2",
        markerfmt="o",
        basefmt=" ",
    )
    axes[1, 1].axhline(model_gate["cook_threshold"], color="#D55E00", ls="--", lw=0.8)
    axes[1, 1].set_xlabel("Province (source order)")
    axes[1, 1].set_ylabel("Cook's distance")
    axes[1, 1].set_title("Influence diagnostic")
    for ax in axes.flat:
        ax.grid(axis="y")
    fig.tight_layout()
    figure_files["figure_s2"] = export_figure(fig, "figure_s2_regression_diagnostics", 170)
    return figure_files


def write_manifest(figure_files: dict[str, Any]) -> None:
    generated_files = sorted(
        path
        for path in OUT.rglob("*")
        if path.is_file() and path.name != "reproducibility_manifest.json"
    )
    manifest = {
        "analysis_date": "2026-07-16",
        "script": str(Path(__file__).relative_to(PROJECT)),
        "script_sha256": sha256(Path(__file__)),
        "inputs": {
            str(RAW32.relative_to(PROJECT)): sha256(RAW32),
            str(RAW31.relative_to(PROJECT)): sha256(RAW31),
        },
        "software": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "statsmodels": statsmodels.__version__,
            "matplotlib": matplotlib.__version__,
            "pubfig": getattr(pubfig, "__version__", "unknown"),
        },
        "figure_files": figure_files,
        "generated_file_sha256": {
            str(path.relative_to(PROJECT)): sha256(path) for path in generated_files
        },
    }
    write_json(OUT / "reproducibility_manifest.json", manifest)


def main() -> None:
    for directory in (OUT, DATA_OUT, TABLE_OUT, FIG_OUT, DIAG_OUT):
        directory.mkdir(parents=True, exist_ok=True)
    np.random.seed(20260716)
    raw, linked = prepare_data()
    summary = build_descriptive_outputs(raw, linked)
    model_gate, univariable, adjusted, model_sensitivity, adjusted_model = run_regression(linked)
    loo_frame, loo_stability = leave_one_out_descriptive(raw)
    build_sensitivity_table(raw, linked, model_sensitivity, loo_stability)
    summary["descriptive_leave_one_out_stability"] = loo_stability
    summary["regression_gate"] = {
        "eligible_for_main_table": model_gate["eligible_for_main_table"],
        "gate_components": model_gate["gate_components"],
    }
    write_json(OUT / "summary_metrics.json", summary)
    figure_files = make_figures(raw, loo_frame, adjusted, adjusted_model, model_gate)
    write_manifest(figure_files)
    print(
        json.dumps(
            {
                "status": "completed",
                "n_descriptive": len(raw),
                "n_regression": len(linked),
                "main_table3_eligible": model_gate["eligible_for_main_table"],
                "summary": str(OUT / "summary_metrics.json"),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
