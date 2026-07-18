#!/usr/bin/env python3
"""Build the terminology-final supplementary assets from regenerated outputs.

This release-specific script contains no manuscript or literature-search input.
It changes only machine-readable field labels and the visible Figure S1 label;
all values come from the frozen main-analysis outputs.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / "analysis-output"
OUT = SOURCE / "stage4_5"
TABLE_OUT = OUT / "tables"
FIGURE_OUT = OUT / "figures"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def replace_exact(source: Path, target: Path, old: str, new: str, expected: int) -> None:
    text = source.read_text(encoding="utf-8")
    if text.count(old) != expected:
        raise RuntimeError(f"Unexpected occurrence count for {old!r} in {source}")
    target.write_text(text.replace(old, new), encoding="utf-8")


def build_tables() -> list[Path]:
    outputs: list[Path] = []
    source = SOURCE / "tables" / "supplement_table_s2_covariate_metadata.csv"
    text = source.read_text(encoding="utf-8")
    if text.count("secondary implementation-intensity proxy") != 2:
        raise RuntimeError("Unexpected secondary role count")
    if text.count("sensitivity implementation-intensity proxy") != 2:
        raise RuntimeError("Unexpected sensitivity role count")
    text = text.replace(
        "secondary implementation-intensity proxy",
        "secondary lagged contextualized ratio",
    ).replace(
        "sensitivity implementation-intensity proxy",
        "sensitivity lagged contextualized ratio",
    )
    target = TABLE_OUT / "supplement_table_s2_covariate_metadata_stage4_5.csv"
    target.write_text(text, encoding="utf-8")
    outputs.append(target)

    target = TABLE_OUT / "supplement_table_s3_sensitivity_stage4_5.csv"
    replace_exact(
        SOURCE / "tables" / "supplement_table_s3_sensitivity.csv",
        target,
        "mismatch_total_variation_d",
        "share_divergence_d",
        2,
    )
    outputs.append(target)

    target = TABLE_OUT / "table2_concentration_share_divergence_stage4_5.csv"
    replace_exact(
        SOURCE / "tables" / "table2_concentration_mismatch.csv",
        target,
        "mismatch_total_variation_d",
        "share_divergence_d",
        1,
    )
    outputs.append(target)
    return outputs


def build_figure_s1() -> list[Path]:
    source_path = FIGURE_OUT / "figure_s1_source_data_stage4_5.csv"
    replace_exact(
        SOURCE / "figures" / "figure_s1_source_data.csv",
        source_path,
        "mismatch_total_variation_d",
        "share_divergence_d",
        1,
    )
    source = pd.read_csv(source_path)
    summary = json.loads((SOURCE / "summary_metrics.json").read_text(encoding="utf-8"))

    metrics = [
        ("median_supplemental_to_fund_ratio", "Median ratio", 100.0),
        ("gini_additional_settlement", "Gini of additional settlements", 1.0),
        ("hhi_additional_settlement", "HHI of additional settlements", 1.0),
        ("share_divergence_d", "Share divergence (D)", 1.0),
    ]
    full_values = {
        "median_supplemental_to_fund_ratio": summary["distributions"]["supplemental_to_fund_ratio"]["median"],
        "gini_additional_settlement": summary["concentration"]["additional_settlement"]["gini"],
        "hhi_additional_settlement": summary["concentration"]["additional_settlement"]["hhi"],
        "share_divergence_d": summary["mismatch_total_variation_d"],
    }

    matplotlib.rcParams["svg.hashsalt"] = "drg-dip-stage4-5-figure-s1"
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 6.2))
    x = np.arange(len(source))
    for axis, (metric, label, scale) in zip(axes.flat, metrics):
        axis.scatter(x, scale * source[metric], s=18, color="#0072B2")
        axis.axhline(
            scale * full_values[metric],
            color="#000000",
            linestyle="--",
            linewidth=0.8,
        )
        axis.set_title(label)
        axis.set_xlabel("Deleted jurisdiction (source order)")
        axis.set_ylabel("%" if scale == 100 else "Index")
        axis.grid(axis="y")
    fig.tight_layout()

    base = FIGURE_OUT / "figure_s1_leave_one_out_stability_stage4_5"
    png, pdf, svg = base.with_suffix(".png"), base.with_suffix(".pdf"), base.with_suffix(".svg")
    fig.savefig(
        png,
        dpi=600,
        bbox_inches="tight",
        metadata={"Software": "Matplotlib; Stage 4.5 terminology remediation"},
    )
    fig.savefig(
        pdf,
        bbox_inches="tight",
        metadata={
            "CreationDate": None,
            "ModDate": None,
            "Creator": "Matplotlib; Stage 4.5 terminology remediation",
        },
    )
    fig.savefig(
        svg,
        bbox_inches="tight",
        metadata={"Date": None, "Creator": "Matplotlib; Stage 4.5 terminology remediation"},
    )
    plt.close(fig)
    return [source_path, png, pdf, svg]


def main() -> None:
    TABLE_OUT.mkdir(parents=True, exist_ok=True)
    FIGURE_OUT.mkdir(parents=True, exist_ok=True)
    files = [*build_tables(), *build_figure_s1()]
    manifest = {
        "schema": "drg-dip-release-final-assets-v1",
        "outputs": {
            str(path.relative_to(PROJECT)): sha256(path)
            for path in sorted(files, key=lambda item: str(item))
        },
        "terminology_assertions": {
            "implementation_intensity_occurrences_in_final_s2": 0,
            "mismatch_field_occurrences_in_final_machine_assets": 0,
            "figure_s1_visible_label": "Share divergence (D)",
        },
    }
    (OUT / "asset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": "completed", "outputs": len(files)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
