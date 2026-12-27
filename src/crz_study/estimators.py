"""Exact weighted TWFE (FWL), cluster-robust SEs, WCR bootstrap, TOST, MDE, Holm, and Event Study."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats


def _encode_groups(values: list[Any]) -> tuple[np.ndarray, int]:
    mapping: dict[Any, int] = {}
    codes = np.empty(len(values), dtype=np.int64)
    for idx, val in enumerate(values):
        code = mapping.get(val)
        if code is None:
            code = len(mapping)
            mapping[val] = code
        codes[idx] = code
    return codes, len(mapping)


def _count_connected_components(g1: np.ndarray, n1: int, g2: np.ndarray, n2: int) -> int:
    """Count connected components in bipartite FE graph (union-find)."""
    parent = list(range(n1 + n2))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for a, b in zip(g1.tolist(), g2.tolist()):
        union(a, n1 + b)

    roots = {find(i) for i in range(n1 + n2)}
    return len(roots)


def _weighted_demean_matrix(
    arr: np.ndarray,
    weights: np.ndarray,
    g1: np.ndarray,
    n1: int,
    g2: np.ndarray,
    n2: int,
    tol: float = 1e-12,
    max_iter: int = 1000,
) -> tuple[np.ndarray, int, float]:
    """Apply exact weighted Frisch-Waugh-Lovell alternating projections for 2 fixed effects."""
    out = arr.astype(np.float64, copy=True)
    if out.ndim == 1:
        out = out[:, None]
    w = weights.astype(np.float64)

    w_sum1 = np.bincount(g1, weights=w, minlength=n1)
    w_sum2 = np.bincount(g2, weights=w, minlength=n2)
    safe_w1 = np.where(w_sum1 > 0.0, w_sum1, 1.0)
    safe_w2 = np.where(w_sum2 > 0.0, w_sum2, 1.0)

    n_cols = out.shape[1]
    iters = 0
    max_delta = float("inf")
    for it in range(1, max_iter + 1):
        iters = it
        prev = out.copy()
        for c in range(n_cols):
            col = out[:, c]
            m1 = np.bincount(g1, weights=w * col, minlength=n1) / safe_w1
            col = col - m1[g1]
            m2 = np.bincount(g2, weights=w * col, minlength=n2) / safe_w2
            col = col - m2[g2]
            out[:, c] = col
        max_delta = float(np.max(np.abs(out - prev)))
        if max_delta < tol:
            break

    # Measure residual weighted group mean leakage
    max_resid = 0.0
    for c in range(n_cols):
        col = out[:, c]
        m1 = np.bincount(g1, weights=w * col, minlength=n1) / safe_w1
        m2 = np.bincount(g2, weights=w * col, minlength=n2) / safe_w2
        max_resid = max(max_resid, float(np.max(np.abs(m1))), float(np.max(np.abs(m2))))

    return out, iters, max_resid


def _cluster_meat(X_tilde: np.ndarray, weighted_e: np.ndarray, g_codes: np.ndarray, n_g: int) -> np.ndarray:
    k = X_tilde.shape[1]
    scores = np.zeros((n_g, k), dtype=np.float64)
    contrib = X_tilde * weighted_e[:, None]
    np.add.at(scores, g_codes, contrib)
    return scores.T @ scores


@dataclass
class TWFEResult:
    beta: np.ndarray
    vcov_cr1: np.ndarray
    vcov_two_way: np.ndarray
    se_cr1: np.ndarray
    se_two_way: np.ndarray
    n_obs: int
    n_clusters_zone: int
    n_clusters_date: int
    df: int
    fwl_iterations: int
    fwl_max_residual: float
    X_tilde: np.ndarray
    y_tilde: np.ndarray
    residuals: np.ndarray
    weights: np.ndarray
    bread: np.ndarray
    zone_codes: np.ndarray
    dof_factor: float


def fit_weighted_twfe(
    y: np.ndarray,
    X: np.ndarray,
    weights: np.ndarray,
    fe1_keys: list[Any],
    fe2_keys: list[Any],
    cluster_zone_keys: list[Any],
    cluster_date_keys: list[Any],
    *,
    tol: float = 1e-12,
    max_iter: int = 1000,
) -> TWFEResult:
    """Fit exact weighted Two-Way Fixed Effects via FWL with CR1 and CGM two-way SEs."""
    n = len(y)
    if X.ndim == 1:
        X = X[:, None]
    k = X.shape[1]
    if n <= k + 2:
        raise ValueError(f"Insufficient observations (n={n}) for k={k} regressors")

    g1, n1 = _encode_groups(fe1_keys)
    g2, n2 = _encode_groups(fe2_keys)
    cz, gz = _encode_groups(cluster_zone_keys)
    cd, gd = _encode_groups(cluster_date_keys)
    if gz < 2:
        raise ValueError(f"Need at least 2 zone clusters for CR1 inference, got {gz}")

    comp = _count_connected_components(g1, n1, g2, n2)
    absorbed_fe_df = n1 + n2 - comp

    stacked = np.column_stack([y.astype(np.float64), X.astype(np.float64)])
    demeaned, iters, max_resid = _weighted_demean_matrix(
        stacked, weights, g1, n1, g2, n2, tol=tol, max_iter=max_iter
    )
    y_tilde = demeaned[:, 0]
    X_tilde = demeaned[:, 1:]
    w = weights.astype(np.float64)

    xtwx = X_tilde.T @ (X_tilde * w[:, None])
    xtwy = X_tilde.T @ (w * y_tilde)
    rank = int(np.linalg.matrix_rank(xtwx))
    if rank < k:
        raise ValueError(f"Design matrix is rank-deficient after FE projection: rank={rank} < k={k}")
    bread = np.linalg.inv(xtwx)
    beta = bread @ xtwy
    resid = y_tilde - X_tilde @ beta
    weighted_e = w * resid

    denom_dof = max(n - absorbed_fe_df - k, 1)
    dof_z = (gz / (gz - 1.0)) * ((n - 1.0) / denom_dof)
    meat_z = _cluster_meat(X_tilde, weighted_e, cz, gz)
    vcov_cr1 = dof_z * (bread @ meat_z @ bread)

    # Two-way Cameron-Gelbach-Miller (zone + date - zone*date)
    if gd >= 2:
        dof_d = (gd / (gd - 1.0)) * ((n - 1.0) / denom_dof)
        meat_d = _cluster_meat(X_tilde, weighted_e, cd, gd)
        vcov_d = dof_d * (bread @ meat_d @ bread)

        inter_keys = list(zip(cz.tolist(), cd.tolist()))
        ci, gi = _encode_groups(inter_keys)
        dof_i = (gi / max(gi - 1.0, 1.0)) * ((n - 1.0) / denom_dof)
        meat_i = _cluster_meat(X_tilde, weighted_e, ci, gi)
        vcov_i = dof_i * (bread @ meat_i @ bread)
        vcov_two = vcov_cr1 + vcov_d - vcov_i
        # Ensure non-negative diagonal entries if finite-sample CGM subtraction dips below 0
        diag_two = np.maximum(np.diag(vcov_two), np.diag(vcov_cr1) * 1e-12)
        se_two = np.sqrt(diag_two)
    else:
        vcov_two = vcov_cr1.copy()
        se_two = np.sqrt(np.maximum(np.diag(vcov_cr1), 0.0))

    se_cr1 = np.sqrt(np.maximum(np.diag(vcov_cr1), 0.0))

    return TWFEResult(
        beta=beta,
        vcov_cr1=vcov_cr1,
        vcov_two_way=vcov_two,
        se_cr1=se_cr1,
        se_two_way=se_two,
        n_obs=n,
        n_clusters_zone=gz,
        n_clusters_date=gd,
        df=gz - 1,
        fwl_iterations=iters,
        fwl_max_residual=max_resid,
        X_tilde=X_tilde,
        y_tilde=y_tilde,
        residuals=resid,
        weights=w,
        bread=bread,
        zone_codes=cz,
        dof_factor=dof_z,
    )


def wild_cluster_bootstrap_pvalue(
    fit: TWFEResult,
    coef_idx: int = 0,
    *,
    reps: int = 999,
    seed: int = 20250105,
) -> float:
    """Fast restricted Rademacher Wild Cluster Bootstrap p-value for H0: beta[coef_idx] = 0.

    Uses cluster-level score decomposition (exact for single-regressor TWFE and
    restricted score bootstrap approximation for multi-regressor TWFE).
    """
    t_obs = float(fit.beta[coef_idx] / fit.se_cr1[coef_idx]) if fit.se_cr1[coef_idx] > 0 else 0.0
    gz = fit.n_clusters_zone

    # Under H0 for single regressor, restricted residual is y_tilde itself
    if fit.X_tilde.shape[1] == 1:
        r0 = fit.y_tilde
    else:
        mask = np.ones(fit.X_tilde.shape[1], dtype=bool)
        mask[coef_idx] = False
        Xr = fit.X_tilde[:, mask]
        wr = fit.weights
        br = np.linalg.lstsq(Xr.T @ (Xr * wr[:, None]), Xr.T @ (wr * fit.y_tilde), rcond=None)[0]
        r0 = fit.y_tilde - Xr @ br

    # Score vector for coef_idx: c_vec_i = (bread[coef_idx, :] @ X_tilde_i) * w_i * r0_i
    proj_x = fit.X_tilde @ fit.bread[coef_idx, :]  # length n
    obs_score = proj_x * fit.weights * r0
    g_scores = np.bincount(fit.zone_codes, weights=obs_score, minlength=gz)

    rng = np.random.default_rng(seed)
    weights_rad = rng.choice(np.array([-1.0, 1.0]), size=(reps, gz))
    boot_beta = weights_rad @ g_scores
    # Studentized variance under H0: sum_g (nu_g * g_scores - boot_beta / gz)^2 * dof_factor
    centered = weights_rad * g_scores[None, :] - (boot_beta[:, None] / gz)
    boot_var = np.maximum(fit.dof_factor * np.sum(centered * centered, axis=1), 1e-24)
    boot_t = boot_beta / np.sqrt(boot_var)

    exceed = int(np.sum(np.abs(boot_t) >= abs(t_obs)))
    return float((exceed + 1) / (reps + 1))


def classify_decision(
    *,
    p_value: float,
    ci_low: float,
    ci_high: float,
    tost_p_value: float,
    sesoi_log: float,
    alpha: float = 0.05,
    tost_alpha: float = 0.05,
) -> str:
    """Apply the locked 4-cell falsification decision matrix."""
    if p_value < alpha:
        if ci_low > sesoi_log or ci_high < -sesoi_log:
            return "SUBSTANTIVE_EFFECT"
        return "STATISTICALLY_NONZERO_AMBIGUOUS"
    if tost_p_value < tost_alpha:
        return "EQUIVALENT_TO_NULL"
    return "INCONCLUSIVE"


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Compute step-down Holm-Bonferroni adjusted p-values."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        scaled = min(1.0, p_values[idx] * (m - rank))
        running_max = max(running_max, scaled)
        adjusted[idx] = running_max
    return adjusted


def _filter_active(rows: list[dict[str, Any]], col: str, *, require_weight: str | None = None) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        val = r.get(col)
        if val == "" or val is None:
            continue
        if require_weight is not None and int(r.get(require_weight, 0)) <= 0:
            continue
        out.append(r)
    return out


def _baseline_cbd_stats(rows: list[dict[str, Any]], col: str, weight_col: str | None) -> tuple[float, float]:
    """Return (weighted_mean, weighted_sd) on pre-policy INTRA_CBD cells."""
    vals = []
    ws = []
    for r in rows:
        if int(r["is_cbd"]) == 1 and int(r["is_post"]) == 0 and r.get(col) not in ("", None):
            vals.append(float(r[col]))
            ws.append(float(r[weight_col]) if weight_col else 1.0)
    if not vals:
        return 0.0, 1.0
    v = np.array(vals, dtype=float)
    w = np.array(ws, dtype=float)
    mean = float(np.average(v, weights=w))
    if len(v) < 2:
        return mean, 1.0
    var = float(np.average((v - mean) ** 2, weights=w))
    return mean, (math.sqrt(var) if var > 0 else 1.0)


def estimate_primary_p1(
    panel_rows: list[dict[str, Any]],
    plan: dict[str, Any],
    *,
    weighted: bool = True,
    outcome_col: str = "mean_log_speed",
    endpoint_id: str = "P1",
    fe1_with_treatment: bool = False,
) -> dict[str, Any]:
    """Run primary weighted TWFE DiD on panel_rows."""
    active = _filter_active(panel_rows, outcome_col, require_weight="n_trips" if weighted else None)
    y = np.array([float(r[outcome_col]) for r in active], dtype=float)
    x = np.array([[float(int(r["is_cbd"]) * int(r["is_post"]))] for r in active], dtype=float)
    w = np.array([float(r["n_trips"]) if weighted else 1.0 for r in active], dtype=float)

    if fe1_with_treatment:
        fe1 = [(int(r["PULocationID"]), int(r["is_cbd"]), r["mta_period"]) for r in active]
    else:
        fe1 = [(int(r["PULocationID"]), r["mta_period"]) for r in active]
    fe2 = [(r["local_date"], r["mta_period"]) for r in active]
    cz = [int(r["PULocationID"]) for r in active]
    cd = [r["local_date"] for r in active]

    inf = plan["inference"]
    fit = fit_weighted_twfe(
        y, x, w, fe1, fe2, cz, cd,
        tol=float(inf["fwl_tolerance"]),
        max_iter=int(inf["fwl_max_iter"]),
    )

    est = float(fit.beta[0])
    se = float(fit.se_cr1[0])
    se_two = float(fit.se_two_way[0])
    df = fit.df
    alpha = float(inf["alpha"])
    tost_alpha = float(inf["tost_alpha"])
    sesoi_log = float(plan["outcomes"]["primary"]["sesoi_log"])

    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df))
    ci_low = est - t_crit * se
    ci_high = est + t_crit * se
    t_stat = est / se if se > 0 else 0.0
    p_value = float(2.0 * stats.t.sf(abs(t_stat), df))

    p_wild = wild_cluster_bootstrap_pvalue(
        fit, 0,
        reps=int(inf["wild_bootstrap_reps"]),
        seed=int(inf["random_seed"]),
    )

    # TOST against [-sesoi_log, +sesoi_log]
    t_lower = (est - (-sesoi_log)) / se if se > 0 else 0.0
    t_upper = (sesoi_log - est) / se if se > 0 else 0.0
    tost_p_lower = float(stats.t.sf(t_lower, df))
    tost_p_upper = float(stats.t.sf(t_upper, df))
    tost_p_value = max(tost_p_lower, tost_p_upper)

    t_pow = float(stats.t.ppf(float(inf["power_target"]), df))
    mde_80 = (t_crit + t_pow) * se

    base_mean_log, base_sd_log = _baseline_cbd_stats(active, outcome_col, "n_trips" if weighted else None)
    base_geom_mph = math.exp(base_mean_log)
    pct_change = (math.exp(est) - 1.0) * 100.0
    pct_ci_low = (math.exp(ci_low) - 1.0) * 100.0
    pct_ci_high = (math.exp(ci_high) - 1.0) * 100.0
    implied_mph_change = base_geom_mph * (math.exp(est) - 1.0)
    std_eff = est / base_sd_log if base_sd_log > 0 else 0.0

    decision = classify_decision(
        p_value=p_value,
        ci_low=ci_low,
        ci_high=ci_high,
        tost_p_value=tost_p_value,
        sesoi_log=sesoi_log,
        alpha=alpha,
        tost_alpha=tost_alpha,
    )

    return {
        "endpoint_id": endpoint_id,
        "outcome_column": outcome_col,
        "n_obs": fit.n_obs,
        "n_clusters_zone": fit.n_clusters_zone,
        "n_clusters_date": fit.n_clusters_date,
        "df": df,
        "estimate": round(est, 10),
        "se_cr1": round(se, 10),
        "se_two_way": round(se_two, 10),
        "ci_low": round(ci_low, 10),
        "ci_high": round(ci_high, 10),
        "t_stat": round(t_stat, 8),
        "p_value": p_value,
        "p_wild_bootstrap": p_wild,
        "tost_p_lower": tost_p_lower,
        "tost_p_upper": tost_p_upper,
        "tost_p_value": tost_p_value,
        "sesoi_log": sesoi_log,
        "mde_80": round(mde_80, 10),
        "pct_change": round(pct_change, 6),
        "pct_change_ci_low": round(pct_ci_low, 6),
        "pct_change_ci_high": round(pct_ci_high, 6),
        "baseline_cbd_sd": round(base_sd_log, 10),
        "standardized_effect_sd": round(std_eff, 6),
        "baseline_cbd_geom_mean_mph": round(base_geom_mph, 6),
        "implied_mph_change": round(implied_mph_change, 6),
        "decision": decision,
        "fwl_iterations": fit.fwl_iterations,
        "fwl_max_residual": fit.fwl_max_residual,
    }


def estimate_secondary_family(panel_rows: list[dict[str, Any]], plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Estimate S1, S2, S3 with Holm-Bonferroni FWER correction."""
    specs = plan["outcomes"]["secondary"]
    inf = plan["inference"]
    alpha = float(inf["alpha"])
    raw_items: list[dict[str, Any]] = []

    for spec in specs:
        col = spec["column"]
        weight_mode = spec["weighting"]
        if weight_mode == "n_card_trips":
            active = _filter_active(panel_rows, col, require_weight="n_card_trips")
            w_col: str | None = "n_card_trips"
        elif weight_mode == "n_trips":
            active = _filter_active(panel_rows, col, require_weight="n_trips")
            w_col = "n_trips"
        else:
            active = _filter_active(panel_rows, col, require_weight=None)
            w_col = None

        y = np.array([float(r[col]) for r in active], dtype=float)
        x = np.array([[float(int(r["is_cbd"]) * int(r["is_post"]))] for r in active], dtype=float)
        w = np.array([float(r[w_col]) if w_col else 1.0 for r in active], dtype=float)
        fe1 = [(int(r["PULocationID"]), r["mta_period"]) for r in active]
        fe2 = [(r["local_date"], r["mta_period"]) for r in active]
        cz = [int(r["PULocationID"]) for r in active]
        cd = [r["local_date"] for r in active]

        fit = fit_weighted_twfe(
            y, x, w, fe1, fe2, cz, cd,
            tol=float(inf["fwl_tolerance"]),
            max_iter=int(inf["fwl_max_iter"]),
        )
        est = float(fit.beta[0])
        se = float(fit.se_cr1[0])
        df = fit.df
        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df))
        t_stat = est / se if se > 0 else 0.0
        p_val = float(2.0 * stats.t.sf(abs(t_stat), df))
        base_mean, base_sd = _baseline_cbd_stats(active, col, w_col)

        extra: dict[str, Any] = {}
        if spec["id"] == "S1":
            extra["delta_percentage_points"] = round(est * 100.0, 6)
        elif spec["id"] == "S2":
            extra["pct_change"] = round((math.exp(est) - 1.0) * 100.0, 6)
        elif spec["id"] == "S3":
            extra["delta_min_per_mile"] = round(est, 6)
            extra["pct_change_vs_baseline"] = round((100.0 * est / base_mean) if base_mean > 0 else 0.0, 6)

        raw_items.append(
            {
                "endpoint_id": spec["id"],
                "outcome_column": col,
                "label": spec["label"],
                "n_obs": fit.n_obs,
                "n_clusters_zone": fit.n_clusters_zone,
                "df": df,
                "estimate": round(est, 10),
                "se_cr1": round(se, 10),
                "ci_low": round(est - t_crit * se, 10),
                "ci_high": round(est + t_crit * se, 10),
                "t_stat": round(t_stat, 8),
                "p_value": p_val,
                "standardized_effect_sd": round(est / base_sd if base_sd > 0 else 0.0, 6),
                **extra,
            }
        )

    holm_p = holm_bonferroni([item["p_value"] for item in raw_items])
    fwer = float(inf["family_wise_alpha_secondary"])
    for item, ph in zip(raw_items, holm_p):
        item["p_holm"] = ph
        item["reject_holm_05"] = bool(ph < fwer)

    return raw_items


