# `data/raw/` — Immutable Post-Lock Raw Data Landing Zone

**Status:** Intentionally empty prior to unblinding.

Real NYC TLC Yellow Taxi monthly Parquet files (`yellow_tripdata_YYYY-MM.parquet`) belong here **only after**:
1. `verify-lock` confirms `preregistration/LOCK_MANIFEST.sha256` passes.
2. Pre-unblinding static shapefile check verifies `preregistration/zone_classification.csv` against the official MTA CRZ polygon.
3. All synthetic pipeline tests pass.

Raw files are read-only once downloaded; record each file's SHA-256 digest before running `run-pipeline --mode real`.
