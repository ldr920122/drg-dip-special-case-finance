#!/usr/bin/env python3
"""Orchestrate a complete clean reproduction and reference comparison."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]


def clean_generated_outputs() -> None:
    for path in [
        PROJECT / "analysis-output" / "data",
        PROJECT / "analysis-output" / "diagnostics",
        PROJECT / "analysis-output" / "figures",
        PROJECT / "analysis-output" / "tables",
        PROJECT / "analysis-output" / "stage4_5",
    ]:
        if path.exists():
            shutil.rmtree(path)
    for path in [
        PROJECT / "analysis-output" / "analysis-report.md",
        PROJECT / "analysis-output" / "data3_final_claim_audit.md",
        PROJECT / "analysis-output" / "data3_method_gate_audit.md",
        PROJECT / "analysis-output" / "data3_output_qa.json",
        PROJECT / "analysis-output" / "figure-catalog.md",
        PROJECT / "analysis-output" / "publication_qa.md",
        PROJECT / "analysis-output" / "reproducibility_manifest.json",
        PROJECT / "analysis-output" / "stats-appendix.md",
        PROJECT / "analysis-output" / "summary_metrics.json",
        PROJECT / "analysis-output" / "stage4" / "paired_concentration_robustness.csv",
        PROJECT / "analysis-output" / "stage4" / "rounding_sensitivity.csv",
        PROJECT / "analysis-output" / "stage4" / "paired_concentration_report.md",
    ]:
        if path.exists():
            path.unlink()
    for pattern in [
        "independent_descriptive_check.json",
        "independent_descriptive_check.csv",
        "independent_31province_standardized_metrics.csv",
        "independent_leave_one_out.csv",
        "independent_unit_metrics.csv",
        "independent_regression_check.json",
        "independent_regression_check.csv",
        "data3_crosscheck_report.json",
        "data3_crosscheck_report.md",
        "release_reference_check.json",
    ]:
        path = PROJECT / "verification" / pattern
        if path.exists():
            path.unlink()


def run(relative: str) -> None:
    command = [sys.executable, str(PROJECT / relative)]
    environment = os.environ.copy()
    environment.setdefault("MPLCONFIGDIR", str(PROJECT / ".cache" / "matplotlib"))
    Path(environment["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
    print(f"[run] {relative}", flush=True)
    subprocess.run(command, cwd=PROJECT, env=environment, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--clean",
        action="store_true",
        help="remove only known generated outputs before reproduction",
    )
    args = parser.parse_args()

    if sys.version_info[:2] != (3, 12):
        raise SystemExit(
            f"Strict reproduction requires Python 3.12; observed {sys.version.split()[0]}"
        )
    if args.clean:
        clean_generated_outputs()

    for relative in [
        "scripts/run_data3_analysis.py",
        "verification/independent_descriptive_check.py",
        "verification/independent_regression_check.py",
        "scripts/compare_data3_verification.py",
        "scripts/verify_data3_outputs.py",
        "analysis-output/stage4/run_stage4_paired_concentration.py",
        "scripts/build_final_assets.py",
        "scripts/verify_reference_results.py",
        "scripts/audit_release.py",
    ]:
        run(relative)
    print("[complete] scientific outputs, independent checks and release audit passed")


if __name__ == "__main__":
    main()
