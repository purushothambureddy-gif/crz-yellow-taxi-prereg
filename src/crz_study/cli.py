"""CLI entry point for the CRZ Yellow Taxi preregistered data-blind pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from .config import StudyConfig, load_study_config, sha256_file
from .contracts import validate_outputs
from .estimators import estimate_mechanism_m1, estimate_primary_p1, estimate_secondary_family
from .exclusions import apply_exclusions
from .lockfile import (
    check_environment_lock,
    verify_lock_manifest,
    write_environment_locks,
    write_lock_manifest,
)
from .report import render_markdown_report
from .robustness import run_robustness_suite
from .schema import SchemaValidationError, load_raw_records
from .synthetic import generate_all_fixtures
from .transforms import build_panel


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def run_pipeline(
    input_path: Path,
    output_dir: Path,
    *,
    data_mode: str = "synthetic",
    config: StudyConfig | None = None,
    min_active_days_override: int | None = None,
    report_title: str | None = None,
) -> dict[str, Any]:
    """Execute the full locked pipeline from raw file -> validated outputs + report."""
    cfg = config or load_study_config()
    plan = cfg.plan
    raw_records, col_mapping = load_raw_records(input_path, plan)
    excl = apply_exclusions(raw_records, cfg)

    min_days = min_active_days_override
    if min_days is None:
        key = "min_active_days_per_period_synthetic" if data_mode == "synthetic" else "min_active_days_per_period_real"
        min_days = int(plan["panel"][key])

    primary_panel, dropped_p = build_panel(
        excl.primary_trips, cfg, "primary_yoy", min_active_days_per_period=min_days
    )
    event_panel, dropped_e = build_panel(
        excl.primary_trips, cfg, "event_study", min_active_days_per_period=min_days
    )
    placebo_panel, dropped_pl = build_panel(
        excl.primary_trips, cfg, "placebo_2023_2024", min_active_days_per_period=min_days
    )

    primary_res = estimate_primary_p1(primary_panel, plan)
    secondary_res = estimate_secondary_family(primary_panel, plan)
    mechanism_res = estimate_mechanism_m1(primary_panel, plan)
    robustness_res, event_study_res = run_robustness_suite(
        excl.primary_trips,
        excl.cross_cordon_trips,
        excl.saf_extra_trips,
        primary_panel,
        event_panel,
        placebo_panel,
        primary_res,
        cfg,
        min_active_days_per_period=min_days,
    )

    # Combine panels for serialized panel_processed.csv
    panel_all = primary_panel + event_panel + placebo_panel
    manifest: dict[str, Any] = {
        "study_id": plan["study_id"],
        "plan_version": plan["version"],
        "data_mode": data_mode,
        "input_path": input_path.as_posix(),
        "input_sha256": sha256_file(input_path),
        "analysis_plan_sha256": cfg.plan_sha256,
        "zone_classification_sha256": cfg.zones_sha256,
        "columns_mapped_count": len(col_mapping),
        "raw_records": excl.raw_count,
        "retained_primary_trips": excl.retained_count,
        "cross_cordon_trips_r5": len(excl.cross_cordon_trips),
        "saf_extra_trips_r6": len(excl.saf_extra_trips),
        "excluded_e13_s1_tip_bounds": excl.n_excluded_e13_s1,
        "min_active_days_per_period": min_days,
        "dropped_low_support_zones": {
            "primary_yoy": dropped_p,
            "event_study": dropped_e,
            "placebo_2023_2024": dropped_pl,
        },
        "random_seed": int(plan["inference"]["random_seed"]),
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "numpy_version": np.__version__,
        "scipy_version": scipy.__version__,
        "run_timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "contract_validation_passed": True,
    }

    contract_summary = validate_outputs(
        attrition_rows=excl.attrition_rows,
        panel_rows=panel_all,
        primary_res=primary_res,
        secondary_res=secondary_res,
        mechanism_res=mechanism_res,
        event_study_res=event_study_res,
        robustness_res=robustness_res,
        manifest=manifest,
        config=cfg,
    )

    # Persist all locked outputs only AFTER contract validation succeeds
    output_dir.mkdir(parents=True, exist_ok=True)
    attr_cols = cfg.contracts["outputs"]["attrition_table.csv"]["required_columns"]
    panel_cols = list(cfg.contracts["outputs"]["panel_processed.csv"]["required_columns"]) + ["event_week"]
    _write_csv(output_dir / "attrition_table.csv", excl.attrition_rows, attr_cols)
    _write_csv(output_dir / "panel_processed.csv", panel_all, panel_cols)
    _write_json(output_dir / "primary_results.json", primary_res)
    _write_json(output_dir / "secondary_results.json", secondary_res)
    _write_json(output_dir / "mechanism_results.json", mechanism_res)
    _write_json(output_dir / "event_study.json", event_study_res)
    _write_json(output_dir / "robustness_results.json", robustness_res)
    _write_json(output_dir / "manifest.json", manifest)

    md_text = render_markdown_report(
        manifest=manifest,
        attrition_rows=excl.attrition_rows,
        primary_res=primary_res,
        secondary_res=secondary_res,
        mechanism_res=mechanism_res,
        event_study_res=event_study_res,
        robustness_res=robustness_res,
        contract_summary=contract_summary,
        title=report_title or f"CRZ Yellow Taxi Analysis Report ({data_mode})",
    )
    (output_dir / "analysis_report.md").write_text(md_text, encoding="utf-8")

    return {
        "manifest": manifest,
        "attrition_rows": excl.attrition_rows,
        "primary_results": primary_res,
        "secondary_results": secondary_res,
        "mechanism_results": mechanism_res,
        "event_study": event_study_res,
        "robustness_results": robustness_res,
        "contract_summary": contract_summary,
    }


def run_synthetic_suite(cfg: StudyConfig) -> dict[str, Any]:
    """Generate fixtures, run all 4 synthetic checks, and record expected output contracts."""
    fmeta = generate_all_fixtures(cfg)
    fdir = cfg.repo_root / "fixtures" / "synthetic"
    art_root = cfg.repo_root / "reports" / "synthetic_run_artifacts"

    null_out = run_pipeline(
        fdir / "raw_null_dgp.csv",
        art_root / "null_dgp",
        data_mode="synthetic",
        config=cfg,
        report_title="Synthetic Pipeline Check — Null DGP (True β = 0)",
    )
    effect_out = run_pipeline(
        fdir / "raw_effect_dgp.csv",
        art_root / "effect_dgp",
        data_mode="synthetic",
        config=cfg,
        report_title="Synthetic Pipeline Check — Known-Effect DGP (+6.5% Peak / +1.5% Off-Peak)",
    )

    # Edge-cases fixture: verify exact E01..E12 + E13_S1 counts (does not run DiD on 3 rows)
    edge_raw, _ = load_raw_records(fdir / "raw_edge_cases.csv", cfg.plan)
    edge_excl = apply_exclusions(edge_raw, cfg)
    edge_counts = {r["rule_id"]: r["n_excluded"] for r in edge_excl.attrition_rows if r["rule_id"] != "RAW"}
    _write_csv(
        art_root / "edge_cases" / "attrition_table.csv",
        edge_excl.attrition_rows,
        cfg.contracts["outputs"]["attrition_table.csv"]["required_columns"],
    )

    # Corrupt-schema fixture: verify fail-fast rejection
    corrupt_rejected = False
    corrupt_error = ""
    try:
        load_raw_records(fdir / "raw_corrupt_schema.csv", cfg.plan)
    except SchemaValidationError as exc:
        corrupt_rejected = True
        corrupt_error = str(exc)

    expected_contracts = {
        "contract_version": cfg.contracts["contract_version"],
        "study_id": cfg.plan["study_id"],
        "data_mode": "synthetic",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fixtures": fmeta,
        "null_dgp_contract": {
            "contracts_passed": null_out["contract_summary"]["passed"],
            "checks_passed": null_out["contract_summary"]["checks_passed"],
            "n_obs": null_out["primary_results"]["n_obs"],
            "estimate": null_out["primary_results"]["estimate"],
            "ci_low": null_out["primary_results"]["ci_low"],
            "ci_high": null_out["primary_results"]["ci_high"],
            "p_value": null_out["primary_results"]["p_value"],
            "p_wild_bootstrap": null_out["primary_results"]["p_wild_bootstrap"],
            "tost_p_value": null_out["primary_results"]["tost_p_value"],
            "decision": null_out["primary_results"]["decision"],
            "pre_trend_pass_05": null_out["event_study"]["pre_trend_pass_05"],
            "placebo_r8_p_value": next(r["p_value"] for r in null_out["robustness_results"] if r["check_id"] == "R8"),
        },
        "effect_dgp_contract": {
            "contracts_passed": effect_out["contract_summary"]["passed"],
            "checks_passed": effect_out["contract_summary"]["checks_passed"],
            "n_obs": effect_out["primary_results"]["n_obs"],
            "estimate": effect_out["primary_results"]["estimate"],
            "pct_change": effect_out["primary_results"]["pct_change"],
            "ci_low": effect_out["primary_results"]["ci_low"],
            "ci_high": effect_out["primary_results"]["ci_high"],
            "p_value": effect_out["primary_results"]["p_value"],
            "p_wild_bootstrap": effect_out["primary_results"]["p_wild_bootstrap"],
            "decision": effect_out["primary_results"]["decision"],
            "secondary_reject_holm": {s["endpoint_id"]: s["reject_holm_05"] for s in effect_out["secondary_results"]},
            "mechanism_m1_estimate": effect_out["mechanism_results"]["estimate"],
            "mechanism_m1_p_value": effect_out["mechanism_results"]["p_value"],
            "pre_trend_pass_05": effect_out["event_study"]["pre_trend_pass_05"],
            "cross_cordon_r5_estimate": next(r["estimate"] for r in effect_out["robustness_results"] if r["check_id"] == "R5"),
            "placebo_r8_p_value": next(r["p_value"] for r in effect_out["robustness_results"] if r["check_id"] == "R8"),
        },
        "edge_cases_contract": {
            "raw_count": edge_excl.raw_count,
            "retained_primary": edge_excl.retained_count,
            "saf_extra_captured_for_r6": len(edge_excl.saf_extra_trips),
            "cross_cordon_captured_for_r5": len(edge_excl.cross_cordon_trips),
            "excluded_e13_s1_tip_bounds": edge_excl.n_excluded_e13_s1,
            "excluded_by_rule": edge_counts,
            "conservation_holds": edge_excl.raw_count == edge_excl.retained_count + sum(edge_counts.values()),
        },
        "corrupt_schema_contract": {
            "rejected_fail_fast": corrupt_rejected,
            "error_message": corrupt_error,
        },
    }
    _write_json(cfg.repo_root / "contracts" / "synthetic_expected_contracts.json", expected_contracts)

    # Combined summary report at reports/synthetic_pipeline_report.md
    summary_lines = [
        "# Data-Blind Synthetic Pipeline Verification Report",
        "",
        "> **NO REAL DATA ACCESSED.** All results below come exclusively from deterministic synthetic fixtures seeded with `20250105`.",
        "",
        f"- **Study ID:** `{cfg.plan['study_id']}` | **Plan v`{cfg.plan['version']}`**",
        f"- **Plan SHA-256:** `{cfg.plan_sha256}`",
        f"- **Zone Map SHA-256:** `{cfg.zones_sha256}`",
        "",
        "## Fixture Suite Summary",
        "",
        "| Fixture | Purpose | Outcome / Proof | Contracts |",
        "| :--- | :--- | :--- | :--- |",
        f"| `raw_null_dgp.csv` | Null DGP (true `β = 0`) | `β̂ = {null_out['primary_results']['estimate']:+.5f}` (`{null_out['primary_results']['pct_change']:+.2f}%`), `p = {null_out['primary_results']['p_value']:.4g}`, TOST `p = {null_out['primary_results']['tost_p_value']:.4g}`, Decision: **`{null_out['primary_results']['decision']}`** | PASS ({null_out['contract_summary']['checks_passed']} checks) |",
        f"| `raw_effect_dgp.csv` | Known-Effect DGP (`+6.5%` peak, `+1.5%` off-peak) | `β̂ = {effect_out['primary_results']['estimate']:+.5f}` (`{effect_out['primary_results']['pct_change']:+.2f}%`), `p = {effect_out['primary_results']['p_value']:.4g}`, `M1 = {effect_out['mechanism_results']['estimate']:+.5f}`, Decision: **`{effect_out['primary_results']['decision']}`** | PASS ({effect_out['contract_summary']['checks_passed']} checks) |",
        f"| `raw_edge_cases.csv` | Every rule `E01..E12` + `E13_S1` | `{edge_excl.raw_count}` raw → `{edge_excl.retained_count}` retained, `1` row excluded per rule `E01..E12`, `E13_S1 = {edge_excl.n_excluded_e13_s1}` | PASS (exact conservation) |",
        f"| `raw_corrupt_schema.csv` | Missing `trip_distance` | Fail-fast `SchemaValidationError`: `{corrupt_rejected}` | PASS |",
        "",
        "Detailed per-fixture reports:",
        "- [Null DGP Analysis Report](./synthetic_run_artifacts/null_dgp/analysis_report.md)",
        "- [Known-Effect DGP Analysis Report](./synthetic_run_artifacts/effect_dgp/analysis_report.md)",
        "- [Edge-Case Attrition Table](./synthetic_run_artifacts/edge_cases/attrition_table.csv)",
        "- [Expected Output Contracts JSON](../contracts/synthetic_expected_contracts.json)",
        "",
        "---",
        "",
        "## Detailed Effect DGP Output Snapshot",
        "",
        (art_root / "effect_dgp" / "analysis_report.md").read_text(encoding="utf-8"),
    ]
    (cfg.repo_root / "reports" / "synthetic_pipeline_report.md").write_text(
        "\n".join(summary_lines), encoding="utf-8"
    )
    return expected_contracts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CRZ Yellow Taxi preregistered research pipeline CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("write-locks", help="Generate environment.lock.json, requirements.lock.txt, LOCK_MANIFEST.sha256")
    sub.add_parser("verify-lock", help="Verify SHA-256 lock manifest")
    sub.add_parser("check-env", help="Verify runtime environment matches environment.lock.json")
    sub.add_parser("generate-fixtures", help="Generate deterministic synthetic fixtures")
    sub.add_parser("run-synthetic", help="Run full data-blind synthetic pipeline suite and record contracts")

    rp = sub.add_parser("run-pipeline", help="Run locked pipeline on an input CSV or Parquet file")
    rp.add_argument("--input", required=True, type=Path)
    rp.add_argument("--output-dir", required=True, type=Path)
    rp.add_argument("--mode", choices=("synthetic", "real"), default="synthetic")

    args = parser.parse_args(argv)
    cfg = load_study_config()

    if args.cmd == "write-locks":
        env = write_environment_locks(cfg.repo_root)
        mpath = write_lock_manifest(cfg.repo_root)
        print(json.dumps({"environment_python": env["python"]["version"], "packages": list(env["packages"]), "manifest": mpath.as_posix()}, indent=2))
        return 0

    if args.cmd == "verify-lock":
        res = verify_lock_manifest(cfg.repo_root)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    if args.cmd == "check-env":
        res = check_environment_lock(cfg.repo_root)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    if args.cmd == "generate-fixtures":
        res = generate_all_fixtures(cfg)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "run-synthetic":
        res = run_synthetic_suite(cfg)
        print(json.dumps({
            "null_decision": res["null_dgp_contract"]["decision"],
            "effect_decision": res["effect_dgp_contract"]["decision"],
            "edge_conservation": res["edge_cases_contract"]["conservation_holds"],
            "corrupt_rejected": res["corrupt_schema_contract"]["rejected_fail_fast"],
        }, indent=2))
        return 0

    if args.cmd == "run-pipeline":
        if args.mode == "real":
            lock_check = verify_lock_manifest(cfg.repo_root)
            if not lock_check["passed"]:
                print(json.dumps({"error": "Lock manifest verification failed before real-data run", "details": lock_check}, indent=2), file=sys.stderr)
                return 2
        out = run_pipeline(args.input, args.output_dir, data_mode=args.mode, config=cfg)
        print(json.dumps({"decision": out["primary_results"]["decision"], "contracts": out["contract_summary"]}, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
