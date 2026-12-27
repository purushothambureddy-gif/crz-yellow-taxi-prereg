"""Strict output contract validator enforced on every pipeline execution."""

from __future__ import annotations

import math
import re
from typing import Any

from .config import StudyConfig


class ContractViolationError(AssertionError):
    """Raised when one or more output contract invariants fail."""


_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _is_finite(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def validate_outputs(
    *,
    attrition_rows: list[dict[str, Any]],
    panel_rows: list[dict[str, Any]],
    primary_res: dict[str, Any],
    secondary_res: list[dict[str, Any]],
    mechanism_res: dict[str, Any],
    event_study_res: dict[str, Any] | None,
    robustness_res: list[dict[str, Any]],
    manifest: dict[str, Any],
    config: StudyConfig,
) -> dict[str, Any]:
    """Validate all artifacts against contracts/output_contracts.json.

    Raises ContractViolationError on any failure; returns structured summary dict.
    """
    spec = config.contracts["outputs"]
    errors: list[str] = []
    checks_passed = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal checks_passed
        if cond:
            checks_passed += 1
        else:
            errors.append(msg)

    # 1. attrition_table.csv
    a_spec = spec["attrition_table.csv"]
    expected_rules = a_spec["exact_rule_order"]
    check([r["rule_id"] for r in attrition_rows] == expected_rules, "attrition rule order mismatch")
    for col in a_spec["required_columns"]:
        check(all(col in r for r in attrition_rows), f"attrition missing column {col}")
    if attrition_rows:
        raw_n = int(attrition_rows[0]["n_input"])
        excl_sum = 0
        for i, r in enumerate(attrition_rows):
            check(
                int(r["n_input"]) == int(r["n_excluded"]) + int(r["n_remaining"]),
                f"attrition conservation broken at {r['rule_id']}",
            )
            excl_sum += int(r["n_excluded"])
            if i > 0:
                prev_rem = int(attrition_rows[i - 1]["n_remaining"])
                check(int(r["n_input"]) == prev_rem, f"attrition chain broken at {r['rule_id']}")
                check(int(r["n_remaining"]) <= prev_rem, f"attrition non-monotonic at {r['rule_id']}")
        check(raw_n == int(attrition_rows[-1]["n_remaining"]) + excl_sum, "attrition global conservation broken")

    # 2. panel_processed.csv
    p_spec = spec["panel_processed.csv"]
    seen_keys: set[tuple[Any, ...]] = set()
    forbidden_zones = config.boundary_buffer_ids | config.excluded_special_ids
    dup_count = 0
    bad_zone = 0
    bad_nulls = 0
    bad_counts = 0
    bad_log1p = 0
    for r in panel_rows:
        key = tuple(r[k] for k in p_spec["unique_key"])
        if key in seen_keys:
            dup_count += 1
        seen_keys.add(key)
        if int(r["PULocationID"]) in forbidden_zones:
            bad_zone += 1
        nt = int(r["n_trips"])
        nc = int(r["n_card_trips"])
        if nt < 0 or nc < 0 or nc > nt:
            bad_counts += 1
        if (nt == 0) != (r["mean_log_speed"] == ""):
            bad_nulls += 1
        if (nc == 0) != (r["mean_tip_share"] == ""):
            bad_nulls += 1
        if abs(float(r["log1p_n_trips"]) - math.log1p(nt)) > 1e-8:
            bad_log1p += 1
    check(dup_count == 0, f"panel has {dup_count} duplicate unique keys")
    check(bad_zone == 0, f"panel contains {bad_zone} forbidden buffer/special zone rows")
    check(bad_counts == 0, f"panel has {bad_counts} invalid trip/card count rows")
    check(bad_nulls == 0, f"panel has {bad_nulls} null-vs-zero invariant violations")
    check(bad_log1p == 0, f"panel has {bad_log1p} log1p_n_trips mismatch rows")

    # 3. primary_results.json
    pr_spec = spec["primary_results.json"]
    for key in pr_spec["required_keys"]:
        check(key in primary_res, f"primary_results missing key {key}")
    check(primary_res.get("endpoint_id") == "P1", "primary_results endpoint_id != P1")
    check(
        primary_res.get("df") == primary_res.get("n_clusters_zone", -1) - 1,
        "primary_results df != n_clusters_zone - 1",
    )
    check(
        _is_finite(primary_res.get("estimate"))
        and _is_finite(primary_res.get("ci_low"))
        and _is_finite(primary_res.get("ci_high"))
        and float(primary_res["ci_low"]) <= float(primary_res["estimate"]) <= float(primary_res["ci_high"]),
        "primary_results CI ordering violated",
    )
    for pk in ("p_value", "p_wild_bootstrap", "tost_p_value"):
        val = primary_res.get(pk)
        check(_is_finite(val) and 0.0 <= float(val) <= 1.0, f"primary_results {pk} out of [0,1]")
    check(
        abs(float(primary_res["tost_p_value"]) - max(float(primary_res["tost_p_lower"]), float(primary_res["tost_p_upper"]))) < 1e-12,
        "primary_results tost_p_value != max(lower, upper)",
    )
    check(float(primary_res.get("se_cr1", 0)) > 0.0 and float(primary_res.get("mde_80", 0)) > 0.0, "primary SE/MDE non-positive")
    check(float(primary_res.get("fwl_max_residual", 1.0)) < 1e-10, "primary FWL residual >= 1e-10")
    check(primary_res.get("decision") in pr_spec["decision_enum"], f"invalid decision enum: {primary_res.get('decision')}")

    # 4. secondary_results.json
    s_spec = spec["secondary_results.json"]
    check([x["endpoint_id"] for x in secondary_res] == s_spec["required_endpoint_ids"], "secondary endpoint IDs mismatch")
    for item in secondary_res:
        for k in s_spec["required_item_keys"]:
            check(k in item, f"secondary {item.get('endpoint_id')} missing key {k}")
        check(
            0.0 <= float(item["p_holm"]) <= 1.0 and float(item["p_holm"]) + 1e-12 >= float(item["p_value"]),
            f"secondary {item.get('endpoint_id')} Holm monotonicity violated",
        )

    # 5. mechanism_results.json
    m_spec = spec["mechanism_results.json"]
    for k in m_spec["required_keys"]:
        check(k in mechanism_res, f"mechanism_results missing key {k}")
    check(mechanism_res.get("endpoint_id") == "M1", "mechanism endpoint_id != M1")
    check(
        float(mechanism_res["ci_low"]) <= float(mechanism_res["estimate"]) <= float(mechanism_res["ci_high"]),
        "mechanism CI ordering violated",
    )
    check(0.0 <= float(mechanism_res["p_value"]) <= 1.0, "mechanism p_value out of [0,1]")

    # 6. event_study.json (required when event study ran)
    if event_study_res is not None:
        es_spec = spec["event_study.json"]
        for k in es_spec["required_keys"]:
            check(k in event_study_res, f"event_study missing key {k}")
        check(event_study_res.get("reference_event_week") == -1, "event_study reference week != -1")
        ref_rows = [c for c in event_study_res["coefficients"] if c["event_week"] == -1]
        check(
            len(ref_rows) == 1 and ref_rows[0]["estimate"] == 0.0 and ref_rows[0]["se_cr1"] == 0.0,
            "event_study reference week normalization violated",
        )
        check(float(event_study_res["pre_trend_wald_stat"]) >= 0.0, "event_study negative Wald stat")
        check(0.0 <= float(event_study_res["pre_trend_p_value"]) <= 1.0, "event_study pre_trend_p_value out of [0,1]")

    # 7. robustness_results.json
    r_spec = spec["robustness_results.json"]
    check([r["check_id"] for r in robustness_res] == r_spec["required_ids"], "robustness IDs mismatch")
    for r in robustness_res:
        check(r["status"] in r_spec["status_enum"], f"robustness {r['check_id']} invalid status")
        if r["status"] == "OK":
            check(
                _is_finite(r["estimate"]) and _is_finite(r["se_cr1"]) and 0.0 <= float(r["p_value"]) <= 1.0,
                f"robustness {r['check_id']} invalid numeric outputs",
            )
            check(isinstance(r.get("concordance_with_primary"), bool), f"robustness {r['check_id']} missing concordance bool")

    # 8. manifest.json
    mf_spec = spec["manifest.json"]
    for k in mf_spec["required_keys"]:
        check(k in manifest, f"manifest missing key {k}")
    check(manifest.get("data_mode") in mf_spec["data_mode_enum"], "manifest invalid data_mode")
    for hk in ("input_sha256", "analysis_plan_sha256", "zone_classification_sha256"):
        check(bool(_HEX64.match(str(manifest.get(hk, "")))), f"manifest invalid SHA-256 for {hk}")

    if errors:
        raise ContractViolationError(f"Output contract failed ({len(errors)} violations): " + "; ".join(errors))

    return {
        "passed": True,
        "checks_passed": checks_passed,
        "errors": [],
        "artifact_counts": {
            "attrition_rows": len(attrition_rows),
            "panel_rows": len(panel_rows),
            "secondary_endpoints": len(secondary_res),
            "robustness_checks": len(robustness_res),
            "event_study_present": event_study_res is not None,
        },
    }
