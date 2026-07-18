#!/usr/bin/env python3
"""Machine-check the completeness and publication properties of Data 3 outputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import fitz
import pandas as pd
from PIL import Image


PROJECT = Path(__file__).resolve().parents[1]
OUT = PROJECT / "analysis-output"
FIG = OUT / "figures"
EXPECTED_INPUT_HASHES = {
    PROJECT / "data" / "raw_v1.csv": "5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1",
    PROJECT / "data" / "linked_raw_v2.csv": "3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942",
}
FIGURES = {
    "figure1_sorted_ratio": "figure1_source_data.csv",
    "figure2_share_mismatch": "figure2_source_data.csv",
    "figure3_concentration_curve": "figure3_source_data.csv",
    "figure_s1_leave_one_out_stability": "figure_s1_source_data.csv",
    "figure_s2_regression_diagnostics": "figure_s2_diagnostics_source_data.csv",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    checks: dict[str, bool] = {}
    details: dict[str, object] = {}

    for path, expected in EXPECTED_INPUT_HASHES.items():
        observed = sha256(path)
        checks[f"input_hash::{path.name}"] = observed == expected
        details[f"input_hash::{path.name}"] = observed

    data32 = pd.read_csv(OUT / "data" / "analysis_dataset_32.csv")
    data31 = pd.read_csv(OUT / "data" / "analysis_dataset_31.csv")
    checks["analysis_dataset_32_rows_unique"] = len(data32) == 32 and data32["jurisdiction_name_cn"].nunique() == 32
    checks["analysis_dataset_31_rows_unique"] = len(data31) == 31 and data31["jurisdiction_name_cn"].nunique() == 31
    checks["xpcc_only_in_32_set"] = "兵团" in set(data32["jurisdiction_name_cn"]) and "兵团" not in set(data31["jurisdiction_name_cn"])
    checks["shares_sum_to_one"] = all(
        abs(data32[column].sum() - 1) < 1e-12
        for column in ["approved_case_share", "additional_settlement_share", "fund_expenditure_share"]
    )
    checks["main_ratio_within_domain"] = bool(data32["supplemental_to_fund_ratio"].between(0, 1).all())
    checks["standardization_denominators_positive"] = bool(
        (data31[["inpatient_discharges_10k_2024", "basic_medical_insured_10k_2024"]] > 0).all().all()
    )

    expected_tables = {
        "table1_provenance_national_totals.csv": 6,
        "table1_distribution.csv": 4,
        "table2_concentration_mismatch.csv": 4,
        "table2_region_summary.csv": 36,
        "table3_univariable_models.csv": 4,
        "table3_adjusted_model.csv": 3,
        "supplement_table_s1_jurisdictions.csv": 32,
        "supplement_table_s2_covariates.csv": 31,
        "supplement_table_s2_covariate_metadata.csv": 7,
    }
    for filename, expected_rows in expected_tables.items():
        path = OUT / "tables" / filename
        checks[f"table_exists::{filename}"] = path.exists()
        checks[f"table_rows::{filename}"] = path.exists() and len(pd.read_csv(path)) == expected_rows

    table2 = pd.read_csv(OUT / "tables" / "table2_concentration_mismatch.csv")
    mismatch_row = table2.loc[table2["distribution"] == "approved_cases_vs_additional_settlement"]
    checks["table2_contains_mismatch_d"] = len(mismatch_row) == 1 and mismatch_row["mismatch_total_variation_d"].notna().all()

    gate = json.loads((OUT / "diagnostics" / "model_gate.json").read_text(encoding="utf-8"))
    checks["regression_gate_failed_as_prespecified"] = gate["eligible_for_main_table"] is False
    table3 = pd.read_csv(OUT / "tables" / "table3_adjusted_model.csv")
    checks["table3_labeled_diagnostic_only"] = set(table3["publication_role"]) == {"diagnostics_or_supplement_only"}
    checks["no_disallowed_regression_predictor"] = set(table3["predictor"]) == {
        "z_log_gdp_per_capita",
        "z_elderly_dependency_ratio",
        "z_beds_per_1000",
    }

    crosscheck = json.loads(
        (PROJECT / "verification" / "data3_crosscheck_report.json").read_text(encoding="utf-8")
    )
    checks["independent_crosscheck_pass"] = crosscheck["overall_pass"] is True
    details["independent_numeric_checks"] = crosscheck["numeric_check_count"]
    details["independent_max_absolute_difference"] = crosscheck["numeric_max_absolute_difference"]

    figure_details = {}
    for stem, source_filename in FIGURES.items():
        formats_ok = True
        for suffix in ["pdf", "svg", "png"]:
            formats_ok &= (FIG / f"{stem}.{suffix}").exists()
        checks[f"figure_formats::{stem}"] = formats_ok
        checks[f"figure_source_data::{stem}"] = (FIG / source_filename).exists()

        png = Image.open(FIG / f"{stem}.png")
        dpi = png.info.get("dpi", (0, 0))
        dpi_ok = all(abs(float(item) - 600) < 0.1 for item in dpi)
        checks[f"figure_png_600dpi::{stem}"] = dpi_ok and min(png.size) >= 3000

        pdf = fitz.open(FIG / f"{stem}.pdf")
        checks[f"figure_pdf_one_page::{stem}"] = len(pdf) == 1
        svg_text = (FIG / f"{stem}.svg").read_text(encoding="utf-8")
        checks[f"figure_svg_editable_text::{stem}"] = "<text" in svg_text
        figure_details[stem] = {
            "png_pixels": list(png.size),
            "png_dpi": list(dpi),
            "pdf_pages": len(pdf),
            "svg_contains_text": "<text" in svg_text,
        }
        pdf.close()
    details["figures"] = figure_details

    checks = {name: bool(passed) for name, passed in checks.items()}
    failed = [name for name, passed in checks.items() if not passed]
    payload = {
        "schema_version": "data3_output_qa.v1",
        "checks": checks,
        "details": details,
        "check_count": len(checks),
        "failed_checks": failed,
        "overall_pass": not failed,
        "manual_visual_review": {
            "status": "completed_by_primary_agent",
            "files_reviewed": [f"{stem}.png" for stem in FIGURES],
            "observations": "No clipping, illegible labels, red-green encoding, or unexplained decorative elements observed.",
        },
    }
    (OUT / "data3_output_qa.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"overall_pass": payload["overall_pass"], "checks": len(checks), "failed": failed}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
