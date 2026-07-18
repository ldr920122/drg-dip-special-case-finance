# Machine-readable reference results

These files are a frozen comparison snapshot, not inputs to the analysis.

- `tables/`: primary and supplementary result tables;
- `diagnostics/`: correlation, influence, leave-one-out, VIF and model-gate outputs;
- `figure-source-data/`: source data for all main and supplementary figures;
- `stage4/`: paired concentration, rounding and audit report added after review;
- `stage4_5/`: terminology-only final supplementary table/source-data versions;
- top-level JSON files: summary metrics, independent cross-check, publication QA and original reproducibility manifest.

`scripts/verify_reference_results.py` compares regenerated machine-readable results with this snapshot. PDF, PNG and SVG files are excluded from the deposit candidate; the code regenerates them locally. Vector files may differ byte-for-byte across platforms because of metadata and object identifiers, so scientific verification uses their machine-readable source data and the publication QA checks.
