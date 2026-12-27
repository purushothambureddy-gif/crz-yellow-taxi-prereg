# Data-Blind Synthetic Pipeline Verification Report

> **NO REAL DATA ACCESSED.** All results below come exclusively from deterministic synthetic fixtures seeded with `20250105`.

- **Study ID:** `CRZ-YELLOW-2025-PREREG-V1` | **Plan v`1.0.0`**
- **Plan SHA-256:** `99c0af8c5602a39a69070b4c01e459d4394bfee7a114272b7a4a59f51d5b0576`
- **Zone Map SHA-256:** `1ddf68d096666640b98b9948d1db3f0c57b92c28c9da7f68b43bae4802d238dc`

## Fixture Suite Summary

| Fixture | Purpose | Outcome / Proof | Contracts |
| :--- | :--- | :--- | :--- |
| `raw_null_dgp.csv` | Null DGP (true `β = 0`) | `β̂ = -0.00006` (`-0.01%`), `p = 0.9558`, TOST `p = 7.933e-20`, Decision: **`EQUIVALENT_TO_NULL`** | PASS (203 checks) |
| `raw_effect_dgp.csv` | Known-Effect DGP (`+6.5%` peak, `+1.5%` off-peak) | `β̂ = +0.04659` (`+4.77%`), `p = 4.141e-29`, `M1 = +0.04960`, Decision: **`SUBSTANTIVE_EFFECT`** | PASS (203 checks) |
| `raw_edge_cases.csv` | Every rule `E01..E12` + `E13_S1` | `15` raw → `3` retained, `1` row excluded per rule `E01..E12`, `E13_S1 = 1` | PASS (exact conservation) |
| `raw_corrupt_schema.csv` | Missing `trip_distance` | Fail-fast `SchemaValidationError`: `True` | PASS |

Detailed per-fixture reports:
- [Null DGP Analysis Report](./synthetic_run_artifacts/null_dgp/analysis_report.md)
- [Known-Effect DGP Analysis Report](./synthetic_run_artifacts/effect_dgp/analysis_report.md)
- [Edge-Case Attrition Table](./synthetic_run_artifacts/edge_cases/attrition_table.csv)
- [Expected Output Contracts JSON](../contracts/synthetic_expected_contracts.json)

---

## Detailed Effect DGP Output Snapshot

# Synthetic Pipeline Check — Known-Effect DGP (+6.5% Peak / +1.5% Off-Peak)

> **SYNTHETIC DATA-BLIND PIPELINE CHECK** — Outputs below are computed strictly from synthetic fixtures. Zero real NYC TLC trip records were accessed or analyzed.

- **Study ID:** `CRZ-YELLOW-2025-PREREG-V1` (plan v`1.0.0`)
- **Input:** `C:/Users/purus/OneDrive/Desktop/pr-1/fixtures/synthetic/raw_effect_dgp.csv` (SHA-256: `c4af9e4a91cc7c3c…`)
- **Plan SHA-256:** `99c0af8c5602a39a…`
- **Zone Map SHA-256:** `1ddf68d096666640…`
- **Seed:** `20250105` | **Contracts Passed:** `True` (203 checks)

## 1. CONSORT Attrition Table

| Step | Rule ID | Rule Name | Input | Excluded | Remaining | % Excluded | % Retained of Raw |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 0 | `RAW` | raw_input_records | 23048 | 0 | 23048 | 0.00% | 100.00% |
| 1 | `E01` | invalid_or_missing_core_fields | 23048 | 0 | 23048 | 0.00% | 100.00% |
| 2 | `E02` | exact_duplicate_record | 23048 | 0 | 23048 | 0.00% | 100.00% |
| 3 | `E03` | outside_observation_windows | 23048 | 0 | 23048 | 0.00% | 100.00% |
| 4 | `E04` | non_standard_ratecode | 23048 | 0 | 23048 | 0.00% | 100.00% |
| 5 | `E05` | store_and_forward_yes | 23048 | 40 | 23008 | 0.17% | 99.83% |
| 6 | `E06` | implausible_duration | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 7 | `E07` | implausible_distance | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 8 | `E08` | implausible_speed | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 9 | `E09` | invalid_fare_or_payment | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 10 | `E10` | excluded_special_zone | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 11 | `E11` | boundary_buffer_zone | 23008 | 0 | 23008 | 0.00% | 99.83% |
| 12 | `E12` | cross_cordon_from_primary | 23008 | 1344 | 21664 | 5.84% | 94.00% |

## 2. Primary Confirmatory Endpoint (`P1`: Mean Log Speed)

