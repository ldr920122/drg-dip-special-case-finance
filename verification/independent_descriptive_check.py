#!/usr/bin/env python3
"""Independent descriptive recomputation from the two frozen CSV inputs only.

Inputs:
  data/raw_v1.csv
  data/linked_raw_v2.csv

This script deliberately uses only the Python standard library and does not
import or call any primary-analysis module.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "raw_v1.csv"
LINKED_PATH = ROOT / "data" / "linked_raw_v2.csv"
OUT_DIR = ROOT / "verification"

# These are the national total-row values printed with the frozen NHSA table.
# The 32 jurisdiction rows reproduce the numerator exactly, while the rounded
# jurisdiction denominators add to 612.65 rather than the printed 612.64.
OFFICIAL_ADDITIONAL_SETTLEMENT_100M_CNY = 263.92
OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY = 612.64


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def quantile_r7(values: Sequence[float], probability: float) -> float:
    """R type-7 / NumPy-default linearly interpolated quantile."""
    if not values:
        raise ValueError("quantile requires at least one value")
    if not 0.0 <= probability <= 1.0:
        raise ValueError("probability must be in [0, 1]")
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def distribution_summary(values: Sequence[float]) -> dict[str, float | int]:
    if not values:
        raise ValueError("summary requires at least one value")
    q1 = quantile_r7(values, 0.25)
    q3 = quantile_r7(values, 0.75)
    ordered = [float(value) for value in values]
    return {
        "n": len(ordered),
        "mean": sum(ordered) / len(ordered),
        "median": quantile_r7(ordered, 0.50),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "minimum": min(ordered),
        "maximum": max(ordered),
    }


def gini_nonnegative(values: Sequence[float]) -> float:
    ordered = sorted(float(value) for value in values)
    if not ordered or any(value < 0 for value in ordered):
        raise ValueError("Gini requires a nonempty nonnegative vector")
    total = sum(ordered)
    if total == 0:
        return 0.0
    n = len(ordered)
    weighted_sum = sum(index * value for index, value in enumerate(ordered, 1))
    return (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n


def normalized_shares(values: Sequence[float]) -> list[float]:
    total = sum(float(value) for value in values)
    if total <= 0:
        raise ValueError("share denominator must be positive")
    return [float(value) / total for value in values]


def concentration(values: Sequence[float], names: Sequence[str]) -> dict[str, Any]:
    if len(values) != len(names):
        raise ValueError("values and names must have equal length")
    shares = normalized_shares(values)
    ranked = sorted(zip(names, shares), key=lambda item: item[1], reverse=True)
    n = len(shares)
    hhi = sum(share * share for share in shares)
    standardized_hhi = (hhi - 1.0 / n) / (1.0 - 1.0 / n) if n > 1 else 1.0
    return {
        "n": n,
        "cr4": sum(share for _, share in ranked[:4]),
        "cr8": sum(share for _, share in ranked[:8]),
        "hhi": hhi,
        "standardized_hhi": standardized_hhi,
        "effective_n": 1.0 / hhi,
        "gini": gini_nonnegative(values),
        "top4": [{"jurisdiction": name, "share": share} for name, share in ranked[:4]],
        "top8": [{"jurisdiction": name, "share": share} for name, share in ranked[:8]],
    }


def mismatch_d(approved: Sequence[float], additional: Sequence[float]) -> float:
    approved_shares = normalized_shares(approved)
    additional_shares = normalized_shares(additional)
    return 0.5 * sum(
        abs(additional_share - approved_share)
        for approved_share, additional_share in zip(approved_shares, additional_shares)
    )


def extreme_with_name(rows: Sequence[dict[str, Any]], key: str, which: str) -> dict[str, Any]:
    selector = min if which == "minimum" else max
    row = selector(rows, key=lambda item: item[key])
    return {"value": row[key], "omitted_jurisdiction": row["omitted_jurisdiction"]}


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    raw = read_csv(RAW_PATH)
    linked = read_csv(LINKED_PATH)

    required_raw = {
        "source_row_number",
        "jurisdiction_name_cn",
        "applications_n",
        "approved_n",
        "approval_rate_displayed_pct",
        "additional_settlement_100m_cny",
        "approved_case_fund_expenditure_100m_cny",
    }
    required_linked = required_raw - {"source_row_number"} | {
        "nhsa_source_row_number",
        "inpatient_discharges_10k_2024",
        "basic_medical_insured_10k_2024",
    }
    if len(raw) != 32:
        raise ValueError(f"raw_v1.csv must contain 32 rows, found {len(raw)}")
    if len(linked) != 31:
        raise ValueError(f"linked_raw_v2.csv must contain 31 rows, found {len(linked)}")
    if not raw or required_raw - set(raw[0]):
        raise ValueError(f"raw input missing columns: {sorted(required_raw - set(raw[0]))}")
    if not linked or required_linked - set(linked[0]):
        raise ValueError(f"linked input missing columns: {sorted(required_linked - set(linked[0]))}")

    names = [row["jurisdiction_name_cn"] for row in raw]
    if len(set(names)) != 32:
        raise ValueError("raw jurisdiction names are not unique")

    applications = [int(row["applications_n"]) for row in raw]
    approved = [int(row["approved_n"]) for row in raw]
    additional = [float(row["additional_settlement_100m_cny"]) for row in raw]
    fund = [float(row["approved_case_fund_expenditure_100m_cny"]) for row in raw]
    displayed_approval = [float(row["approval_rate_displayed_pct"]) for row in raw]
    if any(a <= 0 or b < 0 or b > a or r < 0 or f <= 0 for a, b, r, f in zip(applications, approved, additional, fund)):
        raise ValueError("raw input violates count or amount domain checks")

    total_applications = sum(applications)
    total_approved = sum(approved)
    total_additional = sum(additional)
    total_fund = sum(fund)

    approved_shares = normalized_shares(approved)
    additional_shares = normalized_shares(additional)
    fund_shares = normalized_shares(fund)

    unit_rows: list[dict[str, Any]] = []
    supplemental_ratio_pct_values: list[float] = []
    approval_rate_pct_values: list[float] = []
    additional_per_approved_values: list[float] = []
    fund_per_approved_values: list[float] = []

    for index, row in enumerate(raw):
        approval_rate_pct = approved[index] / applications[index] * 100.0
        supplemental_ratio = additional[index] / fund[index]
        additional_per_approved = additional[index] * 100_000_000.0 / approved[index]
        fund_per_approved = fund[index] * 100_000_000.0 / approved[index]
        gap = additional_shares[index] - approved_shares[index]
        unit_rows.append(
            {
                "source_row_number": int(row["source_row_number"]),
                "jurisdiction_name_cn": names[index],
                "applications_n": applications[index],
                "approved_n": approved[index],
                "approval_rate_displayed_pct": displayed_approval[index],
                "approval_rate_recomputed_pct": approval_rate_pct,
                "displayed_minus_recomputed_approval_pp": displayed_approval[index] - approval_rate_pct,
                "additional_settlement_100m_cny": additional[index],
                "approved_case_fund_expenditure_100m_cny": fund[index],
                "supplemental_to_fund_ratio": supplemental_ratio,
                "supplemental_to_fund_ratio_pct": supplemental_ratio * 100.0,
                "additional_cny_per_approved_case": additional_per_approved,
                "fund_expenditure_cny_per_approved_case": fund_per_approved,
                "approved_share": approved_shares[index],
                "additional_share": additional_shares[index],
                "fund_share": fund_shares[index],
                "additional_minus_approved_share_gap": gap,
                "additional_minus_approved_share_gap_pp": gap * 100.0,
                "additional_to_approved_share_ratio": additional_shares[index] / approved_shares[index],
            }
        )
        supplemental_ratio_pct_values.append(supplemental_ratio * 100.0)
        approval_rate_pct_values.append(approval_rate_pct)
        additional_per_approved_values.append(additional_per_approved)
        fund_per_approved_values.append(fund_per_approved)

    loo_rows: list[dict[str, Any]] = []
    for omitted_index, omitted_name in enumerate(names):
        keep = [index for index in range(len(names)) if index != omitted_index]
        keep_ratios_pct = [additional[index] / fund[index] * 100.0 for index in keep]
        keep_additional = [additional[index] for index in keep]
        keep_approved = [approved[index] for index in keep]
        loo_rows.append(
            {
                "omitted_jurisdiction": omitted_name,
                "n_remaining": len(keep),
                "median_supplemental_to_fund_ratio_pct": quantile_r7(keep_ratios_pct, 0.50),
                "gini_additional_settlement": gini_nonnegative(keep_additional),
                "hhi_additional_settlement": sum(share * share for share in normalized_shares(keep_additional)),
                "approved_vs_additional_share_mismatch_d": mismatch_d(keep_approved, keep_additional),
            }
        )

    raw_by_name = {row["jurisdiction_name_cn"]: row for row in raw}
    linked_names = [row["jurisdiction_name_cn"] for row in linked]
    if len(set(linked_names)) != 31:
        raise ValueError("linked jurisdiction names are not unique")
    expected_linked_names = set(names) - {"兵团"}
    if set(linked_names) != expected_linked_names:
        raise ValueError("linked jurisdictions do not equal the 31 provinces in raw_v1")

    core_mismatch_count = 0
    standardized_rows: list[dict[str, Any]] = []
    standardized_fields = [
        "applications_per_10k_prior_year_discharges",
        "approved_per_10k_prior_year_discharges",
        "additional_cny_per_prior_year_discharge",
        "applications_per_10k_insured",
        "approved_per_10k_insured",
        "additional_cny_per_insured",
    ]
    for row in linked:
        name = row["jurisdiction_name_cn"]
        source = raw_by_name[name]
        for field in (
            "applications_n",
            "approved_n",
            "approval_rate_displayed_pct",
            "additional_settlement_100m_cny",
            "approved_case_fund_expenditure_100m_cny",
        ):
            if row[field] != source[field]:
                core_mismatch_count += 1
        a = int(row["applications_n"])
        b = int(row["approved_n"])
        r = float(row["additional_settlement_100m_cny"])
        discharges_10k = float(row["inpatient_discharges_10k_2024"])
        insured_10k = float(row["basic_medical_insured_10k_2024"])
        if discharges_10k <= 0 or insured_10k <= 0:
            raise ValueError(f"nonpositive normalization denominator for {name}")
        standardized_rows.append(
            {
                "jurisdiction_name_cn": name,
                "nhsa_source_row_number": int(row["nhsa_source_row_number"]),
                "applications_per_10k_prior_year_discharges": a / discharges_10k,
                "approved_per_10k_prior_year_discharges": b / discharges_10k,
                "additional_cny_per_prior_year_discharge": r * 10_000.0 / discharges_10k,
                "applications_per_10k_insured": a / insured_10k,
                "approved_per_10k_insured": b / insured_10k,
                "additional_cny_per_insured": r * 10_000.0 / insured_10k,
            }
        )

    if core_mismatch_count:
        raise ValueError(f"linked/raw core-field mismatches: {core_mismatch_count}")

    standardized_summary = {
        field: distribution_summary([float(row[field]) for row in standardized_rows])
        for field in standardized_fields
    }

    report: dict[str, Any] = {
        "schema": "independent_descriptive_check_v1",
        "inputs": {
            "raw_v1_csv": str(RAW_PATH.relative_to(ROOT)),
            "linked_raw_v2_csv": str(LINKED_PATH.relative_to(ROOT)),
            "official_national_additional_settlement_100m_cny": OFFICIAL_ADDITIONAL_SETTLEMENT_100M_CNY,
            "official_national_approved_case_fund_expenditure_100m_cny": OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY,
        },
        "checks": {
            "raw_row_count": len(raw),
            "raw_unique_jurisdiction_count": len(set(names)),
            "linked_row_count": len(linked),
            "linked_unique_jurisdiction_count": len(set(linked_names)),
            "linked_core_field_mismatch_count": core_mismatch_count,
            "xpcc_excluded_from_linked": "兵团" not in set(linked_names),
            "all_domain_checks_passed": True,
        },
        "national": {
            "applications_n": total_applications,
            "approved_n": total_approved,
            "approval_rate_pct": total_approved / total_applications * 100.0,
            "additional_settlement_province_sum_100m_cny": total_additional,
            "approved_case_fund_expenditure_province_sum_100m_cny": total_fund,
            "supplemental_to_fund_ratio_official_denominator": (
                OFFICIAL_ADDITIONAL_SETTLEMENT_100M_CNY
                / OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY
            ),
            "supplemental_to_fund_ratio_official_denominator_pct": (
                OFFICIAL_ADDITIONAL_SETTLEMENT_100M_CNY
                / OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY
                * 100.0
            ),
            "supplemental_to_fund_ratio_province_sum_denominator": total_additional / total_fund,
            "supplemental_to_fund_ratio_province_sum_denominator_pct": total_additional / total_fund * 100.0,
            "official_minus_province_sum_ratio_pp": (
                OFFICIAL_ADDITIONAL_SETTLEMENT_100M_CNY
                / OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY
                * 100.0
                - total_additional / total_fund * 100.0
            ),
            "additional_cny_per_approved_case": total_additional * 100_000_000.0 / total_approved,
            "fund_expenditure_cny_per_approved_case_official_denominator": (
                OFFICIAL_APPROVED_CASE_FUND_EXPENDITURE_100M_CNY * 100_000_000.0 / total_approved
            ),
            "fund_expenditure_cny_per_approved_case_province_sum_denominator": (
                total_fund * 100_000_000.0 / total_approved
            ),
        },
        "jurisdiction_distribution_summaries": {
            "supplemental_to_fund_ratio_pct": distribution_summary(supplemental_ratio_pct_values),
            "approval_rate_pct": distribution_summary(approval_rate_pct_values),
            "additional_cny_per_approved_case": distribution_summary(additional_per_approved_values),
            "fund_expenditure_cny_per_approved_case": distribution_summary(fund_per_approved_values),
        },
        "shares_and_mismatch": {
            "approved_share_sum": sum(approved_shares),
            "additional_share_sum": sum(additional_shares),
            "fund_share_sum": sum(fund_shares),
            "approved_vs_additional_share_mismatch_d": mismatch_d(approved, additional),
            "maximum_absolute_gap": max(
                (
                    {
                        "jurisdiction": row["jurisdiction_name_cn"],
                        "gap": row["additional_minus_approved_share_gap"],
                        "absolute_gap": abs(row["additional_minus_approved_share_gap"]),
                    }
                    for row in unit_rows
                ),
                key=lambda item: item["absolute_gap"],
            ),
        },
        "concentration": {
            "approved_cases": concentration(approved, names),
            "additional_settlement": concentration(additional, names),
            "approved_case_fund_expenditure": concentration(fund, names),
        },
        "leave_one_out_ranges": {
            key: {
                "minimum": extreme_with_name(loo_rows, key, "minimum"),
                "maximum": extreme_with_name(loo_rows, key, "maximum"),
            }
            for key in (
                "median_supplemental_to_fund_ratio_pct",
                "gini_additional_settlement",
                "hhi_additional_settlement",
                "approved_vs_additional_share_mismatch_d",
            )
        },
        "linked_31province_standardized_summaries": standardized_summary,
        "definitions": {
            "S": "additional_settlement_100m_cny / approved_case_fund_expenditure_100m_cny",
            "gap": "additional settlement share minus approved-case share",
            "D": "0.5 * sum(abs(additional share - approved-case share))",
            "standardized_hhi": "(HHI - 1/n) / (1 - 1/n)",
            "effective_n": "1 / HHI",
            "gini": "finite-vector Gini for nonnegative jurisdiction amounts",
            "quantiles": "R type-7 linear interpolation",
            "prior_year_service_denominator": "2024 inpatient discharges; a capacity proxy for 2025 outcomes, not a same-year incidence denominator",
        },
    }

    unit_fields = list(unit_rows[0].keys())
    loo_fields = list(loo_rows[0].keys())
    standardized_output_fields = list(standardized_rows[0].keys())
    write_csv(OUT_DIR / "independent_unit_metrics.csv", unit_rows, unit_fields)
    write_csv(OUT_DIR / "independent_leave_one_out.csv", loo_rows, loo_fields)
    write_csv(
        OUT_DIR / "independent_31province_standardized_metrics.csv",
        standardized_rows,
        standardized_output_fields,
    )
    with (OUT_DIR / "independent_descriptive_check.json").open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")

    print(json.dumps({
        "raw_rows": len(raw),
        "linked_rows": len(linked),
        "national_ratio_official_pct": report["national"]["supplemental_to_fund_ratio_official_denominator_pct"],
        "national_ratio_province_sum_pct": report["national"]["supplemental_to_fund_ratio_province_sum_denominator_pct"],
        "mismatch_d": report["shares_and_mismatch"]["approved_vs_additional_share_mismatch_d"],
        "outputs": [
            "verification/independent_descriptive_check.json",
            "verification/independent_unit_metrics.csv",
            "verification/independent_leave_one_out.csv",
            "verification/independent_31province_standardized_metrics.csv",
        ],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
