# Synthetic Pipeline Check — Null DGP (True β = 0)

> **SYNTHETIC DATA-BLIND PIPELINE CHECK** — Outputs below are computed strictly from synthetic fixtures. Zero real NYC TLC trip records were accessed or analyzed.

- **Study ID:** `CRZ-YELLOW-2025-PREREG-V1` (plan v`1.0.0`)
- **Input:** `C:/Users/purus/OneDrive/Desktop/pr-1/fixtures/synthetic/raw_null_dgp.csv` (SHA-256: `40729ebd607486fa…`)
- **Plan SHA-256:** `99c0af8c5602a39a…`
- **Zone Map SHA-256:** `1ddf68d096666640…`
- **Seed:** `20250105` | **Contracts Passed:** `True` (203 checks)

## 1. CONSORT Attrition Table

| Step | Rule ID | Rule Name | Input | Excluded | Remaining | % Excluded | % Retained of Raw |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 0 | `RAW` | raw_input_records | 23728 | 0 | 23728 | 0.00% | 100.00% |
| 1 | `E01` | invalid_or_missing_core_fields | 23728 | 0 | 23728 | 0.00% | 100.00% |
| 2 | `E02` | exact_duplicate_record | 23728 | 0 | 23728 | 0.00% | 100.00% |
| 3 | `E03` | outside_observation_windows | 23728 | 0 | 23728 | 0.00% | 100.00% |
| 4 | `E04` | non_standard_ratecode | 23728 | 0 | 23728 | 0.00% | 100.00% |
| 5 | `E05` | store_and_forward_yes | 23728 | 40 | 23688 | 0.17% | 99.83% |
| 6 | `E06` | implausible_duration | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 7 | `E07` | implausible_distance | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 8 | `E08` | implausible_speed | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 9 | `E09` | invalid_fare_or_payment | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 10 | `E10` | excluded_special_zone | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 11 | `E11` | boundary_buffer_zone | 23688 | 0 | 23688 | 0.00% | 99.83% |
| 12 | `E12` | cross_cordon_from_primary | 23688 | 1344 | 22344 | 5.67% | 94.17% |

## 2. Primary Confirmatory Endpoint (`P1`: Mean Log Speed)

- **Estimate (log mph):** `-0.000063` (95% CI: `[-0.002342, +0.002216]`)
- **Percent Speed Change:** `-0.006%` (95% CI: `[-0.234%, +0.222%]`)
- **Implied Speed Shift:** `-0.0007 mph` (from baseline CBD geom. mean `10.861 mph`)
- **Standardized Effect:** `-0.0003 SD`
- **SEs:** CR1 = `0.001125` | CGM 2-way = `0.001134`
- **p-values:** t-CR1 (`df=37`) = `0.9558` | WCR Bootstrap = `0.961` | TOST (`±2%`) = `7.933e-20`
- **MDE (80% power, α=0.05):** `0.003237` log points | **N obs:** `8512` | **Clusters:** `38` zones, `112` dates
- **Pre-Registered Decision:** **`EQUIVALENT_TO_NULL`**

## 3. Secondary Endpoints (`S1–S3`, Holm-Bonferroni FWER ≤ 0.05)

| ID | Outcome | Estimate | SE (CR1) | p (raw) | p (Holm) | Reject (0.05) | Std. Effect (SD) |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: |
| `S1` | `mean_tip_share` | +0.000911 | 0.000714 | 0.2101 | 0.4202 | False | +0.0691 |
| `S2` | `log1p_n_trips` | +0.000000 | 0.000000 | 1 | 1 | False | +0.0000 |
| `S3` | `mean_min_per_mile` | -0.032180 | 0.006906 | 4.019e-05 | 0.0001206 | True | -0.0320 |

## 4. Mechanism Test (`M1`: `CBD × Post × Peak`)

- **Off-peak DiD base (`CBD × Post`):** `-0.000629`
- **Peak incremental DDD (`CBD × Post × Peak`):** `+0.000849` (95% CI: `[-0.004910, +0.006607]`, `p = 0.7669`, `+0.085%`)

## 5. Event Study & Parallel Pre-Trends (`R7`)

- **Pre-trend Joint Wald Test (`k = -6..-2`, ref `k = -1`):** `Wald = 1.7255`, `df = 5`, `p = 0.8821` (`pass = True`)

| Event Week `k` | Estimate | SE (CR1) | 95% CI Low | 95% CI High | p-value |
| ---: | ---: | ---: | ---: | ---: | ---: |
| `-6` | +0.002539 | 0.004166 | -0.005902 | +0.010980 | 0.5459 |
| `-5` | -0.001920 | 0.003488 | -0.008987 | +0.005146 | 0.5852 |
| `-4` | -0.000066 | 0.003768 | -0.007701 | +0.007568 | 0.986 |
| `-3` | +0.000021 | 0.004207 | -0.008503 | +0.008545 | 0.9961 |
| `-2` | +0.000651 | 0.003354 | -0.006145 | +0.007446 | 0.8472 |
| `-1` (ref) | +0.000000 | 0.000000 | +0.000000 | +0.000000 | 1 |
| `0` | -0.003494 | 0.003679 | -0.010948 | +0.003961 | 0.3485 |
| `1` | -0.003168 | 0.003463 | -0.010184 | +0.003848 | 0.3661 |
| `2` | +0.004806 | 0.003476 | -0.002238 | +0.011849 | 0.1751 |
| `3` | -0.003477 | 0.003603 | -0.010777 | +0.003824 | 0.3408 |
| `4` | +0.000499 | 0.003215 | -0.006015 | +0.007013 | 0.8775 |
| `5` | +0.002363 | 0.004367 | -0.006486 | +0.011212 | 0.5917 |
| `6` | -0.000233 | 0.003802 | -0.007935 | +0.007470 | 0.9515 |
| `7` | +0.000458 | 0.003784 | -0.007209 | +0.008126 | 0.9043 |

## 6. Robustness & Falsification Checks (`R1–R8`)

| ID | Check | Status | Estimate | SE (CR1) | p-value | Concordant |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| `R1` | `exclude_federal_holidays` | `OK` | -0.000043 | 0.001184 | 0.9713 | True |
| `R2` | `winsorized_1_99` | `OK` | -0.000034 | 0.001127 | 0.9761 | True |
| `R3` | `strict_donut_outer_borough` | `OK` | -0.000853 | 0.001346 | 0.5318 | True |
| `R4` | `unweighted_cell_twfe` | `OK` | -0.000204 | 0.001275 | 0.8736 | True |
| `R5` | `cross_cordon_spillover` | `OK` | -0.000966 | 0.002216 | 0.6666 | True |
| `R6` | `include_store_and_forward_and_vendor_split` | `OK` | -0.000063 | 0.001125 | 0.9558 | True |
| `R7` | `within_cohort_event_study_pretrend` | `OK` | -0.000485 | 0.001495 | 0.7477 | True |
| `R8` | `temporal_placebo_2023_2024` | `OK` | +0.000935 | 0.001168 | 0.4288 | True |
