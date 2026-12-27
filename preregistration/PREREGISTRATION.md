# Preregistration: Impact of the NYC Congestion Relief Zone Toll on Yellow Taxi Travel Speed

- **Study ID:** `CRZ-YELLOW-2025-PREREG-V1`
- **Version:** `1.0.0`
- **Lock Timestamp (UTC):** `2026-12-27T13:53:00Z`
- **Status:** `LOCKED_PRE_DATA` (no real trip outcome data acquired or inspected)
- **Machine-Readable Companion:** [`analysis_plan.json`](./analysis_plan.json)
- **Integrity Manifest:** [`LOCK_MANIFEST.sha256`](./LOCK_MANIFEST.sha256)
- **Zone Assignment Table:** [`zone_classification.csv`](./zone_classification.csv)
- **Deviations Log:** [`DEVIATIONS.md`](./DEVIATIONS.md)

---

## 1. Blinding & Non-Inspection Declaration

No NYC TLC Yellow Taxi trip record files (`yellow_tripdata_*.parquet`) have been downloaded, opened, queried, summarized, or plotted prior to locking this document. All design decisions, zone lists, exclusion thresholds, transformations, estimators, and decision rules were specified strictly from:

1. Public NYC TLC Yellow Taxi schema documentation (`data_dictionary_trip_records_yellow`).
2. The static official TLC Taxi Zone lookup table (`taxi_zone_lookup.csv`, normalized UTF-8 LF SHA-256: `5e8f5ff10175d75f468c6fbdf0f68ca93e77ecd48942718d5403f8b7232e90b0`).
3. Public MTA Congestion Relief Zone policy rules (effective `2025-01-05 00:00:00 America/New_York`, yellow taxi fee `\$0.75`, FHV fee `\$1.50`, private passenger vehicle E-ZPass toll `\$9.00` peak / `\$2.25` overnight).

> **Mandatory Pre-Unblinding Gate:** Before ingesting real trip files, a static geometric check must verify [`zone_classification.csv`](./zone_classification.csv) against the official TLC Taxi Zones shapefile and MTA CRZ boundary GeoJSON. Any boundary reclassification must be recorded in [`DEVIATIONS.md`](./DEVIATIONS.md) *prior* to touching trip records, and a new manifest hash generated.

---

## 2. Research Question & Policy Context

**Falsifiable Research Question:**
> Did the launch of New York City's Central Business District Congestion Relief Zone (CRZ) toll on January 5, 2025 alter **corridor-level effective travel speed** (`mean log(mph)`) for **intra-CBD Yellow Taxi trips** relative to **intra-non-CBD (non-boundary, non-airport) Yellow Taxi trips**, net of zone-by-period fixed effects, date-by-period shared shocks, and prior-year seasonal patterns?

Because private passenger vehicles face a `\$9.00` E-ZPass toll during MTA peak hours and only `\$2.25` overnight (a 75% discount), whereas yellow taxis pay a flat `\$0.75` passenger fee across all hours, the policy also produces a sharp **mechanism prediction**: any genuine private-vehicle congestion relief should be stronger during MTA peak hours than overnight (`CBD × Post × Peak > 0`).

---

## 3. PECO Framework (Population, Exposure, Comparator, Outcome, Window)

