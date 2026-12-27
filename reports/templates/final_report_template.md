# Confirmatory Final Report Template (`CRZ-YELLOW-2025-PREREG-V1`)

> *Replace bracketed placeholders strictly by copying outputs from `analysis_report.md` and `manifest.json` after a lock-verified `run-pipeline --mode real` execution.*

## 1. Provenance & Preregistration Adherence
- Study ID: `CRZ-YELLOW-2025-PREREG-V1` (plan v`1.0.0`)
- Preregistration SHA-256: `[COPY_FROM_MANIFEST]`
- Deviations logged in `preregistration/DEVIATIONS.md`: `[NONE / LIST_DEVIATION_IDS]`
- Pre-unblinding MTA GeoJSON polygon verification date: `[YYYY-MM-DD]`

## 2. Sample Flow (CONSORT Attrition)
- Raw trip records: `[RAW_COUNT]`
- Retained primary intra-CBD / intra-non-CBD trips: `[RETAINED_COUNT]`
- Cross-cordon trips routed to `R5`: `[CROSS_CORDON_COUNT]`
- Attach `attrition_table.csv`.

## 3. Primary Confirmatory Result (`P1`)
- Weighted TWFE DiD (`log mph`): `[ESTIMATE]` (95% CI: `[CI_LOW, CI_HIGH]`)
- Percent speed change: `[PCT_CHANGE]%` (`[PCT_LOW]%, [PCT_HIGH]%`)
- Inference: CR1 `p = [P_CR1]`, WCR bootstrap `p = [P_BOOT]`, CGM 2-way SE `[SE_2WAY]`, TOST `p = [P_TOST]`, MDE(80%) `[MDE_80]`
- Locked 4-cell decision: **`[DECISION_ENUM]`**

## 4. Secondary Outcomes (`S1–S3`, Holm-Bonferroni) & Mechanism (`M1`)
- Report `S1` (tip share), `S2` (log volume), `S3` (minutes/mile) with raw and Holm-adjusted p-values.
- Report `M1` (`CBD × Post × Peak`) triple-difference test.

## 5. Robustness, Parallel Trends & Falsification (`R1–R8`)
- Joint Wald pre-trend test (`k = -6..-2`, ref `k = -1`): `Wald = [STAT]`, `p = [P]`.
- Summarize concordance across `R1–R6`, `R7`, and temporal placebo `R8`.

## 6. Exploratory / Post-Hoc Analyses *(strictly separated)*
- `[Label every non-preregistered check explicitly as EXPLORATORY / POST-HOC.]`
