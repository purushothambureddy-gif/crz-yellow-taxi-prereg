# Input & Output Schema Contracts

Machine-enforced definitions live in [`output_contracts.json`](./output_contracts.json) and are verified on every run by [`src/crz_study/contracts.py`](../src/crz_study/contracts.py).

## Input Contract (`raw_trip_records`)

- **Required columns:** `VendorID`, `tpep_pickup_datetime`, `tpep_dropoff_datetime`, `trip_distance`, `RatecodeID`, `store_and_fwd_flag`, `PULocationID`, `DOLocationID`, `payment_type`, `fare_amount`, `tip_amount`, `total_amount`.
- **Canonical aliases:** `Airport_fee` → `airport_fee` (plus case-insensitive column matching).
- **Optional columns:** `passenger_count`, `extra`, `mta_tax`, `tolls_amount`, `improvement_surcharge`, `congestion_surcharge`, `airport_fee`, `cbd_congestion_fee`.
- **Fail-fast rule:** If any required column is missing or the file has 0 data rows, ingestion aborts immediately with `SchemaValidationError` (non-zero exit code) before creating processed or report outputs.

## Output Contracts

| Artifact | Format | Key Structural & Numerical Invariants |
| :--- | :--- | :--- |
| `attrition_table.csv` | CSV | Exact rule order `RAW, E01..E12`; monotonic `n_remaining`; exact conservation `n_input == n_excluded + n_remaining` and `raw == retained + sum(excluded)`. |
| `panel_processed.csv` | CSV | Unique key `(cohort, PULocationID, local_date, mta_period)`; `0 <= n_card_trips <= n_trips`; speed outcomes null iff `n_trips == 0`; tip share null iff `n_card_trips == 0`; zero `BOUNDARY_BUFFER` or `EXCLUDED_SPECIAL` zones. |
| `primary_results.json` | JSON | Endpoint `P1`; finite stats; `ci_low <= estimate <= ci_high`; `df == n_clusters_zone - 1`; `p_value`, `p_wild_bootstrap`, `tost_p_value ∈ [0, 1]`; `tost_p_value == max(tost_p_lower, tost_p_upper)`; `fwl_max_residual < 1e-10`; valid `decision` enum. |
| `secondary_results.json` | JSON | Exact endpoints `{S1, S2, S3}`; Holm-Bonferroni monotonicity `p_holm >= p_value` and `p_holm ∈ [0, 1]`. |
| `mechanism_results.json` | JSON | Endpoint `M1` (`CBD × Post × Peak`); valid CI ordering and p-value bounds. |
| `event_study.json` | JSON | Reference week `k = -1` fixed at `estimate = 0.0`, `se_cr1 = 0.0`; non-negative joint Wald pre-trend statistic; `pre_trend_p_value ∈ [0, 1]`. |
| `robustness_results.json` | JSON | All 8 checks `R1..R8` present; status in `{"OK", "SKIPPED_NO_DATA"}`; concordance boolean recorded for `OK` checks. |
| `manifest.json` | JSON | Provenance SHA-256 digests (`input`, `analysis_plan.json`, `zone_classification.csv`), runtime versions, seed, `data_mode ∈ {"synthetic", "real"}`, `contract_validation_passed == true`. |
| `analysis_report.md` | Markdown | Rendered summary containing study ID, blindness/data-mode banner, attrition flow table, primary/secondary/mechanism/event-study/robustness results, and contract verification status. |

Recorded synthetic fixture verification results are stored in [`synthetic_expected_contracts.json`](./synthetic_expected_contracts.json) after running `python -m crz_study.cli run-synthetic`.