| Component | Locked Definition |
| :--- | :--- |
| **Population** | Valid, metered, standard-rate (`RatecodeID == 1`) NYC Yellow Taxi trips recorded by TLC TPEP (`VendorID ∈ {1, 2, 6, 7}`), excluding airports, islands, unknown/outside-NYC zones, and 60th-Street boundary buffer zones. Aggregated to a zone-date-period panel keyed by `(PULocationID, local_date, mta_period)` where `mta_period ∈ {PEAK, OFFPEAK}`. |
| **Exposure / Intervention** | Time-invariant intent-to-treat (ITT) assignment `treated_corridor = 1` for **intra-CBD** trips (`PULocationID ∈ CBD_CORE` **and** `DOLocationID ∈ CBD_CORE`, 38 Manhattan zones south of/including 60th St), interacted with `post = 1` (`local_date >= 2025-01-05`). **Never conditioned on the post-treatment `cbd_congestion_fee` field**, preventing mechanical selection bias. |
| **Comparator** | **Intra-non-CBD** trips (`PULocationID ∈ NON_CBD_CONTROL` **and** `DOLocationID ∈ NON_CBD_CONTROL`, 209 zones: 19 Upper Manhattan + 190 outer-borough non-airport, non-island zones). Cross-cordon trips are excluded from the primary sharp contrast and analyzed separately in `R5`. |
| **Primary Outcome (P1)** | `mean_log_speed`: trip-count-weighted cell mean of $\ln(\text{trip\_distance} / (\text{duration\_min} / 60))$, measured in log mph. Zero-trip cells are excluded from speed regressions (never zero-imputed). |
| **Secondary Outcomes (S1–S3)** | `S1`: Mean credit-card tip share (`tip_amount / fare_amount`, `payment_type == 1` only, `0 <= tip_share <= 1`). `S2`: Log cell trip volume `log(n_trips + 1)` on the balanced panel including zero-trip cells. `S3`: Mean congestion pace (`duration_min / trip_distance`, minutes per mile). |
| **Mechanism Outcome (M1)** | Triple-difference `CBD × Post × Peak` on `mean_log_speed`, contrasting MTA peak hours (Weekdays 05:00–20:59; Weekends 09:00–20:59) against overnight off-peak hours (all other hours). |
| **Primary Observation Window** | **Year-over-Year Matched DiD (16 Sun–Sat weeks, avoids Dec–Jan holiday confounding):** Pre-year baseline `2024-01-07` to `2024-03-02` (8 weeks) vs. Post-policy `2025-01-05` to `2025-03-01` (8 weeks), all in `America/New_York` (EST; avoids DST transitions). |
| **Secondary / Diagnostic Windows** | **Event Study (2024–2025 cohort):** Pre `2024-11-10` to `2024-12-21` (`k = -6..-1`), holiday washout excluded `2024-12-22` to `2025-01-04`, Post `2025-01-05` to `2025-03-01` (`k = 0..7`). **Temporal Placebo (2023–2024 cohort, fake cutoff `2024-01-07`):** Pre `2023-11-12` to `2023-12-23`, washout `2023-12-24` to `2024-01-06`, Post `2024-01-07` to `2024-03-02`. |

---

## 4. Hypotheses, SESOI, and Falsification Decision Matrix

### Primary Confirmatory Hypothesis (`P1`, two-sided, $\alpha = 0.05$)
- **$H_{0,P1}$:** $\beta_{\text{DiD}} = 0$ (no differential change in mean log effective speed between intra-CBD and intra-non-CBD trips).
- **$H_{1,P1}$:** $\beta_{\text{DiD}} \neq 0$ (tested two-sided to detect both congestion relief $\beta > 0$ and perverse/rebound slowdown $\beta < 0$).
- **Smallest Effect Size of Interest (SESOI):** $\pm 2.0\%$ geometric mean travel speed, i.e. $\Delta_{\text{SESOI}} = \ln(1.02) \approx 0.01980$ log points. (On a ~10 mph baseline corridor, 2% represents ~0.2 mph, or ~12 seconds saved per 10-minute trip—the smallest change considered operationally meaningful relative to day-to-day traffic noise.)

### Four-Cell Pre-Committed Interpretation Matrix

| Two-Sided Test ($p < 0.05$) | CI / Equivalence Test vs. `±SESOI` | Decision Label | Interpretation |
| :--- | :--- | :--- | :--- |
| Rejects $H_0$ | Entire 95% CI outside $[-\Delta_{\text{SESOI}}, +\Delta_{\text{SESOI}}]$ | `SUBSTANTIVE_EFFECT` | Statistically reliable and practically meaningful effect (positive or negative per sign of $\hat{\beta}$). |
| Rejects $H_0$ | 95% CI overlaps $[-\Delta_{\text{SESOI}}, +\Delta_{\text{SESOI}}]$ | `STATISTICALLY_NONZERO_AMBIGUOUS` | Nonzero effect detected, but magnitude relative to the 2% practical threshold is uncertain. |
| Fails to reject $H_0$ | TOST rejects $|\beta| \ge \Delta_{\text{SESOI}}$ ($p_{\text{TOST}} < 0.05$) | `EQUIVALENT_TO_NULL` | Falsifies a ≥2% speed effect in either direction. |
| Fails to reject $H_0$ | TOST fails to reject ($p_{\text{TOST}} \ge 0.05$) | `INCONCLUSIVE` | Insufficient precision to distinguish a null from a ≥2% effect. |

