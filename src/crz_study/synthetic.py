"""Deterministic synthetic fixture generator for data-blind pipeline verification."""

from __future__ import annotations

import csv
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from .config import StudyConfig
from .transforms import cohort_dates_and_cutoff

SYNTH_HEADERS = [
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "RatecodeID",
    "store_and_fwd_flag",
    "PULocationID",
    "DOLocationID",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
    "Airport_fee",
    "cbd_congestion_fee",
]


def _pick_zones(config: StudyConfig) -> tuple[list[int], list[int], list[int]]:
    """Select deterministic representative CBD, Upper Manhattan, and outer-borough zones."""
    # Include both donut-adjacent (48, 162, 229) and deep-core CBD zones
    cbd = [48, 79, 90, 107, 113, 125, 161, 162, 164, 170, 186, 211, 229, 230, 231, 234, 246, 249]
    upper_man = [24, 41, 75, 116, 151, 166, 236, 238]
    outer_boro = [7, 25, 33, 49, 65, 66, 80, 97, 112, 145, 146, 181]
    for z in cbd:
        assert config.zones[z].crz_role == "CBD_CORE"
    for z in upper_man + outer_boro:
        assert config.zones[z].crz_role == "NON_CBD_CONTROL"
    return cbd, upper_man, outer_boro


