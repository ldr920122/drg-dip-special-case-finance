#!/usr/bin/env python3
"""Compare regenerated machine-readable outputs with the frozen reference set."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
REFERENCE = PROJECT / "reference-results"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def add_directory(pairs: list[tuple[Path, Path]], generated: Path, reference: Path) -> None:
    for expected in sorted(reference.iterdir()):
        if expected.is_file():
            pairs.append((generated / expected.name, expected))


def main() -> None:
    pairs: list[tuple[Path, Path]] = [
        (PROJECT / "analysis-output" / "summary_metrics.json", REFERENCE / "summary_metrics.json"),
        (PROJECT / "analysis-output" / "data3_output_qa.json", REFERENCE / "data3_output_qa.json"),
        (
            PROJECT / "verification" / "data3_crosscheck_report.json",
            REFERENCE / "data3_crosscheck_report.json",
        ),
    ]
    add_directory(pairs, PROJECT / "analysis-output" / "tables", REFERENCE / "tables")
    add_directory(pairs, PROJECT / "analysis-output" / "diagnostics", REFERENCE / "diagnostics")
    add_directory(
        pairs,
        PROJECT / "analysis-output" / "figures",
        REFERENCE / "figure-source-data",
    )
    add_directory(pairs, PROJECT / "analysis-output" / "stage4", REFERENCE / "stage4")
    for expected in sorted((REFERENCE / "stage4_5").iterdir()):
        if expected.name == "figure_s1_source_data_stage4_5.csv":
            continue
        pairs.append(
            (
                PROJECT / "analysis-output" / "stage4_5" / "tables" / expected.name,
                expected,
            )
        )
    pairs.append(
        (
            PROJECT / "analysis-output" / "stage4_5" / "figures" / "figure_s1_source_data_stage4_5.csv",
            REFERENCE / "stage4_5" / "figure_s1_source_data_stage4_5.csv",
        )
    )

    results = []
    for generated, expected in pairs:
        exists = generated.exists() and expected.exists()
        generated_hash = sha256(generated) if generated.exists() else None
        expected_hash = sha256(expected) if expected.exists() else None
        results.append(
            {
                "generated": str(generated.relative_to(PROJECT)),
                "reference": str(expected.relative_to(PROJECT)),
                "generated_sha256": generated_hash,
                "reference_sha256": expected_hash,
                "pass": exists and generated_hash == expected_hash,
            }
        )

    failed = [item for item in results if not item["pass"]]
    payload = {
        "schema": "drg-dip-reference-check-v1",
        "comparison_count": len(results),
        "failed_count": len(failed),
        "overall_pass": not failed,
        "comparisons": results,
    }
    output = PROJECT / "verification" / "release_reference_check.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"overall_pass": not failed, "comparisons": len(results), "failed": len(failed)}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
