# Origin and freeze manifest

This release candidate was assembled from the frozen Stage 4.5 project on 19 July 2026. Files were copied byte-for-byte unless explicitly described as release-specific documentation or orchestration.

## Frozen scientific inputs and code

| Repository file | Origin role | SHA-256 |
|---|---|---|
| `data/raw_v1.csv` | 32-unit NHSA double-transcribed input | `5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1` |
| `data/linked_raw_v2.csv` | 31-province NHSA–NBS linked input | `3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942` |
| `scripts/run_data3_analysis.py` | frozen primary analysis | `976ccee81d503e6b7238dcb161740bac4c3f81dbbc12dcabd9bef53005dfb0d9` |
| `verification/independent_descriptive_check.py` | independently authored descriptive check | `e0c66a8add51772ecfe32f2c453b754ed713405e11545c9cc5c0def3fd39984b` |
| `verification/independent_regression_check.py` | independently authored regression check | `e8d7fa81d6e099400df804c204290c6c572ef14c8d738a6a14e944bcc69c883e` |
| `analysis-output/stage4/run_stage4_paired_concentration.py` | post-review paired concentration/rounding analysis | `87d4724e7f40bf676863da442b244a67af748026206a33a98341e38c1a05c1bb` |
| `statistical_analysis_plan.md` | SAP v1.0, frozen before results | `cde53ee4852e6423fce441ab3be7655c35d912ea2c06d2b05237c809a5e69e67` |
| `sap_amendment_1_multisource.md` | dated pre-result amendment | `c6558d3f0c096669084a96a83b873fe97cb8f83cf957de350034465799b32953` |
| `table_figure_amendment_1_multisource.md` | dated pre-result table/figure amendment | `435cca9b384b5aa5d70089e0adee4a752a4f37edd236457e58b2a9450a7141f5` |

## Release-specific files

`README.md`, the licence notices, `CITATION.cff`, the data dictionary, `scripts/run_reproduction.py`, `scripts/build_final_assets.py`, `scripts/verify_reference_results.py`, and `scripts/audit_release.py` were created for public packaging. They do not alter the frozen inputs or main-analysis code.

## Deliberately excluded source objects

The source images, PDFs and HTML snapshots listed in `provenance/source_urls.csv` were used for transcription/provenance but are not included. Their stored hashes allow the provenance record to identify the exact locally reviewed copies without redistributing them.

## Machine-generated release manifest

Run `python scripts/audit_release.py`. It writes `provenance/release_manifest.json` and `provenance/release_audit.json`, covering every intended deposit file except the two self-referential generated records.