### Secondary Family (`S1–S3`, Holm-Bonferroni FWER $\le 0.05$)
- **$H_{0,S1}$:** $\beta_{S1} = 0$ (no change in credit-card tip share; tests fee crowd-out vs. neutrality).
- **$H_{0,S2}$:** $\beta_{S2} = 0$ (no change in `log(n_trips + 1)` volume; tests yellow-taxi demand shift).
- **$H_{0,S3}$:** $\beta_{S3} = 0$ (no change in minutes per mile congestion pace).

### Mechanism Test (`M1`)
- **$H_{0,M1}$:** $\gamma_{\text{DDD}} = 0$ on `CBD × Post × Peak` for `mean_log_speed`. Theoretical expectation under private-vehicle toll deterrence: $\gamma_{\text{DDD}} > 0$.

---

## 5. Geographic Zone Partition (All 265 Official TLC Zones)

Full mapping is locked in [`zone_classification.csv`](./zone_classification.csv):

- **`CBD_CORE` (38 zones):** `4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125, 137, 144, 148, 158, 161, 162, 163, 164, 170, 186, 209, 211, 224, 229, 230, 231, 232, 233, 234, 246, 249, 261`.
  - Five northernmost zones closest to 59th–60th St (`48, 50, 162, 163, 229`) are flagged `donut_adjacent=true` and removed in `R3`.
- **`BOUNDARY_BUFFER` (7 zones, excluded primary):** `43` (Central Park), `140` (Lenox Hill East), `141` (Lenox Hill West), `142` (Lincoln Square East), `143` (Lincoln Square West), `237` (Upper East Side South), `239` (Upper West Side South).
- **`EXCLUDED_SPECIAL` (11 zones, excluded everywhere):** Airports/EWR (`1, 132, 138`), islands (`103, 104, 105, 194, 199, 202`), unknown/outside NYC (`264, 265`).
- **`NON_CBD_CONTROL` (209 zones):** 19 Upper Manhattan zones north of the buffer (`24, 41, 42, 74, 75, 116, 120, 127, 128, 151, 152, 153, 166, 236, 238, 243, 244, 262, 263`) plus 190 outer-borough zones (Bronx: 42, Brooklyn: 61, Queens: 67, Staten Island: 20). `R3` drops the 19 Upper Manhattan zones to test strictly outer-borough controls.

Total accounted: `38 + 7 + 11 + 209 = 265` zones.

---

## 6. Sequential Exclusion Rules (CONSORT Attrition Accounting)

Rules execute in fixed sequential order `E01` → `E12` so every dropped row is assigned to **exactly one primary exclusion reason** and conservation holds strictly (`n_raw == n_retained_primary + sum(n_excluded_E01..E12)`):

| Rule ID | Name | Condition to **Exclude** | Rationale |
| :--- | :--- | :--- | :--- |
| `E01` | `invalid_or_missing_core_fields` | Missing/non-numeric required field or unparseable timestamp | Structural record integrity |
| `E02` | `exact_duplicate_record` | Duplicate composite hash `(VendorID, pickup, dropoff, PU, DO, distance, fare, total)` | Removes vendor re-transmission duplicates |
| `E03` | `outside_observation_windows` | Local pickup date outside primary/event-study/placebo windows (incl. holiday washouts) | Enforces locked calendar windows |
| `E04` | `non_standard_ratecode` | `RatecodeID != 1` | Removes flat-rate airport, negotiated, group, and unknown `99` fares |
| `E05` | `store_and_forward_yes` | `store_and_fwd_flag == 'Y'` | Removes disconnected buffered records (checked in `R6`) |
| `E06` | `implausible_duration` | `duration_min < 1.0` or `duration_min > 180.0` | Removes meter-click aborts and overnight stale meters |
| `E07` | `implausible_distance` | `trip_distance < 0.1` or `trip_distance > 50.0` miles | Removes GPS zero-distance / erroneous odometer spikes |
| `E08` | `implausible_speed` | `speed_mph < 0.5` or `speed_mph > 80.0` mph | Removes physically implausible telemetry artifacts |
| `E09` | `invalid_fare_or_payment` | `fare_amount <= 0` or `total_amount <= 0` or `payment_type ∈ {3, 4, 5, 6}` | Removes voided, disputed, no-charge, unknown-payment trips |
| `E10` | `excluded_special_zone` | `PULocationID` or `DOLocationID ∈ EXCLUDED_SPECIAL` | Removes airports, EWR, islands, unknown/outside NYC |
| `E11` | `boundary_buffer_zone` | `PULocationID` or `DOLocationID ∈ BOUNDARY_BUFFER` | Prevents contamination along the 60th St cordon |
| `E12` | `cross_cordon_from_primary` | Exactly one endpoint in `CBD_CORE` and one in `NON_CBD_CONTROL` | Isolates sharp primary contrast (routed to `R5` spillover check) |

