"""Deterministic transformations and balanced zone-date-period panel aggregation."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

import numpy as np

from .config import StudyConfig
from .exclusions import CleanTrip


def _date_range(start_iso: str, end_iso: str) -> list[date]:
    cur = date.fromisoformat(start_iso)
    end = date.fromisoformat(end_iso)
    out: list[date] = []
    while cur <= end:
        out.append(cur)
        cur += timedelta(days=1)
    return out


def cohort_dates_and_cutoff(cohort: str, windows: dict[str, Any]) -> tuple[list[date], date, date | None]:
    """Return (valid_dates, post_cutoff_date, washout_start_or_none) for a cohort."""
    if cohort == "primary_yoy":
        w = windows["primary_yoy_did"]
        dates = _date_range(w["pre_start"], w["pre_end_inclusive"]) + _date_range(
            w["post_start"], w["post_end_inclusive"]
        )
        return dates, date.fromisoformat(w["post_start"]), None

    if cohort == "event_study":
        w = windows["event_study_within_cohort"]
        dates = _date_range(w["pre_start"], w["pre_end_inclusive"]) + _date_range(
            w["post_start"], w["post_end_inclusive"]
        )
        return dates, date.fromisoformat(w["post_start"]), date.fromisoformat(w["pre_end_inclusive"])

    if cohort == "placebo_2023_2024":
        w = windows["placebo_2023_2024"]
        dates = _date_range(w["pre_start"], w["pre_end_inclusive"]) + _date_range(
            w["post_start"], w["post_end_inclusive"]
        )
        return dates, date.fromisoformat(w["post_start"]), date.fromisoformat(w["pre_end_inclusive"])

    raise ValueError(f"Unknown cohort: {cohort}")


def compute_event_week(local_d: date, windows: dict[str, Any]) -> int:
    """Map event-study date onto integer event weeks k in {-6..-1, 0..7}."""
    es = windows["event_study_within_cohort"]
    post_start = date.fromisoformat(es["post_start"])
    pre_end = date.fromisoformat(es["pre_end_inclusive"])
    if local_d >= post_start:
        return (local_d - post_start).days // 7
    # k = -1 is the last 7 days ending pre_end (inclusive)
    days_before = (pre_end - local_d).days
    return -1 - (days_before // 7)


def winsorize_trip_metrics(trips: list[CleanTrip], q_low: float, q_high: float) -> tuple[dict[int, float], dict[int, float]]:
    """Compute winsorized (log_speed, min_per_mile) maps indexed by list position."""
    if not trips:
        return {}, {}
    ls = np.array([t.log_speed for t in trips], dtype=float)
    mp = np.array([t.min_per_mile for t in trips], dtype=float)
    ls_lo, ls_hi = np.quantile(ls, [q_low, q_high])
    mp_lo, mp_hi = np.quantile(mp, [q_low, q_high])
    ls_clip = np.clip(ls, ls_lo, ls_hi)
    mp_clip = np.clip(mp, mp_lo, mp_hi)
    return (
        {i: float(ls_clip[i]) for i in range(len(trips))},
        {i: float(mp_clip[i]) for i in range(len(trips))},
    )


def build_panel(
    trips: list[CleanTrip],
    config: StudyConfig,
    cohort: str,
    *,
    min_active_days_per_period: int,
    treated_corridors: tuple[str, ...] = ("INTRA_CBD",),
    control_corridors: tuple[str, ...] = ("INTRA_NON_CBD",),
    winsorize: bool = False,
    enforce_support: bool = True,
) -> tuple[list[dict[str, Any]], list[int]]:
    """Aggregate trips into a balanced (cohort, PULocationID, local_date, mta_period) panel.

    Returns (panel_rows, dropped_low_support_zones).
    """
    windows = config.plan["windows"]
    holidays = frozenset(windows["federal_holidays"])
    periods = list(config.plan["panel"]["mta_periods"])
    all_dates, cutoff_date, _ = cohort_dates_and_cutoff(cohort, windows)
    allowed_corridors = set(treated_corridors) | set(control_corridors)

    cohort_trips = [t for t in trips if cohort in t.cohorts and t.corridor in allowed_corridors]
    if not cohort_trips:
        return [], []

    if winsorize:
        q_lo, q_hi = config.plan["bounds"]["winsor_quantiles_r2"]
        ls_map, mp_map = winsorize_trip_metrics(cohort_trips, float(q_lo), float(q_hi))
    else:
        ls_map, mp_map = {}, {}

    # Track per-cell accumulators and active days per zone/period
    buckets: dict[tuple[int, str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "n_trips": 0,
            "n_card_trips": 0,
            "sum_log_speed": 0.0,
            "sum_speed_mph": 0.0,
            "sum_min_per_mile": 0.0,
            "sum_tip_share": 0.0,
            "n_treated": 0,
        }
    )
    pre_days: dict[int, set[str]] = defaultdict(set)
    post_days: dict[int, set[str]] = defaultdict(set)
    zone_treated_flag: dict[int, int] = {}

    for idx, t in enumerate(cohort_trips):
        is_post = t.local_date >= cutoff_date
        if is_post:
            post_days[t.pu_zone].add(t.local_date_str)
        else:
            pre_days[t.pu_zone].add(t.local_date_str)

        is_treated = 1 if t.corridor in treated_corridors else 0
        # For CROSS_CORDON spillover R5, pickup zone may appear in both tiers;
        # tag the zone-level corridor role cleanly by pickup membership in CBD_CORE.
        if t.pu_zone not in zone_treated_flag:
            zone_treated_flag[t.pu_zone] = is_treated

        key = (t.pu_zone, t.local_date_str, t.mta_period)
        b = buckets[key]
        b["n_trips"] += 1
        b["n_treated"] += is_treated
        ls_val = ls_map.get(idx, t.log_speed)
        mp_val = mp_map.get(idx, t.min_per_mile)
        b["sum_log_speed"] += ls_val
        b["sum_speed_mph"] += math.exp(ls_val) if winsorize else t.speed_mph
        b["sum_min_per_mile"] += mp_val
        if t.tip_share is not None:
            b["n_card_trips"] += 1
            b["sum_tip_share"] += t.tip_share

    # Filter zones meeting minimum active day support in both pre and post periods
    eligible_zones: list[int] = []
    dropped_zones: list[int] = []
    for z_id in sorted(zone_treated_flag):
        if not enforce_support or (
            len(pre_days[z_id]) >= min_active_days_per_period
            and len(post_days[z_id]) >= min_active_days_per_period
        ):
            eligible_zones.append(z_id)
        else:
            dropped_zones.append(z_id)

    rows: list[dict[str, Any]] = []
    for z_id in eligible_zones:
        z_info = config.zones[z_id]
        is_cbd = 1 if z_info.crz_role == "CBD_CORE" else 0
        # In R5 (CROSS_CORDON vs INTRA_NON_CBD), mark zone as treated if it appears as cross-cordon
        if treated_corridors != ("INTRA_CBD",):
            is_cbd = zone_treated_flag[z_id]

        for d in all_dates:
            d_str = d.isoformat()
            is_post = 1 if d >= cutoff_date else 0
            is_holiday = 1 if d_str in holidays else 0
            ew = compute_event_week(d, windows) if cohort == "event_study" else None
            for period in periods:
                b = buckets.get((z_id, d_str, period))
                n_trips = int(b["n_trips"]) if b else 0
                n_card = int(b["n_card_trips"]) if b else 0
                row: dict[str, Any] = {
                    "cohort": cohort,
                    "PULocationID": z_id,
                    "local_date": d_str,
                    "mta_period": period,
                    "is_cbd": is_cbd,
                    "is_post": is_post,
                    "is_peak": 1 if period == "PEAK" else 0,
                    "is_holiday": is_holiday,
                    "is_outer_borough": 1 if z_info.is_outer_borough else 0,
                    "donut_adjacent": 1 if z_info.donut_adjacent else 0,
                    "n_trips": n_trips,
                    "n_card_trips": n_card,
                    "mean_log_speed": round(b["sum_log_speed"] / n_trips, 10) if n_trips > 0 else "",
                    "mean_speed_mph": round(b["sum_speed_mph"] / n_trips, 10) if n_trips > 0 else "",
                    "mean_min_per_mile": round(b["sum_min_per_mile"] / n_trips, 10) if n_trips > 0 else "",
                    "mean_tip_share": round(b["sum_tip_share"] / n_card, 10) if n_card > 0 else "",
                    "log1p_n_trips": round(math.log1p(n_trips), 10),
                }
                if ew is not None:
                    row["event_week"] = ew
                rows.append(row)

    return rows, dropped_zones