def _generate_dgp_csv(
    out_path: Path,
    config: StudyConfig,
    *,
    seed: int,
    peak_effect_log: float,
    offpeak_effect_log: float,
    cross_cordon_effect_log: float,
    tip_crowdout_delta: float,
    volume_drop_prob: float,
) -> dict[str, object]:
    rng = np.random.default_rng(seed)
    cbd_zones, upper_man, outer_boro = _pick_zones(config)
    ctrl_zones = upper_man + outer_boro
    windows = config.plan["windows"]
    policy_cutoff = date.fromisoformat(windows["primary_yoy_did"]["policy_cutoff_date"])

    # Union of unique dates across all 3 locked windows (2023-11..2024-03 and 2024-11..2025-03)
    date_set: set[date] = set()
    for c_name in ("primary_yoy", "event_study", "placebo_2023_2024"):
        ds, _, _ = cohort_dates_and_cutoff(c_name, windows)
        date_set.update(ds)
    all_dates = sorted(date_set)

    # Fixed zone baseline speed shifts (log mph)
    zone_fe = {z: float(rng.normal(0.0, 0.08)) for z in cbd_zones + ctrl_zones}
    rows_written = 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(SYNTH_HEADERS)

        for d in all_dates:
            # Shared day-level weather/traffic shock + gentle seasonal variation
            day_shock = float(rng.normal(0.0, 0.025))
            if d.month in (1, 2):
                day_shock += 0.01  # slightly clearer winter post-holiday traffic shared citywide
            is_post_policy = d >= policy_cutoff

            for period, hours in (("PEAK", (9, 10, 14, 17, 18)), ("OFFPEAK", (1, 2, 22, 23))):
                is_peak = period == "PEAK"
                # Pick weekend morning 9-10 as PEAK, 0-8 / 21-23 as OFFPEAK (matches MTA schedule)
                period_shift = -0.14 if is_peak else 0.22

                # Intra-CBD trips
                for idx, pu in enumerate(cbd_zones):
                    n_base = 2 if is_peak else 1
                    # Simulate modest CBD volume drop post-policy for S2 secondary test
                    n_trips = n_base
                    if is_post_policy and volume_drop_prob > 0.0 and rng.random() < volume_drop_prob:
                        n_trips = max(1, n_trips - 1) if n_base == 2 else 0
                    for _ in range(n_trips):
                        do = cbd_zones[int(rng.integers(0, len(cbd_zones)))]
                        hour = int(rng.choice(hours))
                        minute = int(rng.integers(0, 60))
                        pickup = datetime(d.year, d.month, d.day, hour, minute, 0)

                        # Base CBD speed ~10.0 mph off-peak adjusted by FE + noise
                        true_log_speed = (
                            math.log(11.0)
                            + zone_fe[pu]
                            + day_shock
                            + period_shift
                            + float(rng.normal(0.0, 0.04))
                        )
                        if is_post_policy:
                            true_log_speed += peak_effect_log if is_peak else offpeak_effect_log

                        distance = float(rng.uniform(0.8, 3.8))
                        speed_mph = float(np.clip(math.exp(true_log_speed), 1.5, 55.0))
                        duration_min = max(1.5, min(150.0, (distance / speed_mph) * 60.0))
                        dropoff = pickup + timedelta(seconds=round(duration_min * 60))

                        vendor_id = 1 if (idx % 2 == 0) else 2
                        fare = round(3.0 + 3.0 * distance + 0.35 * duration_min, 2)
                        payment_type = 1 if rng.random() < 0.80 else 2
                        if payment_type == 1:
                            tip_rate = max(0.0, 0.19 + (tip_crowdout_delta if is_post_policy else 0.0) + float(rng.normal(0.0, 0.015)))
                            tip = round(fare * tip_rate, 2)
                        else:
                            tip = 0.0
                        cbd_fee = 0.75 if is_post_policy else 0.0
                        total = round(fare + 0.5 + 1.0 + 2.5 + tip + cbd_fee, 2)
                        writer.writerow([
                            vendor_id, pickup.strftime("%Y-%m-%d %H:%M:%S"), dropoff.strftime("%Y-%m-%d %H:%M:%S"),
                            1, f"{distance:.2f}", 1, "N", pu, do, payment_type,
                            f"{fare:.2f}", "0.00", "0.50", f"{tip:.2f}", "0.00", "1.00",
                            f"{total:.2f}", "2.50", "0.00", f"{cbd_fee:.2f}",
                        ])
                        rows_written += 1

                # Intra-non-CBD control trips
                for idx, pu in enumerate(ctrl_zones):
                    n_trips = 2 if is_peak else 1
                    for _ in range(n_trips):
                        do = ctrl_zones[int(rng.integers(0, len(ctrl_zones)))]
                        hour = int(rng.choice(hours))
                        minute = int(rng.integers(0, 60))
                        pickup = datetime(d.year, d.month, d.day, hour, minute, 0)

                        true_log_speed = (
                            math.log(15.5)
                            + zone_fe[pu]
                            + day_shock
                            + period_shift
                            + float(rng.normal(0.0, 0.04))
                        )
                        distance = float(rng.uniform(1.2, 6.0))
                        speed_mph = float(np.clip(math.exp(true_log_speed), 1.5, 65.0))
                        duration_min = max(1.5, min(150.0, (distance / speed_mph) * 60.0))
                        dropoff = pickup + timedelta(seconds=round(duration_min * 60))

                        vendor_id = 1 if (idx % 2 == 0) else 2
                        fare = round(3.0 + 3.0 * distance + 0.25 * duration_min, 2)
                        payment_type = 1 if rng.random() < 0.70 else 2
                        tip = round(fare * max(0.0, 0.16 + float(rng.normal(0.0, 0.015))), 2) if payment_type == 1 else 0.0
                        total = round(fare + 0.5 + 1.0 + tip, 2)
                        writer.writerow([
                            vendor_id, pickup.strftime("%Y-%m-%d %H:%M:%S"), dropoff.strftime("%Y-%m-%d %H:%M:%S"),
                            1, f"{distance:.2f}", 1, "N", pu, do, payment_type,
                            f"{fare:.2f}", "0.00", "0.50", f"{tip:.2f}", "0.00", "1.00",
                            f"{total:.2f}", "0.00", "0.00", "0.00",
                        ])
                        rows_written += 1

                # Cross-cordon trips (for R5 spillover check) — only primary_yoy window to keep fixture compact
                if d.month in (1, 2, 3):
                    for pu in cbd_zones[:6]:
                        do = outer_boro[int(rng.integers(0, len(outer_boro)))]
                        hour = int(rng.choice(hours))
                        minute = int(rng.integers(0, 60))
                        pickup = datetime(d.year, d.month, d.day, hour, minute, 0)
                        true_log_speed = (
                            math.log(13.0)
                            + zone_fe[pu]
                            + day_shock
                            + period_shift
                            + (cross_cordon_effect_log if is_post_policy else 0.0)
                            + float(rng.normal(0.0, 0.04))
                        )
                        distance = float(rng.uniform(2.5, 6.5))
                        speed_mph = float(np.clip(math.exp(true_log_speed), 1.5, 60.0))
                        duration_min = max(1.5, min(150.0, (distance / speed_mph) * 60.0))
                        dropoff = pickup + timedelta(seconds=round(duration_min * 60))
                        fare = round(3.0 + 3.0 * distance + 0.30 * duration_min, 2)
                        tip = round(fare * 0.18, 2)
                        cbd_fee = 0.75 if is_post_policy else 0.0
                        total = round(fare + 0.5 + 1.0 + 2.5 + tip + cbd_fee, 2)
                        writer.writerow([
                            1, pickup.strftime("%Y-%m-%d %H:%M:%S"), dropoff.strftime("%Y-%m-%d %H:%M:%S"),
                            1, f"{distance:.2f}", 1, "N", pu, do, 1,
                            f"{fare:.2f}", "0.00", "0.50", f"{tip:.2f}", "0.00", "1.00",
                            f"{total:.2f}", "2.50", "0.00", f"{cbd_fee:.2f}",
                        ])
                        rows_written += 1

        # Add a few store_and_fwd=='Y' valid rows so R6 exercises n_saf_added > 0
        for d in all_dates[:20]:
            for pu in (161, 41):
                do = 164 if pu == 161 else 75
                pickup = datetime(d.year, d.month, d.day, 11, 15, 0)
                dropoff = pickup + timedelta(minutes=12)
                writer.writerow([
                    1, pickup.strftime("%Y-%m-%d %H:%M:%S"), dropoff.strftime("%Y-%m-%d %H:%M:%S"),
                    1, "2.00", 1, "Y", pu, do, 1,
                    "14.00", "0.00", "0.50", "2.50", "0.00", "1.00",
                    "18.00", "2.50" if pu == 161 else "0.00", "0.00", "0.00",
                ])
                rows_written += 1

    return {"rows_written": rows_written, "path": str(out_path)}