**Secondary-only filter (`E13_S1`):** For `S1` (tip share), keep `payment_type == 1` (credit card) with `0.0 <= tip_amount / fare_amount <= 1.0`, because cash tips (`payment_type == 2`) are unrecorded by TLC.

---

## 7. Variable Transformations & Panel Construction

1. **Column Normalization:** Case-insensitive canonicalization (e.g., `Airport_fee` → `airport_fee`).
2. **Local Timezone Assignment:** TLC naive timestamps are interpreted as `America/New_York` wall-clock time; `local_date = pickup.date()`, `local_hour = pickup.hour`, `local_weekday = pickup.weekday()` (`0=Mon .. 6=Sun`).
3. **MTA Period Classification:** `PEAK` if `(weekday <= 4 and 5 <= hour < 21)` or `(weekday >= 5 and 9 <= hour < 21)`; otherwise `OFFPEAK`.
4. **Trip-Level Metrics:**
   - `duration_min = (dropoff - pickup).total_seconds() / 60.0`
   - `speed_mph = trip_distance / (duration_min / 60.0)`
   - `log_speed = ln(speed_mph)` (natural log; no winsorization in primary)
   - `min_per_mile = duration_min / trip_distance`
   - `tip_share = tip_amount / fare_amount` (evaluated on `payment_type == 1`)
5. **Holiday Flag:** Binary `is_holiday` for federal holidays inside windows (`2023-11-23`, `2024-01-15`, `2024-02-19`, `2024-11-28`, `2025-01-20`, `2025-02-17`). Retained in primary; dropped in `R1`.
6. **Cell Aggregation:** Keyed by `(PULocationID, local_date, mta_period)`. Volume panel (`S2`) is balanced across all eligible zone × date × period cells with `n_trips = 0` where empty. Outcome panels (`P1, S1, S3`) exclude zero-trip (or zero-card-trip) cells.
7. **Minimum Support Rule:** Eligible zones must have at least `20` active days in both pre and post periods in real-data runs (`10` in shorter synthetic fixture runs). Zones failing support are logged in attrition and manifest metadata.

---

## 8. Statistical Estimators, Inference & Effect Sizes

### Primary Model: Weighted Two-Way Fixed Effects (TWFE) DiD
$$y_{z,t} = \alpha_{z,p(t)} + \lambda_{d(t),p(t)} + \beta \cdot (\text{CBD}_z \times \text{Post}_{d(t)}) + \varepsilon_{z,t}$$
where $z$ indexes `PULocationID`, $d(t)$ indexes `local_date`, $p(t) \in \{\text{PEAK}, \text{OFFPEAK}\}$, and weights are $w_{z,t} = n_{\text{trips}, z, t}$ (or $n_{\text{card\_trips}}$ for `S1`, `1` for `S2` and `R4`).

Estimation uses exact **weighted Frisch-Waugh-Lovell (FWL)** alternating projections converged to tolerance `1e-12` (max `1000` iterations). Degrees of freedom absorbed by fixed effects are computed accounting for connected components.

### Inference & Standard Errors
- **Primary:** One-way **CR1** cluster-robust variance clustered by `PULocationID`, $t$-distribution with `df = G - 1`.
- **Sensitivity SEs (reported alongside primary):**
  1. Two-way **Cameron-Gelbach-Miller (CGM)** SE clustered by `(PULocationID, local_date)`.
  2. **Wild Cluster Restricted (WCR) Bootstrap** (Rademacher weights $\{-1, +1\}$, `B = 999`, fixed seed `20250105`, imposing $H_0: \beta = 0$).
- **Equivalence Testing:** Two One-Sided Tests (**TOST**) against $[-\ln(1.02), +\ln(1.02)]$; $p_{\text{TOST}} = \max(p_{\text{lower}}, p_{\text{upper}})$.
- **Post-Hoc Precision (MDE):** Two-sided 80% power Minimum Detectable Effect:
  $$\text{MDE}_{80} = (t_{0.975,\, df} + t_{0.80,\, df}) \cdot \text{SE}_{\text{CR1}}$$
- **Multiple Testing:** `P1` is evaluated at unadjusted $\alpha = 0.05$ (single confirmatory endpoint). `S1–S3` use **Holm-Bonferroni** step-down adjustment controlling FWER $\le 0.05$.