- **Estimate (log mph):** `+0.046587` (95% CI: `[+0.043738, +0.049436]`)
- **Percent Speed Change:** `+4.769%` (95% CI: `[+4.471%, +5.068%]`)
- **Implied Speed Shift:** `+0.5073 mph` (from baseline CBD geom. mean `10.637 mph`)
- **Standardized Effect:** `+0.2311 SD`
- **SEs:** CR1 = `0.001406` | CGM 2-way = `0.001389`
- **p-values:** t-CR1 (`df=37`) = `4.141e-29` | WCR Bootstrap = `0.001` | TOST (`±2%`) = `1`
- **MDE (80% power, α=0.05):** `0.004046` log points | **N obs:** `8192` | **Clusters:** `38` zones, `112` dates
- **Pre-Registered Decision:** **`SUBSTANTIVE_EFFECT`**

## 3. Secondary Endpoints (`S1–S3`, Holm-Bonferroni FWER ≤ 0.05)

| ID | Outcome | Estimate | SE (CR1) | p (raw) | p (Holm) | Reject (0.05) | Std. Effect (SD) |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: |
| `S1` | `mean_tip_share` | -0.015441 | 0.000557 | 2.421e-26 | 4.842e-26 | True | -1.2117 |
| `S2` | `log1p_n_trips` | -0.182428 | 0.005974 | 7.659e-28 | 2.298e-27 | True | -0.8998 |
| `S3` | `mean_min_per_mile` | -0.282984 | 0.011848 | 4.409e-24 | 4.409e-24 | True | -0.2577 |

## 4. Mechanism Test (`M1`: `CBD × Post × Peak`)

- **Off-peak DiD base (`CBD × Post`):** `+0.012823`
- **Peak incremental DDD (`CBD × Post × Peak`):** `+0.049603` (95% CI: `[+0.041977, +0.057229]`, `p = 1.507e-15`, `+5.085%`)

## 5. Event Study & Parallel Pre-Trends (`R7`)

- **Pre-trend Joint Wald Test (`k = -6..-2`, ref `k = -1`):** `Wald = 3.7542`, `df = 5`, `p = 0.5908` (`pass = True`)

| Event Week `k` | Estimate | SE (CR1) | 95% CI Low | 95% CI High | p-value |
| ---: | ---: | ---: | ---: | ---: | ---: |
| `-6` | -0.000511 | 0.003675 | -0.007958 | +0.006936 | 0.8902 |
| `-5` | -0.003154 | 0.003562 | -0.010372 | +0.004064 | 0.3816 |
| `-4` | -0.001429 | 0.003609 | -0.008741 | +0.005883 | 0.6944 |
| `-3` | -0.002781 | 0.003711 | -0.010300 | +0.004737 | 0.4583 |
| `-2` | +0.003759 | 0.004552 | -0.005464 | +0.012982 | 0.4142 |
| `-1` (ref) | +0.000000 | 0.000000 | +0.000000 | +0.000000 | 1 |
| `0` | +0.039986 | 0.003560 | +0.032772 | +0.047200 | 1.767e-13 |
| `1` | +0.046454 | 0.004585 | +0.037165 | +0.055744 | 3.201e-12 |
| `2` | +0.049916 | 0.004397 | +0.041007 | +0.058825 | 1.295e-13 |
| `3` | +0.046363 | 0.004177 | +0.037898 | +0.054827 | 2.486e-13 |
| `4` | +0.048884 | 0.004134 | +0.040509 | +0.057260 | 3.923e-14 |
| `5` | +0.042667 | 0.004263 | +0.034029 | +0.051306 | 4.487e-12 |
| `6` | +0.045265 | 0.004504 | +0.036139 | +0.054392 | 4.006e-12 |
| `7` | +0.043137 | 0.003706 | +0.035628 | +0.050647 | 6.264e-14 |

## 6. Robustness & Falsification Checks (`R1–R8`)

| ID | Check | Status | Estimate | SE (CR1) | p-value | Concordant |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| `R1` | `exclude_federal_holidays` | `OK` | +0.046812 | 0.001405 | 3.406e-29 | True |
| `R2` | `winsorized_1_99` | `OK` | +0.044882 | 0.001370 | 6.209e-29 | True |
| `R3` | `strict_donut_outer_borough` | `OK` | +0.047490 | 0.001596 | 1.3e-21 | True |
| `R4` | `unweighted_cell_twfe` | `OK` | +0.039113 | 0.001648 | 5.51e-24 | True |
| `R5` | `cross_cordon_spillover` | `OK` | +0.019404 | 0.003818 | 3.011e-05 | True |
| `R6` | `include_store_and_forward_and_vendor_split` | `OK` | +0.046587 | 0.001406 | 4.141e-29 | True |
| `R7` | `within_cohort_event_study_pretrend` | `OK` | +0.046026 | 0.001686 | 4.05e-26 | True |
| `R8` | `temporal_placebo_2023_2024` | `OK` | +0.001496 | 0.001257 | 0.2415 | True |
