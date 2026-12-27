"""Markdown report renderer for pipeline outputs (synthetic and real runs)."""

from __future__ import annotations

from typing import Any


def render_markdown_report(
    *,
    manifest: dict[str, Any],
    attrition_rows: list[dict[str, Any]],
    primary_res: dict[str, Any],
    secondary_res: list[dict[str, Any]],
    mechanism_res: dict[str, Any],
    event_study_res: dict[str, Any] | None,
    robustness_res: list[dict[str, Any]],
    contract_summary: dict[str, Any],
    title: str = "CRZ Yellow Taxi Analysis Report",
) -> str:
    mode_banner = (
        "> **SYNTHETIC DATA-BLIND PIPELINE CHECK** — Outputs below are computed strictly from synthetic fixtures. "
        "Zero real NYC TLC trip records were accessed or analyzed."
        if manifest["data_mode"] == "synthetic"
        else "> **CONFIRMATORY REAL-DATA RUN** — Executed against locked preregistration plan."
    )

    lines = [
        f"# {title}",
        "",
        mode_banner,
        "",
        f"- **Study ID:** `{manifest['study_id']}` (plan v`{manifest['plan_version']}`)",
        f"- **Input:** `{manifest['input_path']}` (SHA-256: `{manifest['input_sha256'][:16]}…`)",
        f"- **Plan SHA-256:** `{manifest['analysis_plan_sha256'][:16]}…`",
        f"- **Zone Map SHA-256:** `{manifest['zone_classification_sha256'][:16]}…`",
        f"- **Seed:** `{manifest['random_seed']}` | **Contracts Passed:** `{contract_summary['passed']}` ({contract_summary['checks_passed']} checks)",
        "",
        "## 1. CONSORT Attrition Table",
        "",
        "| Step | Rule ID | Rule Name | Input | Excluded | Remaining | % Excluded | % Retained of Raw |",
        "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in attrition_rows:
        lines.append(
            f"| {r['step_order']} | `{r['rule_id']}` | {r['rule_name']} | "
            f"{r['n_input']} | {r['n_excluded']} | {r['n_remaining']} | "
            f"{r['pct_excluded_of_input']:.2f}% | {r['pct_retained_of_raw']:.2f}% |"
        )

    lines += [
        "",
        "## 2. Primary Confirmatory Endpoint (`P1`: Mean Log Speed)",
        "",
        f"- **Estimate (log mph):** `{primary_res['estimate']:+.6f}` (95% CI: `[{primary_res['ci_low']:+.6f}, {primary_res['ci_high']:+.6f}]`)",
        f"- **Percent Speed Change:** `{primary_res['pct_change']:+.3f}%` (95% CI: `[{primary_res['pct_change_ci_low']:+.3f}%, {primary_res['pct_change_ci_high']:+.3f}%]`)",
        f"- **Implied Speed Shift:** `{primary_res['implied_mph_change']:+.4f} mph` (from baseline CBD geom. mean `{primary_res['baseline_cbd_geom_mean_mph']:.3f} mph`)",
        f"- **Standardized Effect:** `{primary_res['standardized_effect_sd']:+.4f} SD`",
        f"- **SEs:** CR1 = `{primary_res['se_cr1']:.6f}` | CGM 2-way = `{primary_res['se_two_way']:.6f}`",
        f"- **p-values:** t-CR1 (`df={primary_res['df']}`) = `{primary_res['p_value']:.4g}` | WCR Bootstrap = `{primary_res['p_wild_bootstrap']:.4g}` | TOST (`±2%`) = `{primary_res['tost_p_value']:.4g}`",
        f"- **MDE (80% power, α=0.05):** `{primary_res['mde_80']:.6f}` log points | **N obs:** `{primary_res['n_obs']}` | **Clusters:** `{primary_res['n_clusters_zone']}` zones, `{primary_res['n_clusters_date']}` dates",
        f"- **Pre-Registered Decision:** **`{primary_res['decision']}`**",
        "",
        "## 3. Secondary Endpoints (`S1–S3`, Holm-Bonferroni FWER ≤ 0.05)",
        "",
        "| ID | Outcome | Estimate | SE (CR1) | p (raw) | p (Holm) | Reject (0.05) | Std. Effect (SD) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: |",
    ]
    for s in secondary_res:
        lines.append(
            f"| `{s['endpoint_id']}` | `{s['outcome_column']}` | {s['estimate']:+.6f} | "
            f"{s['se_cr1']:.6f} | {s['p_value']:.4g} | {s['p_holm']:.4g} | "
            f"{s['reject_holm_05']} | {s['standardized_effect_sd']:+.4f} |"
        )

    lines += [
        "",
        "## 4. Mechanism Test (`M1`: `CBD × Post × Peak`)",
        "",
        f"- **Off-peak DiD base (`CBD × Post`):** `{mechanism_res['offpeak_did_estimate']:+.6f}`",
        f"- **Peak incremental DDD (`CBD × Post × Peak`):** `{mechanism_res['estimate']:+.6f}` (95% CI: `[{mechanism_res['ci_low']:+.6f}, {mechanism_res['ci_high']:+.6f}]`, `p = {mechanism_res['p_value']:.4g}`, `{mechanism_res['pct_diff_peak_vs_offpeak']:+.3f}%`)",
        "",
    ]

    if event_study_res is not None:
        lines += [
            "## 5. Event Study & Parallel Pre-Trends (`R7`)",
            "",
            f"- **Pre-trend Joint Wald Test (`k = -6..-2`, ref `k = -1`):** `Wald = {event_study_res['pre_trend_wald_stat']:.4f}`, `df = {event_study_res['pre_trend_df']}`, `p = {event_study_res['pre_trend_p_value']:.4g}` (`pass = {event_study_res['pre_trend_pass_05']}`)",
            "",
            "| Event Week `k` | Estimate | SE (CR1) | 95% CI Low | 95% CI High | p-value |",
            "| ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for c in event_study_res["coefficients"]:
            tag = " (ref)" if c["is_reference"] else ""
            lines.append(
                f"| `{c['event_week']}`{tag} | {c['estimate']:+.6f} | {c['se_cr1']:.6f} | "
                f"{c['ci_low']:+.6f} | {c['ci_high']:+.6f} | {c['p_value']:.4g} |"
            )
        lines.append("")

    lines += [
        "## 6. Robustness & Falsification Checks (`R1–R8`)",
        "",
        "| ID | Check | Status | Estimate | SE (CR1) | p-value | Concordant |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | :--- |",
    ]
    for r in robustness_res:
        if r["status"] == "OK":
            lines.append(
                f"| `{r['check_id']}` | `{r['name']}` | `{r['status']}` | "
                f"{r['estimate']:+.6f} | {r['se_cr1']:.6f} | {r['p_value']:.4g} | {r['concordance_with_primary']} |"
            )
        else:
            lines.append(f"| `{r['check_id']}` | `{r['name']}` | `{r['status']}` | — | — | — | — |")

    lines.append("")
    return "\n".join(lines)