def estimate_mechanism_m1(panel_rows: list[dict[str, Any]], plan: dict[str, Any]) -> dict[str, Any]:
    """Estimate Triple-Difference M1: CBD x Post x Peak on mean_log_speed."""
    active = _filter_active(panel_rows, "mean_log_speed", require_weight="n_trips")
    y = np.array([float(r["mean_log_speed"]) for r in active], dtype=float)
    cbd_post = np.array([float(int(r["is_cbd"]) * int(r["is_post"])) for r in active], dtype=float)
    ddd = np.array([float(int(r["is_cbd"]) * int(r["is_post"]) * int(r["is_peak"])) for r in active], dtype=float)
    # Note: zone x peak and date x peak FEs absorb all main effects and 2-way interactions
    # except CBD x Post (base off-peak DiD) and CBD x Post x Peak (differential peak DiD).
    X = np.column_stack([cbd_post, ddd])
    w = np.array([float(r["n_trips"]) for r in active], dtype=float)
    fe1 = [(int(r["PULocationID"]), r["mta_period"]) for r in active]
    fe2 = [(r["local_date"], r["mta_period"]) for r in active]
    cz = [int(r["PULocationID"]) for r in active]
    cd = [r["local_date"] for r in active]

    inf = plan["inference"]
    fit = fit_weighted_twfe(
        y, X, w, fe1, fe2, cz, cd,
        tol=float(inf["fwl_tolerance"]),
        max_iter=int(inf["fwl_max_iter"]),
    )

    est = float(fit.beta[1])
    se = float(fit.se_cr1[1])
    df = fit.df
    t_crit = float(stats.t.ppf(1.0 - float(inf["alpha"]) / 2.0, df))
    t_stat = est / se if se > 0 else 0.0
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df))

    return {
        "endpoint_id": "M1",
        "term": "is_cbd:is_post:is_peak",
        "n_obs": fit.n_obs,
        "n_clusters_zone": fit.n_clusters_zone,
        "df": df,
        "offpeak_did_estimate": round(float(fit.beta[0]), 10),
        "estimate": round(est, 10),
        "se_cr1": round(se, 10),
        "ci_low": round(est - t_crit * se, 10),
        "ci_high": round(est + t_crit * se, 10),
        "t_stat": round(t_stat, 8),
        "p_value": p_val,
        "pct_diff_peak_vs_offpeak": round((math.exp(est) - 1.0) * 100.0, 6),
    }


