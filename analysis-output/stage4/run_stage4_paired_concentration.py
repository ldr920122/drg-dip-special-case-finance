#!/usr/bin/env python3
"""Independent Stage 4 paired concentration robustness analysis.

The script reads only the frozen 32-unit NHSA transcription, independently
recomputes concentration for approved cases and additional settlements, and
writes paired full-sample, leave-one-jurisdiction-out, and display-rounding
outputs. It does not modify any frozen input or pre-existing analysis output.
"""

from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path
from typing import Iterable, Sequence


SCRIPT = Path(__file__).resolve()
OUT_DIR = SCRIPT.parent
PROJECT = SCRIPT.parents[2]
INPUT = PROJECT / "data" / "raw_v1.csv"
PAIRED_CSV = OUT_DIR / "paired_concentration_robustness.csv"
ROUNDING_CSV = OUT_DIR / "rounding_sensitivity.csv"
REPORT_MD = OUT_DIR / "paired_concentration_report.md"

EXPECTED_INPUT_SHA256 = "5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1"
ROUNDING_DELTA_100M_CNY = 0.005
EXPECTED_N = 32

EXPECTED_MAIN = {
    "cr4": (0.41070975848499353, 0.36704304334646864),
    "cr8": (0.59390584232300225, 0.58563200969990903),
    "hhi": (0.068852812104009953, 0.06046425078888483),
    "gini": (0.49923162355376149, 0.49527792512882690),
}

