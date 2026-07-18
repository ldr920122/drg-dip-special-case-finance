#!/usr/bin/env python3
"""Create the intended-deposit manifest and scan for leakage/copyright hazards."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
MANIFEST = PROJECT / "provenance" / "release_manifest.json"
AUDIT = PROJECT / "provenance" / "release_audit.json"
SELF_RELATIVE = Path("scripts/audit_release.py")
GENERATED_RECORDS = {
    Path("provenance/release_manifest.json"),
    Path("provenance/release_audit.json"),
}
FORBIDDEN_BINARY_SUFFIXES = {
    ".7z",
    ".caj",
    ".doc",
    ".docx",
    ".gif",
    ".htm",
    ".html",
    ".jpeg",
    ".jpg",
    ".kdh",
    ".nh",
    ".pdf",
    ".png",
    ".rar",
    ".ris",
    ".xls",
    ".xlsx",
    ".zip",
}
TEXT_SUFFIXES = {"", ".cff", ".csv", ".gitignore", ".json", ".md", ".py", ".txt"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def intended_deposit_file(path: Path) -> bool:
    relative = path.relative_to(PROJECT)
    if relative in GENERATED_RECORDS:
        return False
    if any(part in {".cache", ".git", ".venv", "__pycache__"} for part in relative.parts):
        return False
    if relative.parts and relative.parts[0] == "analysis-output":
        return relative == Path("analysis-output/stage4/run_stage4_paired_concentration.py")
    if relative.parts and relative.parts[0] == "verification":
        return relative.suffix == ".py"
    return True


def read_text(path: Path) -> str | None:
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".gitignore":
        return None
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def main() -> None:
    files = sorted(
        (path for path in PROJECT.rglob("*") if path.is_file() and intended_deposit_file(path)),
        key=lambda item: str(item.relative_to(PROJECT)),
    )
    manifest_files = {
        str(path.relative_to(PROJECT)): {
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
        }
        for path in files
    }

    forbidden_binaries = [
        str(path.relative_to(PROJECT))
        for path in files
        if path.suffix.lower() in FORBIDDEN_BINARY_SUFFIXES
    ]
    absolute_local_paths: list[dict[str, object]] = []
    secret_like_tokens: list[dict[str, object]] = []
    personal_identifiers: list[dict[str, object]] = []

    local_path_patterns = [
        re.compile(r"/Users/[^/\s]+/"),
        re.compile(r"[A-Za-z]:\\\\Users\\\\[^\\\s]+\\\\"),
    ]
    secret_patterns = [
        re.compile(r"(?i)(?:password|passwd|pwd)\s*[:=]\s*[^\s\"']{4,}"),
        re.compile(r"(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?token)\s*[:=]\s*[^\s\"']{8,}"),
        re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)authorization\s*:\s*(?:bearer|basic)\s+\S+"),
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ]
    personal_patterns = [
        ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
        (
            "mainland_china_mobile",
            re.compile(r"(?<![.\d])1[3-9]\d{9}(?![.\d])"),
        ),
        (
            "mainland_china_id",
            re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[0-9Xx](?!\d)"),
        ),
    ]

    for path in files:
        relative = path.relative_to(PROJECT)
        text = read_text(path)
        if text is None or relative == SELF_RELATIVE:
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            for pattern in local_path_patterns:
                if pattern.search(line):
                    absolute_local_paths.append({"file": str(relative), "line": line_number})
            for pattern in secret_patterns:
                if pattern.search(line):
                    secret_like_tokens.append({"file": str(relative), "line": line_number})
            for kind, pattern in personal_patterns:
                if pattern.search(line):
                    personal_identifiers.append(
                        {"file": str(relative), "line": line_number, "kind": kind}
                    )

    expected_inputs = {
        "data/raw_v1.csv": "5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1",
        "data/linked_raw_v2.csv": "3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942",
        "scripts/run_data3_analysis.py": "976ccee81d503e6b7238dcb161740bac4c3f81dbbc12dcabd9bef53005dfb0d9",
        "verification/independent_descriptive_check.py": "e0c66a8add51772ecfe32f2c453b754ed713405e11545c9cc5c0def3fd39984b",
        "verification/independent_regression_check.py": "e8d7fa81d6e099400df804c204290c6c572ef14c8d738a6a14e944bcc69c883e",
        "analysis-output/stage4/run_stage4_paired_concentration.py": "87d4724e7f40bf676863da442b244a67af748026206a33a98341e38c1a05c1bb",
    }
    input_hash_checks = {
        relative: manifest_files.get(relative, {}).get("sha256") == expected
        for relative, expected in expected_inputs.items()
    }
    checks = {
        "no_forbidden_binaries": not forbidden_binaries,
        "no_local_absolute_paths": not absolute_local_paths,
        "no_secret_like_tokens": not secret_like_tokens,
        "no_personal_identifiers": not personal_identifiers,
        "frozen_input_and_core_script_hashes_match": all(input_hash_checks.values()),
        "mixed_rights_boundary_documented": (PROJECT / "LICENSES.md").exists()
        and (PROJECT / "data" / "THIRD_PARTY_DATA_NOTICE.md").exists(),
        "source_images_and_pdfs_not_included": not forbidden_binaries,
    }
    overall_pass = all(checks.values())
    now = datetime.now(timezone.utc).isoformat()
    manifest_payload = {
        "schema": "drg-dip-public-release-manifest-v1",
        "package_version": "1.0.0-rc1",
        "generated_at_utc": now,
        "manifest_self_exclusion": [str(item) for item in sorted(GENERATED_RECORDS)],
        "file_count": len(files),
        "total_bytes": sum(path.stat().st_size for path in files),
        "files": manifest_files,
    }
    audit_payload = {
        "schema": "drg-dip-public-release-audit-v1",
        "generated_at_utc": now,
        "overall_pass": overall_pass,
        "checks": checks,
        "input_hash_checks": input_hash_checks,
        "findings": {
            "forbidden_binaries": forbidden_binaries,
            "absolute_local_paths": absolute_local_paths,
            "secret_like_tokens": secret_like_tokens,
            "personal_identifiers": personal_identifiers,
        },
        "rights_boundary": {
            "official_source_binaries_included": False,
            "subscription_full_texts_or_exports_included": False,
            "source_derived_aggregate_csvs_included": [
                "data/raw_v1.csv",
                "data/linked_raw_v2.csv",
            ],
            "third_party_data_relicensed": False,
            "institutional_or_repository_rights_review_advised": True,
        },
        "privacy_scope": "aggregate jurisdiction-level public data only; no human-participant records",
    }
    MANIFEST.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    AUDIT.write_text(
        json.dumps(audit_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {"overall_pass": overall_pass, "files": len(files), "checks": checks},
            ensure_ascii=False,
        )
    )
    if not overall_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
