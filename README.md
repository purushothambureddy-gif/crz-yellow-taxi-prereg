# NYC CRZ Yellow Taxi Study — Preregistered Research Repository

- **Study ID:** `CRZ-YELLOW-2025-PREREG-V1` (plan v`1.0.0`)
- **Status:** `LOCKED_PRE_DATA` — zero real NYC TLC trip records acquired or inspected.
- **Research Question:** Did NYC's Congestion Relief Zone (CRZ) toll (effective `2025-01-05`) change corridor-level effective travel speed (`mean log(mph)`) for intra-CBD Yellow Taxi trips relative to intra-non-CBD Yellow Taxi trips, beyond shared day-of-period and prior-year seasonal shocks?

## Repository Structure

```text
pr-1/
├── preregistration/
│   ├── PREREGISTRATION.md         # Locked preregistration protocol (PECO, hypotheses, exclusions, estimators)
│   ├── analysis_plan.json         # Single-source-of-truth machine-readable plan
│   ├── zone_classification.csv    # Deterministic classification of all 265 official TLC zones
│   ├── LOCK_MANIFEST.sha256       # SHA-256 lock manifest over protocol, contracts, locks & pipeline code
│   └── DEVIATIONS.md              # Structured post-lock deviations template (currently empty)
├── contracts/
│   ├── output_contracts.json      # Machine-enforced input/output contract invariants
│   ├── SCHEMA_CONTRACTS.md        # Human-readable contract reference
│   └── synthetic_expected_contracts.json  # Recorded synthetic pipeline contract proof
├── data/
│   ├── raw/                       # Empty post-lock landing zone for real TLC parquet files
│   ├── interim/                   # Empty landing zone for real cleaned trips & attrition logs
│   └── processed/                 # Empty landing zone for real balanced panel outputs
├── fixtures/synthetic/            # Deterministic synthetic CSV fixtures (null, effect, edge cases, corrupt)
├── src/crz_study/                 # Modular, data-blind analysis pipeline (numpy + scipy + stdlib)
├── notebooks/
│   └── 01_data_blind_walkthrough.ipynb  # Data-blind lock & synthetic contract walkthrough
├── reports/
│   ├── synthetic_pipeline_report.md     # Synthetic pipeline verification summary
│   ├── synthetic_run_artifacts/         # Validated artifacts from synthetic runs
│   └── templates/final_report_template.md
├── tests/
│   └── test_pipeline.py           # Complete unittest verification suite
├── environment.lock.json          # Offline-verifiable interpreter & package metadata lockfile
├── requirements.lock.txt          # Exact pinned runtime dependencies with metadata SHA-256 hashes
├── requirements.txt               # Direct runtime dependencies
├── pyproject.toml                 # Package metadata & optional [parquet] extra
└── Makefile                       # Reproducible command targets
```

## Quick Verification Commands (PowerShell)

```powershell
$env:PYTHONPATH = "src"
py -m crz_study.cli check-env       # Verify Python + numpy/scipy lock hashes
py -m crz_study.cli verify-lock     # Verify preregistration/LOCK_MANIFEST.sha256
py -m crz_study.cli run-synthetic   # Regenerate synthetic fixtures, run suite & record contracts
py -m unittest discover -s tests -v # Run full automated verification suite
```

## Expected Proof Artifacts

1. **Preregistration document:** [`preregistration/PREREGISTRATION.md`](preregistration/PREREGISTRATION.md) + [`preregistration/analysis_plan.json`](preregistration/analysis_plan.json) + [`preregistration/LOCK_MANIFEST.sha256`](preregistration/LOCK_MANIFEST.sha256)
2. **Environment lockfile:** [`environment.lock.json`](environment.lock.json) + [`requirements.lock.txt`](requirements.lock.txt)
3. **Output contracts:** [`contracts/output_contracts.json`](contracts/output_contracts.json) + [`contracts/synthetic_expected_contracts.json`](contracts/synthetic_expected_contracts.json)
4. **Synthetic pipeline verification:** [`reports/synthetic_pipeline_report.md`](reports/synthetic_pipeline_report.md) + [`notebooks/01_data_blind_walkthrough.ipynb`](notebooks/01_data_blind_walkthrough.ipynb) + [`tests/test_pipeline.py`](tests/test_pipeline.py)

## Post-Lock Real-Data Execution Protocol

1. Verify `zone_classification.csv` geometrically against the official TLC Taxi Zones shapefile and MTA CRZ polygon (log any edits in `DEVIATIONS.md` before touching trip files).
2. Download monthly Parquet files (`2023-11`–`2024-03` and `2024-11`–`2025-03`) into `data/raw/`.
3. Install optional `pyarrow` (`pip install -e .[parquet]`) in an isolated venv.
4. Run `py -m crz_study.cli run-pipeline --input <path> --output-dir reports/confirmatory_real --mode real` (automatically aborts if `verify-lock` fails!).

> **Note:** Git was not installed in the build environment; integrity locking uses SHA-256 content-addressing in `preregistration/LOCK_MANIFEST.sha256`. Initialize Git and tag `prereg-lock-v1` once Git is available.