METRICS = ("cr4", "cr8", "hhi", "gini")
METRIC_LABELS = {
    "cr4": "CR4",
    "cr8": "CR8",
    "hhi": "HHI",
    "gini": "Gini",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fsum(values: Iterable[float]) -> float:
    return math.fsum(values)


def gini(values: Sequence[float]) -> float:
    x = [float(value) for value in values]
    total = fsum(x)
    if not x or total <= 0 or any(value < 0 for value in x):
        raise ValueError("Gini requires non-negative values with a positive sum")
    pairwise = fsum(abs(left - right) for left in x for right in x)
    return pairwise / (2.0 * len(x) * total)


def concentration(values: Sequence[float]) -> dict[str, float]:
    x = [float(value) for value in values]
    total = fsum(x)
    if len(x) < 8 or total <= 0 or any(value < 0 for value in x):
        raise ValueError("Concentration metrics require at least eight non-negative values")
    shares = [value / total for value in x]
    descending = sorted(shares, reverse=True)
    return {
        "cr4": fsum(descending[:4]),
        "cr8": fsum(descending[:8]),
        "hhi": fsum(share * share for share in shares),
        "gini": gini(x),
    }


def load_frozen_input() -> list[dict[str, object]]:
    observed_hash = sha256(INPUT)
    if observed_hash != EXPECTED_INPUT_SHA256:
        raise RuntimeError(
            f"Frozen input hash mismatch: {observed_hash} != {EXPECTED_INPUT_SHA256}"
        )
    with INPUT.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for source in reader:
            rows.append(
                {
                    "source_row_number": int(source["source_row_number"]),
                    "jurisdiction_name_cn": source["jurisdiction_name_cn"],
                    "approved_n": int(source["approved_n"]),
                    "additional_settlement_100m_cny": float(
                        source["additional_settlement_100m_cny"]
                    ),
                }
            )
    if len(rows) != EXPECTED_N:
        raise RuntimeError(f"Expected {EXPECTED_N} rows, found {len(rows)}")
    names = [str(row["jurisdiction_name_cn"]) for row in rows]
    if len(set(names)) != EXPECTED_N:
        raise RuntimeError("Duplicate jurisdiction names in frozen input")
    if any(int(row["approved_n"]) <= 0 for row in rows):
        raise RuntimeError("Approved-case counts must be positive")
    if any(float(row["additional_settlement_100m_cny"]) <= 0 for row in rows):
        raise RuntimeError("Additional-settlement amounts must be positive")
    if sum(int(row["approved_n"]) for row in rows) != 2_070_803:
        raise RuntimeError("Approved-case total does not reproduce the frozen total")
    if not math.isclose(
        fsum(float(row["additional_settlement_100m_cny"]) for row in rows),
        263.92,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise RuntimeError("Additional-settlement total does not reproduce the frozen total")
    return rows


def scenario_id(removed: dict[str, object] | None) -> str:
    if removed is None:
        return "full_32"
    return f"loo_without_{int(removed['source_row_number']):02d}"


def direction(value: float, tolerance: float = 1e-15) -> str:
    if value < -tolerance:
        return "additional_lower"
    if value > tolerance:
        return "additional_higher"
    return "equal_within_tolerance"


def paired_rows(data: list[dict[str, object]]) -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    scenarios: list[tuple[dict[str, object] | None, list[dict[str, object]]]] = [
        (None, data)
    ]
    scenarios.extend(
        (removed, [row for row in data if row is not removed]) for removed in data
    )
    for removed, subset in scenarios:
        approved = concentration([float(row["approved_n"]) for row in subset])
        additional = concentration(
            [float(row["additional_settlement_100m_cny"]) for row in subset]
        )
        for metric in METRICS:
            difference = additional[metric] - approved[metric]
            output.append(
                {
                    "analysis_set_id": scenario_id(removed),
                    "removed_jurisdiction_cn": (
                        "" if removed is None else removed["jurisdiction_name_cn"]
                    ),
                    "n_units": len(subset),
                    "metric": metric,
                    "approved_case_value": approved[metric],
                    "additional_settlement_value": additional[metric],
                    "difference_additional_minus_approved": difference,
                    "direction": direction(difference),
                }
            )
    return output


def cr_rounding_bounds(
    observed: Sequence[float], lower: Sequence[float], upper: Sequence[float], k: int
) -> tuple[float, float, bool, str]:
    ranked = sorted(range(len(observed)), key=lambda idx: (-observed[idx], idx))
    top = set(ranked[:k])
    rest = set(ranked[k:])
    membership_stable = min(lower[idx] for idx in top) >= max(
        upper[idx] for idx in rest
    ) - 1e-15
    if not membership_stable:
        return (
            float("nan"),
            float("nan"),
            False,
            "not computed because top-k membership can change within rounding intervals",
        )
    top_lower = fsum(lower[idx] for idx in top)
    top_upper = fsum(upper[idx] for idx in top)
    rest_lower = fsum(lower[idx] for idx in rest)
    rest_upper = fsum(upper[idx] for idx in rest)
    exact_lower = top_lower / (top_lower + rest_upper)
    exact_upper = top_upper / (top_upper + rest_lower)
    return (
        exact_lower,
        exact_upper,
        True,
        "exact box bound; top-k membership stable over all independent rounding intervals",
    )


def hhi_rounding_bounds(
    lower: Sequence[float], upper: Sequence[float]
) -> tuple[float, float, str]:
    lower_shares = []
    upper_shares = []
    for idx in range(len(lower)):
        lower_shares.append(
            lower[idx] / (lower[idx] + fsum(upper[j] for j in range(len(upper)) if j != idx))
        )
        upper_shares.append(
            upper[idx] / (upper[idx] + fsum(lower[j] for j in range(len(lower)) if j != idx))
        )
    lower_bound = fsum(value * value for value in lower_shares)
    upper_bound = fsum(value * value for value in upper_shares)
    return (
        lower_bound,
        upper_bound,
        "rigorous conservative interval from simultaneous componentwise share bounds",
    )


def gini_rounding_bounds(
    lower: Sequence[float], upper: Sequence[float]
) -> tuple[float, float, str]:
    pairwise_lower = 0.0
    pairwise_upper = 0.0
    for i in range(len(lower)):
        for j in range(len(lower)):
            minimum_distance = max(0.0, lower[i] - upper[j], lower[j] - upper[i])
            maximum_distance = max(upper[i] - lower[j], upper[j] - lower[i])
            pairwise_lower += minimum_distance
            pairwise_upper += maximum_distance
    n = len(lower)
    lower_bound = pairwise_lower / (2.0 * n * fsum(upper))
    upper_bound = pairwise_upper / (2.0 * n * fsum(lower))
    return (
        lower_bound,
        upper_bound,
        "rigorous conservative interval from pairwise-distance and total-sum bounds",
    )


def rounding_rows(data: list[dict[str, object]]) -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    scenarios: list[tuple[dict[str, object] | None, list[dict[str, object]]]] = [
        (None, data)
    ]
    scenarios.extend(
        (removed, [row for row in data if row is not removed]) for removed in data
    )
    for removed, subset in scenarios:
        approved_values = [float(row["approved_n"]) for row in subset]
        additional_values = [
            float(row["additional_settlement_100m_cny"]) for row in subset
        ]
        lower = [max(0.0, value - ROUNDING_DELTA_100M_CNY) for value in additional_values]
        upper = [value + ROUNDING_DELTA_100M_CNY for value in additional_values]
        approved = concentration(approved_values)
        additional = concentration(additional_values)
        for metric in METRICS:
            membership_stable: bool | str = ""
            if metric in {"cr4", "cr8"}:
                k = 4 if metric == "cr4" else 8
                low_bound, high_bound, membership_stable, method = cr_rounding_bounds(
                    additional_values, lower, upper, k
                )
            elif metric == "hhi":
                low_bound, high_bound, method = hhi_rounding_bounds(lower, upper)
            else:
                low_bound, high_bound, method = gini_rounding_bounds(lower, upper)
            diff_observed = additional[metric] - approved[metric]
            diff_lower = low_bound - approved[metric]
            diff_upper = high_bound - approved[metric]
            if math.isnan(diff_lower) or math.isnan(diff_upper):
                guaranteed = "not_established"
            elif diff_upper < 0:
                guaranteed = "additional_lower_for_all_admissible_roundings"
            elif diff_lower > 0:
                guaranteed = "additional_higher_for_all_admissible_roundings"
            else:
                guaranteed = "direction_not_guaranteed"
            output.append(
                {
                    "analysis_set_id": scenario_id(removed),
                    "removed_jurisdiction_cn": (
                        "" if removed is None else removed["jurisdiction_name_cn"]
                    ),
                    "n_units": len(subset),
                    "metric": metric,
                    "rounding_delta_100m_cny": ROUNDING_DELTA_100M_CNY,
                    "approved_case_value_fixed": approved[metric],
                    "additional_observed_value": additional[metric],
                    "additional_lower_bound": low_bound,
                    "additional_upper_bound": high_bound,
                    "difference_observed": diff_observed,
                    "difference_lower_bound": diff_lower,
                    "difference_upper_bound": diff_upper,
                    "direction_guarantee": guaranteed,
                    "top_k_membership_stable": membership_stable,
                    "bound_method": method,
                }
            )
    return output


def format_float(value: object) -> str:
    if value is None or value == "":
        return ""
    numeric = float(value)
    if math.isnan(numeric):
        return ""
    return format(numeric, ".17g")


def write_csv(path: Path, rows: list[dict[str, object]], fields: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        for source in rows:
            row = dict(source)
            for key, value in row.items():
                if isinstance(value, float):
                    row[key] = format_float(value)
            writer.writerow(row)


def assert_main_reproduction(rows: list[dict[str, object]]) -> None:
    full = {
        str(row["metric"]): row
        for row in rows
        if row["analysis_set_id"] == "full_32"
    }
    for metric, (expected_approved, expected_additional) in EXPECTED_MAIN.items():
        observed_approved = float(full[metric]["approved_case_value"])
        observed_additional = float(full[metric]["additional_settlement_value"])
        if not math.isclose(observed_approved, expected_approved, rel_tol=0, abs_tol=1e-12):
            raise RuntimeError(f"Approved-case {metric} does not reproduce main analysis")
        if not math.isclose(observed_additional, expected_additional, rel_tol=0, abs_tol=1e-12):
            raise RuntimeError(f"Additional-settlement {metric} does not reproduce main analysis")


def report_number(value: float) -> str:
    return f"{value:.6f}"


def report_markdown(
    paired: list[dict[str, object]], rounding: list[dict[str, object]]
) -> str:
    full_paired = {
        str(row["metric"]): row
        for row in paired
        if row["analysis_set_id"] == "full_32"
    }
    full_rounding = {
        str(row["metric"]): row
        for row in rounding
        if row["analysis_set_id"] == "full_32"
    }

    loo_summary: dict[str, dict[str, object]] = {}
    rounding_summary: dict[str, dict[str, object]] = {}
    for metric in METRICS:
        loo = [
            row
            for row in paired
            if row["metric"] == metric and row["analysis_set_id"] != "full_32"
        ]
        differences = [float(row["difference_additional_minus_approved"]) for row in loo]
        closest = min(loo, key=lambda row: abs(float(row["difference_additional_minus_approved"])))
        loo_summary[metric] = {
            "minimum": min(differences),
            "maximum": max(differences),
            "negative_n": sum(value < 0 for value in differences),
            "positive_n": sum(value > 0 for value in differences),
            "positive_removed": [
                str(row["removed_jurisdiction_cn"])
                for row in loo
                if float(row["difference_additional_minus_approved"]) > 0
            ],
            "closest_removed": closest["removed_jurisdiction_cn"],
            "closest_difference": float(closest["difference_additional_minus_approved"]),
        }
        all_rounding = [row for row in rounding if row["metric"] == metric]
        guaranteed_n = sum(
            row["direction_guarantee"]
            == "additional_lower_for_all_admissible_roundings"
            for row in all_rounding
        )
        rounding_summary[metric] = {
            "minimum_lower": min(float(row["difference_lower_bound"]) for row in all_rounding),
            "maximum_upper": max(float(row["difference_upper_bound"]) for row in all_rounding),
            "guaranteed_n": guaranteed_n,
            "contexts_n": len(all_rounding),
            "not_lower_contexts": [
                (
                    "full_32"
                    if row["analysis_set_id"] == "full_32"
                    else f"without {row['removed_jurisdiction_cn']}"
                )
                + f" ({row['direction_guarantee']})"
                for row in all_rounding
                if row["direction_guarantee"]
                != "additional_lower_for_all_admissible_roundings"
            ],
        }

    point_loo_robust = [
        metric for metric in METRICS if int(loo_summary[metric]["negative_n"]) == 32
    ]
    combined_robust = [
        metric
        for metric in METRICS
        if int(rounding_summary[metric]["guaranteed_n"])
        == int(rounding_summary[metric]["contexts_n"])
    ]

    if len(combined_robust) == len(METRICS):
        wording = (
            "Across CR4, CR8, HHI and Gini, additional settlements were less "
            "geographically concentrated than approved cases; the direction was retained "
            "in every leave-one-jurisdiction-out analysis and throughout the independent "
            "display-rounding intervals."
        )
        weakening = "No directional weakening is required for these four paired indices."
    else:
        robust_labels = ", ".join(METRIC_LABELS[item] for item in combined_robust) or "none"
        sensitive_labels = ", ".join(
            METRIC_LABELS[item] for item in METRICS if item not in combined_robust
        )
        wording = (
            "In the full 32-unit snapshot, point estimates for additional settlements were "
            "lower than those for approved cases on CR4, CR8, HHI and Gini."
        )
        weakening = (
            f"Direction was jointly robust to deletion and display rounding for {robust_labels}; "
            f"do not claim universal robustness for {sensitive_labels}."
        )

    lines = [
        "# Stage 4 paired concentration robustness report",
        "",
        "## Analysis question",
        "",
        "Do the paired differences `additional settlement concentration − approved-case "
        "concentration` retain their direction when each jurisdiction is deleted in turn "
        "and when the additional-settlement amounts are allowed to vary within the source "
        "table's displayed precision?",
        "",
        "## Frozen input and independent implementation",
        "",
        f"- Input: `data/raw_v1.csv` (32 units; SHA-256 `{EXPECTED_INPUT_SHA256}`).",
        "- Approved-case counts are treated as the displayed integer counts. Only the "
        "additional-settlement field is varied for rounding sensitivity.",
        "- The monetary field is displayed to 0.01 hundred million CNY. Each value is "
        "therefore placed in the conservative closed interval `displayed ± 0.005` hundred "
        "million CNY; no probability model or extra measurement precision is assumed.",
        "- The script uses only the Python standard library, has no random component, checks "
        "the frozen input hash, and reproduces the four published full-sample pairs to "
        "absolute tolerance `1e-12`.",
        "",
        "## Formulas",
        "",
        "For distribution values `x_i`, shares are `p_i=x_i/Σx_i`; CR4 and CR8 are the "
        "sums of the four and eight largest shares; `HHI=Σp_i²`; and "
        "`Gini=Σ_iΣ_j|x_i−x_j|/(2nΣ_i x_i)`. Each paired difference is the "
        "additional-settlement value minus the approved-case value. Negative values mean "
        "lower geographic concentration for additional settlements on that index.",
        "",
        "## Full 32-unit paired estimates",
        "",
        "| Metric | Approved cases | Additional settlements | Difference (additional − approved) | Direction |",
        "|---|---:|---:|---:|---|",
    ]
    for metric in METRICS:
        row = full_paired[metric]
        lines.append(
            "| "
            + METRIC_LABELS[metric]
            + " | "
            + report_number(float(row["approved_case_value"]))
            + " | "
            + report_number(float(row["additional_settlement_value"]))
            + " | "
            + report_number(float(row["difference_additional_minus_approved"]))
            + " | additional lower |"
        )

    lines.extend(
        [
            "",
            "## Leave-one-jurisdiction-out paired differences",
            "",
            "The ranges below are observed deletion ranges, not confidence intervals.",
            "",
            "| Metric | Minimum difference | Maximum difference | Negative deletions | Positive deletions | Closest-to-zero deletion |",
            "|---|---:|---:|---:|---:|---|",
        ]
    )
    for metric in METRICS:
        item = loo_summary[metric]
        lines.append(
            f"| {METRIC_LABELS[metric]} | {report_number(float(item['minimum']))} | "
            f"{report_number(float(item['maximum']))} | {item['negative_n']}/32 | "
            f"{item['positive_n']}/32 | {item['closest_removed']} "
            f"({report_number(float(item['closest_difference']))}) |"
        )

    reversal_lines = []
    for metric in METRICS:
        removed = list(loo_summary[metric]["positive_removed"])
        if removed:
            reversal_lines.append(
                f"- {METRIC_LABELS[metric]} point-direction reversals: " + ", ".join(removed) + "."
            )
    if reversal_lines:
        lines.extend(["", "Observed LOO reversals:", "", *reversal_lines])

    lines.extend(
        [
            "",
            "## Display-rounding sensitivity",
            "",
            "CR4/CR8 bounds are exact over the independent rounding box whenever top-k "
            "membership is stable; the script verifies this for every reported context. "
            "HHI and Gini use rigorous conservative bounds, so their endpoints need not be "
            "jointly attainable. A negative upper bound is therefore sufficient to establish "
            "direction across every admissible rounding value.",
            "",
            "| Metric | Full-sample difference interval | Combined full + 32 LOO conservative envelope | Contexts guaranteed additional lower |",
            "|---|---:|---:|---:|",
        ]
    )
    for metric in METRICS:
        full = full_rounding[metric]
        combined = rounding_summary[metric]
        lines.append(
            f"| {METRIC_LABELS[metric]} | "
            f"[{report_number(float(full['difference_lower_bound']))}, "
            f"{report_number(float(full['difference_upper_bound']))}] | "
            f"[{report_number(float(combined['minimum_lower']))}, "
            f"{report_number(float(combined['maximum_upper']))}] | "
            f"{combined['guaranteed_n']}/{combined['contexts_n']} |"
        )

    nonrobust_rounding_lines = []
    for metric in METRICS:
        contexts = list(rounding_summary[metric]["not_lower_contexts"])
        if contexts:
            nonrobust_rounding_lines.append(
                f"- {METRIC_LABELS[metric]}: " + "; ".join(contexts) + "."
            )
    if nonrobust_rounding_lines:
        lines.extend(
            [
                "",
                "Contexts in which the rounding interval does not guarantee an "
                "additional-lower direction:",
                "",
                *nonrobust_rounding_lines,
            ]
        )

    point_labels = ", ".join(METRIC_LABELS[item] for item in point_loo_robust) or "none"
    combined_labels = ", ".join(METRIC_LABELS[item] for item in combined_robust) or "none"
    lines.extend(
        [
            "",
            "## Directional conclusion",
            "",
            f"- Direction retained in all 32 point-estimate LOO analyses: {point_labels}.",
            f"- Direction guaranteed across the full sample and every LOO set under the "
            f"rounding bounds: {combined_labels}.",
            "",
            "Recommended manuscript wording:",
            "",
            f"> {wording}",
            "",
            f"Wording boundary: {weakening}",
            "",
            "Do not convert this comparison into a fairness, adequacy, profitability, "
            "redistribution, or causal statement. Geographic concentration is driven by the "
            "observed administrative distributions and is not an equity concentration measure.",
            "",
            "## Reproducibility",
            "",
            "Run from the project root:",
            "",
            "```bash",
            "python3 analysis-output/stage4/run_stage4_paired_concentration.py",
            "```",
            "",
            "Generated files:",
            "",
            "- `analysis-output/stage4/paired_concentration_robustness.csv`",
            "- `analysis-output/stage4/rounding_sensitivity.csv`",
            "- `analysis-output/stage4/paired_concentration_report.md`",
            "",
            "Machine-readable CSV values retain computational precision for exact rerun "
            "comparison; they do not imply greater source-data precision than the displayed "
            "integer counts and two-decimal monetary amounts.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = load_frozen_input()
    paired = paired_rows(data)
    assert_main_reproduction(paired)
    rounding = rounding_rows(data)
    write_csv(
        PAIRED_CSV,
        paired,
        (
            "analysis_set_id",
            "removed_jurisdiction_cn",
            "n_units",
            "metric",
            "approved_case_value",
            "additional_settlement_value",
            "difference_additional_minus_approved",
            "direction",
        ),
    )
    write_csv(
        ROUNDING_CSV,
        rounding,
        (
            "analysis_set_id",
            "removed_jurisdiction_cn",
            "n_units",
            "metric",
            "rounding_delta_100m_cny",
            "approved_case_value_fixed",
            "additional_observed_value",
            "additional_lower_bound",
            "additional_upper_bound",
            "difference_observed",
            "difference_lower_bound",
            "difference_upper_bound",
            "direction_guarantee",
            "top_k_membership_stable",
            "bound_method",
        ),
    )
    REPORT_MD.write_text(report_markdown(paired, rounding), encoding="utf-8", newline="\n")
    print(
        "completed: "
        f"input_sha256={EXPECTED_INPUT_SHA256} "
        f"paired_rows={len(paired)} rounding_rows={len(rounding)}"
    )


if __name__ == "__main__":
    main()