def _generate_edge_cases_csv(out_path: Path) -> dict[str, object]:
    """Deterministic adversarial fixture hitting every rule E01..E12 + E13_S1 with exact count 1-2 each."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 12 rows failing E01..E12 (1 exact row per rule, except E02 duplicate of a valid row = 13 total excluded)
    # Plus 3 valid retained rows (including 1 cash payment, 1 excessive tip triggering E13_S1, 1 normal card)
    rows = [
        # Valid row 1 (INTRA_CBD, credit card, normal tip) — base for duplicate test
        [1, "2025-01-10 10:00:00", "2025-01-10 10:12:00", 1, "2.00", 1, "N", 161, 230, 1, "14.00", "0.00", "0.50", "2.80", "0.00", "1.00", "19.05", "2.50", "0.00", "0.75"],
        # E01: unparseable timestamp
        [1, "NOT_A_DATE", "2025-01-10 10:12:00", 1, "2.00", 1, "N", 161, 230, 1, "14.00", "0.00", "0.50", "2.80", "0.00", "1.00", "19.05", "2.50", "0.00", "0.75"],
        # E02: exact duplicate of Valid row 1
        [1, "2025-01-10 10:00:00", "2025-01-10 10:12:00", 1, "2.00", 1, "N", 161, 230, 1, "14.00", "0.00", "0.50", "2.80", "0.00", "1.00", "19.05", "2.50", "0.00", "0.75"],
        # E03: inside holiday washout (2024-12-28)
        [1, "2024-12-28 10:00:00", "2024-12-28 10:12:00", 1, "2.00", 1, "N", 161, 230, 1, "14.00", "0.00", "0.50", "2.00", "0.00", "1.00", "17.50", "2.50", "0.00", "0.00"],
        # E04: non-standard RatecodeID (2 = JFK flat fare)
        [1, "2025-01-11 10:00:00", "2025-01-11 10:40:00", 1, "16.00", 2, "N", 161, 132, 1, "70.00", "0.00", "0.50", "10.00", "0.00", "1.00", "81.50", "2.50", "0.00", "0.75"],
        # E05: store_and_fwd_flag == 'Y' (valid otherwise -> also captured for R6)
        [1, "2025-01-12 10:00:00", "2025-01-12 10:12:00", 1, "2.00", 1, "Y", 161, 230, 1, "14.00", "0.00", "0.50", "2.00", "0.00", "1.00", "18.25", "2.50", "0.00", "0.75"],
        # E06: implausible duration (0.5 min < 1.0 min)
        [1, "2025-01-13 10:00:00", "2025-01-13 10:00:30", 1, "0.20", 1, "N", 161, 230, 1, "4.00", "0.00", "0.50", "0.00", "0.00", "1.00", "6.25", "2.50", "0.00", "0.75"],
        # E07: implausible distance (0.05 mi < 0.1 mi)
        [1, "2025-01-14 10:00:00", "2025-01-14 10:05:00", 1, "0.05", 1, "N", 161, 230, 1, "5.00", "0.00", "0.50", "1.00", "0.00", "1.00", "8.25", "2.50", "0.00", "0.75"],
        # E08: implausible speed (30 mi in 10 min = 180 mph > 80 mph)
        [1, "2025-01-15 10:00:00", "2025-01-15 10:10:00", 1, "30.00", 1, "N", 161, 230, 1, "50.00", "0.00", "0.50", "0.00", "0.00", "1.00", "52.25", "2.50", "0.00", "0.75"],
        # E09: invalid payment type (4 = dispute)
        [1, "2025-01-16 10:00:00", "2025-01-16 10:12:00", 1, "2.00", 1, "N", 161, 230, 4, "14.00", "0.00", "0.50", "0.00", "0.00", "1.00", "16.25", "2.50", "0.00", "0.75"],
        # E10: excluded special zone (132 = JFK Airport)
        [1, "2025-01-17 10:00:00", "2025-01-17 10:35:00", 1, "15.00", 1, "N", 132, 7, 1, "55.00", "0.00", "0.50", "8.00", "0.00", "1.00", "66.25", "0.00", "1.75", "0.00"],
        # E11: boundary buffer zone (43 = Central Park)
        [1, "2025-01-18 10:00:00", "2025-01-18 10:12:00", 1, "2.00", 1, "N", 43, 161, 1, "14.00", "0.00", "0.50", "2.00", "0.00", "1.00", "18.25", "2.50", "0.00", "0.75"],
        # E12: cross-cordon trip (161 CBD -> 7 Queens)
        [1, "2025-01-19 10:00:00", "2025-01-19 10:25:00", 1, "5.00", 1, "N", 161, 7, 1, "25.00", "0.00", "0.50", "4.00", "0.00", "1.00", "33.75", "2.50", "0.00", "0.75"],
        # Valid row 2 (INTRA_NON_CBD, cash payment -> tip_share must be None)
        [2, "2025-01-20 11:00:00", "2025-01-20 11:10:00", 2, "2.50", 1, "N", 41, 75, 2, "12.00", "0.00", "0.50", "0.00", "0.00", "1.00", "13.50", "0.00", "0.00", "0.00"],
        # Valid row 3 (INTRA_CBD, credit card tip > 100% fare -> retained for P1, excluded E13_S1 for tip share!)
        [2, "2025-01-21 12:00:00", "2025-01-21 12:10:00", 1, "1.50", 1, "N", 230, 164, 1, "10.00", "0.00", "0.50", "15.00", "0.00", "1.00", "27.25", "2.50", "0.00", "0.75"],
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(SYNTH_HEADERS)
        writer.writerows(rows)
    return {"rows_written": len(rows), "path": str(out_path)}


def _generate_corrupt_schema_csv(out_path: Path) -> dict[str, object]:
    """Fixture intentionally missing required 'trip_distance' column."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bad_headers = [h for h in SYNTH_HEADERS if h != "trip_distance"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(bad_headers)
        writer.writerow([
            1, "2025-01-10 10:00:00", "2025-01-10 10:12:00", 1, 1, "N", 161, 230, 1,
            "14.00", "0.00", "0.50", "2.80", "0.00", "1.00", "19.05", "2.50", "0.00", "0.75",
        ])
    return {"rows_written": 1, "path": str(out_path)}


