# DRG/DIP special-case review: reproducibility package

Version: `1.0.0`

Reserved archival DOI: `10.5281/zenodo.21435053`

Archive-build status (2026-07-19): the DOI had been reserved in Zenodo record
`21435053`, but the deposit was still a draft. Do not treat the DOI as publicly
resolvable without checking the current Zenodo record.

Code repository: <https://github.com/ldr920122/drg-dip-special-case-finance>

This package reproduces the nationwide ecological analysis reported in:

> *Provincial variation and geographic concentration of additional settlements under China’s DRG/DIP special-case review: a nationwide ecological study of 2025 administrative data*

The descriptive set contains 31 provinces, autonomous regions and municipalities plus the Xinjiang Production and Construction Corps (32 units). The contextualized analysis links the 31 provinces to lagged 2024 National Bureau of Statistics baselines. All records are public, aggregate, jurisdiction-level data; the package contains no patient-level or human-participant data.

## What is included

- two frozen, source-derived aggregate CSV inputs required for exact reproduction;
- the prespecified statistical analysis plan and its dated amendment;
- the main analysis and independent descriptive/regression verification code;
- the post-review paired concentration and rounding analysis;
- machine-readable reference results for byte-level comparison;
- provenance, source URLs, input hashes and a release-audit script.

## What is deliberately excluded

- official source images, web-page snapshots and indicator PDFs;
- CNKI, Wanfang, VIP, SinoMed or other subscription full texts and exports;
- browser sessions, cookies, credentials, institutional-access material and local absolute paths;
- patient-, case-, hospital- or employee-level records;
- manuscript administration, ethics correspondence and private author records.

The official source files are linked and fingerprinted in `provenance/source_urls.csv`; they are not mirrored here.

## Reproduce the analysis

The frozen environment used Python 3.12.13. Python 3.12 is required for the strict reference check.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r environment/requirements-lock.txt
.venv/bin/python scripts/run_reproduction.py --clean
```

On Windows, replace `.venv/bin/python` with `.venv\\Scripts\\python.exe`.

The runner performs, in order:

1. the frozen main analysis;
2. an independently implemented descriptive check;
3. an independently implemented regression check;
4. comparison of the independent and primary results;
5. publication-output QA;
6. the post-review paired concentration and rounding analysis;
7. the final terminology-only supplementary-asset build;
8. byte-level comparison with the bundled machine-readable reference results.

The expected scientific checks are 126/126 independent numeric comparisons and 56/56 publication-output QA checks. The prespecified macro-regression stability gate is expected to fail; this is a reproduced negative result, not a software failure.

Generated files are written under `analysis-output/` and `verification/`. They are ignored by Git except for the versioned Stage 4 script.

## Frozen inputs

| File | Rows | SHA-256 |
|---|---:|---|
| `data/raw_v1.csv` | 32 | `5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1` |
| `data/linked_raw_v2.csv` | 31 | `3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942` |

Do not edit either input in place. A changed hash intentionally stops the primary analysis.

## Interpretation boundary

The central amount ratio is additional settlement divided by medical-insurance fund expenditure for approved cases. The official release does not state whether the denominator includes the additional settlement. The ratio therefore must not be described as cost recovery, payment adequacy, financial protection, hospital profit/loss or a causal policy effect.

The 2025 provincial table is an interim administrative snapshot through 8 May 2026. The 2024 contextual variables are lagged baselines. Province-level results cannot be interpreted as patient- or hospital-level associations.

## Data rights and licences

The two input CSVs are faithful, project-prepared transcriptions/linkages of factual values published by the National Healthcare Security Administration and National Bureau of Statistics of China. The original institutions remain the authoritative sources. The authors do not claim ownership of, and do not grant a licence over, third-party source content. See `data/THIRD_PARTY_DATA_NOTICE.md` before redistribution.

Project-authored code is offered under the MIT License. Project-authored documentation created for this release is offered under CC BY 4.0. These licences do not extend to third-party data or source content. The exact boundaries are defined in `LICENSES.md`.

## Citation

After the Zenodo record is published and independently verified, use
`CITATION.cff` and cite the version-specific DOI
`10.5281/zenodo.21435053`. Before publication, cite the GitHub repository and
state that the archival DOI is reserved rather than public.

## Contact and release status

Authors: Yiming Xie and Dongrui Liu, The Affiliated Taizhou People's Hospital of Nanjing Medical University.

This folder is the technically audited source tree for intended public release
`1.0.0`. At archive build time, Zenodo record `21435053` and DOI
`10.5281/zenodo.21435053` were reserved but not yet published. The
deposited-file SHA-256, DOI resolution and post-publication reproduction must
be recorded outside the archive in the manuscript project's release audit
trail before the package is described as archived or publicly available.
