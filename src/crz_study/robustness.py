"""Pre-specified robustness and falsification checks R1-R8."""

from __future__ import annotations

from typing import Any

from .config import StudyConfig
from .estimators import estimate_event_study, estimate_primary_p1
from .exclusions import CleanTrip
from .transforms import build_panel


def _concordance(alt: dict[str, Any], primary: dict[str, Any], sesoi_log: float) -> bool:
    """True if same sign and both agree on significance/practical direction."""
    if primary["decision"] == "EQUIVALENT_TO_NULL":
        return abs(alt["estimate"]) < sesoi_log or alt["p_value"] >= 0.05
    same_sign = (alt["estimate"] >= 0 and primary["estimate"] >= 0) or (
        alt["estimate"] < 0 and primary["estimate"] < 0
    )
    return same_sign and (alt["p_value"] < 0.05)


def _try_estimate(
    check_id: str,
    name: str,
    rows: list[dict[str, Any]],
    plan: dict[str, Any],
    primary: dict[str, Any],
    *,
    weighted: bool = True,
    fe1_with_treatment: bool = False,
    expect_null: bool = False,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sesoi_log = float(plan["outcomes"]["primary"]["sesoi_log"])
    active = [r for r in rows if r.get("mean_log_speed") not in ("", None)]
    zones = {int(r["PULocationID"]) for r in active}
    treated = {int(r["PULocationID"]) for r in active if int(r["is_cbd"]) == 1}
    control = {int(r["PULocationID"]) for r in active if int(r["is_cbd"]) == 0}
    if len(active) < 10 or len(zones) < 2 or not treated or not control:
        return {
            "check_id": check_id,
            "name": name,
            "status": "SKIPPED_NO_DATA",
            "reason": "Insufficient active treated/control zone cells in input dataset",
            **(extra or {}),
        }
    try:
        res = estimate_primary_p1(
            rows,
            plan,
            weighted=weighted,
            endpoint_id=check_id,
            fe1_with_treatment=fe1_with_treatment,
        )
    except ValueError as exc:
        return {
            "check_id": check_id,
            "name": name,
            "status": "SKIPPED_NO_DATA",
            "reason": str(exc),
            **(extra or {}),
        }

    concordant = (res["p_value"] >= 0.05) if expect_null else _concordance(res, primary, sesoi_log)
    return {
        "check_id": check_id,
        "name": name,
        "status": "OK",
        "n_obs": res["n_obs"],
        "n_clusters_zone": res["n_clusters_zone"],
        "estimate": res["estimate"],
        "se_cr1": res["se_cr1"],
        "ci_low": res["ci_low"],
        "ci_high": res["ci_high"],
        "p_value": res["p_value"],
        "pct_change": res["pct_change"],
        "decision": res["decision"],
        "concordance_with_primary": bool(concordant),
        **(extra or {}),
    }


def run_robustness_suite(
    primary_trips: list[CleanTrip],
    cross_cordon_trips: list[CleanTrip],
    saf_extra_trips: list[CleanTrip],
    primary_panel: list[dict[str, Any]],
    event_panel: list[dict[str, Any]],
    placebo_panel: list[dict[str, Any]],
    primary_res: dict[str, Any],
    config: StudyConfig,
    *,
    min_active_days_per_period: int,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Execute locked robustness and falsification checks R1..R8."""
    plan = config.plan
    results: list[dict[str, Any]] = []

    # R1: Exclude federal holidays
    r1_rows = [r for r in primary_panel if int(r["is_holiday"]) == 0]
    results.append(_try_estimate("R1", "exclude_federal_holidays", r1_rows, plan, primary_res))

    # R2: 1%/99% winsorized outcomes
    r2_rows, _ = build_panel(
        primary_trips, config, "primary_yoy",
        min_active_days_per_period=min_active_days_per_period,
        winsorize=True,
    )
    results.append(_try_estimate("R2", "winsorized_1_99", r2_rows, plan, primary_res))

    # R3: Strict donut (drop 5 northernmost CBD zones) + outer-borough-only controls
    r3_rows = [
        r for r in primary_panel
        if not (int(r["is_cbd"]) == 1 and int(r["donut_adjacent"]) == 1)
        and not (int(r["is_cbd"]) == 0 and int(r["is_outer_borough"]) == 0)
    ]
    results.append(_try_estimate("R3", "strict_donut_outer_borough", r3_rows, plan, primary_res))

    # R4: Unweighted cell-level TWFE
    results.append(
        _try_estimate("R4", "unweighted_cell_twfe", primary_panel, plan, primary_res, weighted=False)
    )

    # R5: Cross-cordon spillover tier vs INTRA_NON_CBD (separate FE1 per corridor tier)
    r5_ctrl_trips = [t for t in primary_trips if t.corridor == "INTRA_NON_CBD"]
    r5_cross_panel, _ = build_panel(
        cross_cordon_trips, config, "primary_yoy",
        min_active_days_per_period=min_active_days_per_period,
        treated_corridors=("CROSS_CORDON",),
        control_corridors=(),
        enforce_support=True,
    )
    r5_ctrl_panel, _ = build_panel(
        r5_ctrl_trips, config, "primary_yoy",
        min_active_days_per_period=min_active_days_per_period,
        treated_corridors=(),
        control_corridors=("INTRA_NON_CBD",),
        enforce_support=True,
    )
    r5_combined = r5_cross_panel + r5_ctrl_panel
    results.append(
        _try_estimate(
            "R5", "cross_cordon_spillover", r5_combined, plan, primary_res,
            fe1_with_treatment=True,
            extra={"note": "Compares CROSS_CORDON trips (is_cbd=1) vs INTRA_NON_CBD trips (is_cbd=0)"},
        )
    )

    # R6: Include store_and_fwd_flag == 'Y' + VendorID 1 vs 2 split
    r6_all_trips = primary_trips + saf_extra_trips
    r6_rows, _ = build_panel(
        r6_all_trips, config, "primary_yoy",
        min_active_days_per_period=min_active_days_per_period,
    )
    vendor_splits: dict[str, Any] = {}
    for vid in (1, 2):
        v_trips = [t for t in r6_all_trips if t.vendor_id == vid]
        v_rows, _ = build_panel(
            v_trips, config, "primary_yoy",
            min_active_days_per_period=max(1, min_active_days_per_period // 2),
        )
        v_res = _try_estimate(f"R6_V{vid}", f"vendor_{vid}", v_rows, plan, primary_res)
        vendor_splits[f"vendor_{vid}"] = {
            k: v_res[k] for k in ("status", "estimate", "se_cr1", "p_value") if k in v_res
        }
    results.append(
        _try_estimate(
            "R6", "include_store_and_forward_and_vendor_split", r6_rows, plan, primary_res,
            extra={"n_saf_added": len(saf_extra_trips), "vendor_splits": vendor_splits},
        )
    )

    # R7: Within-cohort Nov-Dec 2024 vs Jan-Mar 2025 DiD + event study pre-trend
    event_study_res: dict[str, Any] | None = None
    es_active = [r for r in event_panel if r.get("mean_log_speed") not in ("", None)]
    if len(es_active) >= 10:
        try:
            event_study_res = estimate_event_study(event_panel, plan)
        except ValueError:
            event_study_res = None

    results.append(
        _try_estimate(
            "R7", "within_cohort_event_study_pretrend", event_panel, plan, primary_res,
            extra={
                "pre_trend_p_value": event_study_res["pre_trend_p_value"] if event_study_res else None,
                "pre_trend_pass_05": event_study_res["pre_trend_pass_05"] if event_study_res else None,
            },
        )
    )

    # R8: Temporal placebo (2023-2024 fake policy cutoff 2024-01-07; expects null!)
    results.append(
        _try_estimate(
            "R8", "temporal_placebo_2023_2024", placebo_panel, plan, primary_res,
            expect_null=True,
            extra={"falsification_note": "concordance_with_primary=True means placebo failed to reject H0 (p >= 0.05)"},
        )
    )

    return results, event_study_res