def generate_all_fixtures(config: StudyConfig) -> dict[str, dict[str, object]]:
    """Generate all four deterministic synthetic fixtures under fixtures/synthetic/."""
    fdir = config.repo_root / "fixtures" / "synthetic"
    base_seed = int(config.plan["inference"]["random_seed"])
    return {
        "raw_null_dgp": _generate_dgp_csv(
            fdir / "raw_null_dgp.csv",
            config,
            seed=base_seed,
            peak_effect_log=0.0,
            offpeak_effect_log=0.0,
            cross_cordon_effect_log=0.0,
            tip_crowdout_delta=0.0,
            volume_drop_prob=0.0,
        ),
        "raw_effect_dgp": _generate_dgp_csv(
            fdir / "raw_effect_dgp.csv",
            config,
            seed=base_seed + 1,
            peak_effect_log=math.log(1.065),       # +6.5% peak intra-CBD speed gain
            offpeak_effect_log=math.log(1.015),    # +1.5% off-peak intra-CBD speed gain
            cross_cordon_effect_log=math.log(1.025),  # +2.5% cross-cordon spillover
            tip_crowdout_delta=-0.015,             # -1.5 pp tip share change
            volume_drop_prob=0.35,                 # modest CBD trip volume drop
        ),
        "raw_edge_cases": _generate_edge_cases_csv(fdir / "raw_edge_cases.csv"),
        "raw_corrupt_schema": _generate_corrupt_schema_csv(fdir / "raw_corrupt_schema.csv"),
    }