def estimate_event_study(event_panel_rows: list[dict[str, Any]], plan: dict[str, Any]) -> dict[str, Any]:
    """Estimate weekly event study (k=-6..7, ref k=-1) and joint Wald pre-trend test."""
    es_cfg = plan["windows"]["event_study_within_cohort"]
    ref_week = int(es_cfg["reference_event_week"])
    all_weeks = sorted(int(k) for k in (es_cfg["pre_event_weeks"] + es_cfg["post_event_weeks"]))
    active_weeks = [k for k in all_weeks if k != ref_week]
    pre_test_weeks = [k for k in es_cfg["pre_event_weeks"] if int(k) != ref_week]

    active = _filter_active(event_panel_rows, "mean_log_speed", require_weight="n_trips")
    y = np.array([float(r["mean_log_speed"]) for r in active], dtype=float)
    w = np.array([float(r["n_trips"]) for r in active], dtype=float)
    cbd = np.array([int(r["is_cbd"]) for r in active], dtype=int)
    ews = np.array([int(r["event_week"]) for r in active], dtype=int)

    cols = []
    present_weeks: list[int] = []
    for k in active_weeks:
        ind = ((cbd == 1) & (ews == k)).astype(float)
        if np.any(ind > 0.0):
            cols.append(ind)
            present_weeks.append(k)
    X = np.column_stack(cols)
    fe1 = [(int(r["PULocationID"]), r["mta_period"]) for r in active]
    fe2 = [(r["local_date"], r["mta_period"]) for r in active]
    cz = [int(r["PULocationID"]) for r in active]
    cd = [r["local_date"] for r in active]

    inf = plan["inference"]
    fit = fit_weighted_twfe(
        y, X, w, fe1, fe2, cz, cd,
        tol=float(inf["fwl_tolerance"]),
        max_iter=int(inf["fwl_max_iter"]),
    )
    t_crit = float(stats.t.ppf(1.0 - float(inf["alpha"]) / 2.0, fit.df))

    week_to_idx = {k: i for i, k in enumerate(present_weeks)}
    coeffs: list[dict[str, Any]] = []
    for k in all_weeks:
        if k == ref_week:
            coeffs.append(
                {
                    "event_week": k,
                    "is_reference": True,
                    "estimate": 0.0,
                    "se_cr1": 0.0,
                    "ci_low": 0.0,
                    "ci_high": 0.0,
                    "p_value": 1.0,
                }
            )
        elif k in week_to_idx:
            i = week_to_idx[k]
            est = float(fit.beta[i])
            se = float(fit.se_cr1[i])
            t_stat = est / se if se > 0 else 0.0
            p_val = float(2.0 * stats.t.sf(abs(t_stat), fit.df))
            coeffs.append(
                {
                    "event_week": k,
                    "is_reference": False,
                    "estimate": round(est, 10),
                    "se_cr1": round(se, 10),
                    "ci_low": round(est - t_crit * se, 10),
                    "ci_high": round(est + t_crit * se, 10),
                    "p_value": p_val,
                }
            )

    # Joint Wald test on pre-period leads k in {-6..-2}
    pre_indices = [week_to_idx[k] for k in pre_test_weeks if k in week_to_idx]
    if pre_indices:
        b_pre = fit.beta[pre_indices]
        V_pre = fit.vcov_cr1[np.ix_(pre_indices, pre_indices)]
        q = len(pre_indices)
        wald_stat = max(0.0, float(b_pre.T @ np.linalg.pinv(V_pre) @ b_pre))
        # F-scaled reference F(q, df) is conservative in finite clusters
        f_stat = wald_stat / q
        pre_p = float(stats.f.sf(f_stat, q, fit.df))
    else:
        q = 0
        wald_stat = 0.0
        pre_p = 1.0

    return {
        "reference_event_week": ref_week,
        "n_obs": fit.n_obs,
        "n_clusters_zone": fit.n_clusters_zone,
        "df": fit.df,
        "coefficients": coeffs,
        "pre_trend_wald_stat": round(wald_stat, 8),
        "pre_trend_df": q,
        "pre_trend_p_value": pre_p,
        "pre_trend_pass_05": bool(pre_p >= float(inf["alpha"])),
    }
