"""Sequential E01-E12 exclusion engine with strict CONSORT attrition accounting."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from .config import StudyConfig


@dataclass(frozen=True)
class CleanTrip:
    vendor_id: int
    pickup_dt: datetime
    dropoff_dt: datetime
    local_date: date
    local_date_str: str
    local_hour: int
    local_weekday: int
    pu_zone: int
    do_zone: int
    store_and_fwd: str
    payment_type: int
    trip_distance: float
    duration_min: float
    speed_mph: float
    log_speed: float
    min_per_mile: float
    fare_amount: float
    tip_amount: float
    total_amount: float
    tip_share: float | None
    corridor: str  # INTRA_CBD | INTRA_NON_CBD | CROSS_CORDON
    cohorts: tuple[str, ...]
    mta_period: str  # PEAK | OFFPEAK
    is_holiday: bool


@dataclass
class ExclusionResult:
    primary_trips: list[CleanTrip]
    cross_cordon_trips: list[CleanTrip]
    saf_extra_trips: list[CleanTrip]
    attrition_rows: list[dict[str, Any]]
    raw_count: int
    retained_count: int
    n_excluded_e13_s1: int


_TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d %H:%M",
)


def parse_local_timestamp(raw: str) -> datetime | None:
    """Parse TLC naive America/New_York timestamp string."""
    s = raw.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1]
    for fmt in _TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s).replace(tzinfo=None)
    except ValueError:
        return None


def _parse_int(raw: str) -> int | None:
    s = raw.strip()
    if not s:
        return None
    try:
        val = float(s)
        if not math.isfinite(val) or not val.is_integer():
            return None
        return int(val)
    except ValueError:
        return None


def _parse_float(raw: str) -> float | None:
    s = raw.strip()
    if not s:
        return None
    try:
        val = float(s)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def classify_cohorts(local_d: date, windows: dict[str, Any]) -> tuple[str, ...]:
    """Return all locked observation windows containing local_d."""
    hits: list[str] = []

    yoy = windows["primary_yoy_did"]
    yoy_pre = date.fromisoformat(yoy["pre_start"]) <= local_d <= date.fromisoformat(yoy["pre_end_inclusive"])
    yoy_post = date.fromisoformat(yoy["post_start"]) <= local_d <= date.fromisoformat(yoy["post_end_inclusive"])
    if yoy_pre or yoy_post:
        hits.append("primary_yoy")

    es = windows["event_study_within_cohort"]
    es_pre = date.fromisoformat(es["pre_start"]) <= local_d <= date.fromisoformat(es["pre_end_inclusive"])
    es_post = date.fromisoformat(es["post_start"]) <= local_d <= date.fromisoformat(es["post_end_inclusive"])
    if es_pre or es_post:
        hits.append("event_study")

    pl = windows["placebo_2023_2024"]
    pl_pre = date.fromisoformat(pl["pre_start"]) <= local_d <= date.fromisoformat(pl["pre_end_inclusive"])
    pl_post = date.fromisoformat(pl["post_start"]) <= local_d <= date.fromisoformat(pl["post_end_inclusive"])
    if pl_pre or pl_post:
        hits.append("placebo_2023_2024")

    return tuple(hits)


def classify_mta_period(local_dt: datetime, peak_cfg: dict[str, Any]) -> str:
    """Classify local pickup timestamp into MTA PEAK vs OFFPEAK schedule."""
    weekday = local_dt.weekday()  # 0=Mon .. 6=Sun
    hour = local_dt.hour
    if weekday <= 4:
        if peak_cfg["weekday_start_hour"] <= hour < peak_cfg["weekday_end_hour_exclusive"]:
            return "PEAK"
        return "OFFPEAK"
    if peak_cfg["weekend_start_hour"] <= hour < peak_cfg["weekend_end_hour_exclusive"]:
        return "PEAK"
    return "OFFPEAK"


def apply_exclusions(raw_records: list[dict[str, str]], config: StudyConfig) -> ExclusionResult:
    """Run sequential E01..E12 rules on raw records and produce exact attrition counts."""
    bounds = config.plan["bounds"]
    windows = config.plan["windows"]
    peak_cfg = config.plan["policy"]["peak_schedule"]
    holidays = frozenset(windows["federal_holidays"])
    invalid_payments = frozenset(int(x) for x in bounds["invalid_payment_types"])
    valid_ratecode = int(bounds["valid_ratecode_primary"])
    valid_vendors = frozenset(int(x) for x in bounds["valid_vendor_ids"])
    min_tip = float(bounds["min_tip_share"])
    max_tip = float(bounds["max_tip_share"])

    cbd_ids = config.cbd_core_ids
    non_cbd_ids = config.non_cbd_control_ids
    buffer_ids = config.boundary_buffer_ids
    special_ids = config.excluded_special_ids

    rule_meta = [(r["rule_id"], r["name"]) for r in config.plan["exclusions"]]
    excl_counts: dict[str, int] = {rid: 0 for rid, _ in rule_meta}
    seen_keys: set[str] = set()

    primary_trips: list[CleanTrip] = []
    cross_cordon_trips: list[CleanTrip] = []
    saf_extra_trips: list[CleanTrip] = []
    n_excluded_e13_s1 = 0

    for row in raw_records:
        # E01: missing/unparseable core fields
        vendor_id = _parse_int(row.get("VendorID", ""))
        pickup_dt = parse_local_timestamp(row.get("tpep_pickup_datetime", ""))
        dropoff_dt = parse_local_timestamp(row.get("tpep_dropoff_datetime", ""))
        distance = _parse_float(row.get("trip_distance", ""))
        ratecode = _parse_int(row.get("RatecodeID", ""))
        pu_zone = _parse_int(row.get("PULocationID", ""))
        do_zone = _parse_int(row.get("DOLocationID", ""))
        payment_type = _parse_int(row.get("payment_type", ""))
        fare = _parse_float(row.get("fare_amount", ""))
        tip = _parse_float(row.get("tip_amount", ""))
        total = _parse_float(row.get("total_amount", ""))
        saf = row.get("store_and_fwd_flag", "").strip().upper()

        if (
            vendor_id is None
            or vendor_id not in valid_vendors
            or pickup_dt is None
            or dropoff_dt is None
            or distance is None
            or ratecode is None
            or pu_zone is None
            or do_zone is None
            or payment_type is None
            or fare is None
            or tip is None
            or total is None
        ):
            excl_counts["E01"] += 1
            continue

        # E02: exact duplicate record
        dedup_payload = (
            f"{vendor_id}|{pickup_dt.isoformat()}|{dropoff_dt.isoformat()}|"
            f"{pu_zone}|{do_zone}|{distance:.6f}|{fare:.4f}|{total:.4f}"
        )
        dedup_hash = hashlib.blake2b(dedup_payload.encode("utf-8"), digest_size=12).hexdigest()
        if dedup_hash in seen_keys:
            excl_counts["E02"] += 1
            continue
        seen_keys.add(dedup_hash)

        # E03: outside locked observation windows (including washouts)
        local_d = pickup_dt.date()
        cohorts = classify_cohorts(local_d, windows)
        if not cohorts:
            excl_counts["E03"] += 1
            continue

        # E04: non-standard RatecodeID
        if ratecode != valid_ratecode:
            excl_counts["E04"] += 1
            continue

        # E05: store_and_fwd_flag == 'Y' (also capture valid copies for R6 sensitivity)
        is_saf_y = saf == "Y"
        if is_saf_y:
            excl_counts["E05"] += 1

        # E06: implausible duration
        duration_min = (dropoff_dt - pickup_dt).total_seconds() / 60.0
        if duration_min < float(bounds["min_duration_min"]) or duration_min > float(bounds["max_duration_min"]):
            if not is_saf_y:
                excl_counts["E06"] += 1
            continue

        # E07: implausible distance
        if distance < float(bounds["min_distance_mi"]) or distance > float(bounds["max_distance_mi"]):
            if not is_saf_y:
                excl_counts["E07"] += 1
            continue

        # E08: implausible speed
        speed_mph = distance / (duration_min / 60.0)
        if speed_mph < float(bounds["min_speed_mph"]) or speed_mph > float(bounds["max_speed_mph"]):
            if not is_saf_y:
                excl_counts["E08"] += 1
            continue

        # E09: invalid fare or payment type
        if fare <= 0.0 or total <= 0.0 or payment_type in invalid_payments:
            if not is_saf_y:
                excl_counts["E09"] += 1
            continue

        # E10: excluded special zone (airports, islands, unknown, outside NYC)
        if (
            pu_zone in special_ids
            or do_zone in special_ids
            or pu_zone not in config.zones
            or do_zone not in config.zones
        ):
            if not is_saf_y:
                excl_counts["E10"] += 1
            continue

        # E11: 60th St boundary buffer zone
        if pu_zone in buffer_ids or do_zone in buffer_ids:
            if not is_saf_y:
                excl_counts["E11"] += 1
            continue

        # Determine corridor
        pu_cbd = pu_zone in cbd_ids
        do_cbd = do_zone in cbd_ids
        pu_non = pu_zone in non_cbd_ids
        do_non = do_zone in non_cbd_ids
        if pu_cbd and do_cbd:
            corridor = "INTRA_CBD"
        elif pu_non and do_non:
            corridor = "INTRA_NON_CBD"
        else:
            corridor = "CROSS_CORDON"

        # Tip share (S1 credit-card only filter E13_S1)
        tip_share: float | None = None
        if payment_type == 1:
            candidate = tip / fare
            if min_tip <= candidate <= max_tip:
                tip_share = candidate
            elif not is_saf_y and corridor != "CROSS_CORDON":
                n_excluded_e13_s1 += 1

        local_date_str = local_d.isoformat()
        trip = CleanTrip(
            vendor_id=vendor_id,
            pickup_dt=pickup_dt,
            dropoff_dt=dropoff_dt,
            local_date=local_d,
            local_date_str=local_date_str,
            local_hour=pickup_dt.hour,
            local_weekday=pickup_dt.weekday(),
            pu_zone=pu_zone,
            do_zone=do_zone,
            store_and_fwd=saf if saf else "N",
            payment_type=payment_type,
            trip_distance=distance,
            duration_min=duration_min,
            speed_mph=speed_mph,
            log_speed=math.log(speed_mph),
            min_per_mile=duration_min / distance,
            fare_amount=fare,
            tip_amount=tip,
            total_amount=total,
            tip_share=tip_share,
            corridor=corridor,
            cohorts=cohorts,
            mta_period=classify_mta_period(pickup_dt, peak_cfg),
            is_holiday=local_date_str in holidays,
        )

        # E12: cross-cordon routed to R5 spillover, excluded from primary sharp DiD
        if is_saf_y:
            if corridor in ("INTRA_CBD", "INTRA_NON_CBD"):
                saf_extra_trips.append(trip)
            continue

        if corridor == "CROSS_CORDON":
            excl_counts["E12"] += 1
            cross_cordon_trips.append(trip)
            continue

        primary_trips.append(trip)

    # Build strict monotonic CONSORT attrition table
    raw_count = len(raw_records)
    attrition_rows: list[dict[str, Any]] = [
        {
            "step_order": 0,
            "rule_id": "RAW",
            "rule_name": "raw_input_records",
            "n_input": raw_count,
            "n_excluded": 0,
            "n_remaining": raw_count,
            "pct_excluded_of_input": 0.0,
            "pct_retained_of_raw": 100.0 if raw_count > 0 else 0.0,
        }
    ]
    running = raw_count
    for step_idx, (rid, rname) in enumerate(rule_meta, start=1):
        n_ex = excl_counts[rid]
        n_rem = running - n_ex
        attrition_rows.append(
            {
                "step_order": step_idx,
                "rule_id": rid,
                "rule_name": rname,
                "n_input": running,
                "n_excluded": n_ex,
                "n_remaining": n_rem,
                "pct_excluded_of_input": round((100.0 * n_ex / running) if running > 0 else 0.0, 4),
                "pct_retained_of_raw": round((100.0 * n_rem / raw_count) if raw_count > 0 else 0.0, 4),
            }
        )
        running = n_rem

    if running != len(primary_trips):
        raise AssertionError(
            f"Attrition conservation violation: running={running} != len(primary_trips)={len(primary_trips)}"
        )

    return ExclusionResult(
        primary_trips=primary_trips,
        cross_cordon_trips=cross_cordon_trips,
        saf_extra_trips=saf_extra_trips,
        attrition_rows=attrition_rows,
        raw_count=raw_count,
        retained_count=len(primary_trips),
        n_excluded_e13_s1=n_excluded_e13_s1,
    )