### Reported Effect Sizes
- **`P1`:** Raw log-point $\hat{\beta}$ (95% CI), percent change $(\exp(\hat{\beta}) - 1) \times 100\%$ (with transformed 95% CI), baseline-SD standardized effect $\hat{\beta} / s_{\text{pre, CBD}}$, and implied mph delta evaluated at baseline weighted geometric mean CBD speed.
- **`S1`:** Percentage-point change (`100 * β`, `Δpp`) and baseline-SD standardized effect.
- **`S2`:** Percent change $(\exp(\hat{\beta}) - 1) \times 100\%$ and baseline-SD standardized effect.
- **`S3`:** Absolute minutes/mile change, percent change relative to baseline CBD mean pace, and baseline-SD standardized effect.

---

## 9. Pre-Specified Robustness & Falsification Checks (`R1–R8`)

| ID | Check | Purpose |
| :--- | :--- | :--- |
| `R1` | Exclude federal holidays | Ensures MLK Day / Presidents' Day shifts do not drive primary estimate |
| `R2` | 1% / 99% winsorized outcomes | Tests sensitivity to heavy-tailed remaining trips |
| `R3` | Strict donut + outer-borough-only controls | Drops 5 CBD border zones (`48, 50, 162, 163, 229`) and all 19 Upper Manhattan controls to minimize SUTVA spillovers |
| `R4` | Unweighted cell-level TWFE | Prevents high-volume Midtown zones from masking broader corridor behavior |
| `R5` | Cross-cordon spillover tier | Estimates DiD on `CROSS_CORDON` vs. `INTRA_NON_CBD` trips |
| `R6` | Include `store_and_fwd_flag='Y'` + Vendor split | Tests telemetry-flag sensitivity and `VendorID == 1` vs. `VendorID == 2` concordance |
| `R7` | Within-cohort Event Study + Pre-Trend Wald test | Checks parallel trends on `k ∈ {-6..-2}` (ref `k = -1`) in Nov–Dec 2024 → Jan–Mar 2025 |
| `R8` | Temporal Placebo (`2024-01-07` fake cutoff) | Falsification check on identical 2023–2024 window (expects null) |

Any analysis not listed in Sections 4–9 must be labeled **`EXPLORATORY / POST-HOC`** in the final report and logged in [`DEVIATIONS.md`](./DEVIATIONS.md).

---

## 10. Known Threats to Validity & Identification Limits

1. **SUTVA / Spillovers:** Drivers priced out of the CBD may divert through Upper Manhattan, Downtown Brooklyn, or Queens Plaza. Addressed partially by `R3` (strict donut + outer-borough controls) and `R5` (cross-cordon estimation).
2. **Weather & Macroeconomic Shocks:** Severe snowstorms or transit disruptions affecting Manhattan differentially from outer boroughs cannot be removed by date FEs alone; noted as a post-hoc exploratory covariate candidate (NOAA Central Park daily weather) strictly separate from the primary locked model.
3. **Pass-Through Highway Exemptions:** Trips with both endpoints outside the CBD that briefly transit FDR Drive or West Side Highway are exempt unless exiting into CBD streets; `R5` separates endpoint-defined cross-cordon trips from pure intra-non-CBD trips.
4. **Composition Effects:** If the `$0.75` taxi fee alters trip-length mix inside the CBD, speed could shift via composition rather than congestion. Secondary outcome `S2` (volume) and optional exploratory checks on `mean_distance` help diagnose this.
5. **Unrecorded Cash Tips (`S1`):** Tip-share inference applies strictly to credit-card trips (`payment_type == 1`).

---

## 11. Locking, Output Contracts & Post-Lock Workflow

1. All files in `preregistration/`, `contracts/`, and `src/crz_study/` are hashed into [`LOCK_MANIFEST.sha256`](./LOCK_MANIFEST.sha256).
2. Data-blind pipeline validation runs exclusively against deterministic synthetic fixtures in `fixtures/synthetic/` (`null DGP`, `known-effect DGP`, `edge cases`, `corrupt schema`).
3. Every pipeline run validates outputs against [`contracts/output_contracts.json`](../contracts/output_contracts.json); contract failures abort the run with non-zero exit status.
4. Only *after* `verify-lock`, `check-env`, and all synthetic pipeline tests pass may real TLC parquet files be placed into `data/raw/` (with SHA-256 recorded in `manifest.json`) for one-shot confirmatory execution.
