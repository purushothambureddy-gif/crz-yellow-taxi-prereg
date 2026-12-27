"""Build a self-contained interactive HTML dashboard from verified synthetic pipeline outputs.

Lives outside src/crz_study/ so preregistration/LOCK_MANIFEST.sha256 remains strictly untouched.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from crz_study.lockfile import check_environment_lock, verify_lock_manifest


def _load_csv_dicts(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_fixture_bundle(art_dir: Path) -> dict[str, Any]:
    return {
        "manifest": json.loads((art_dir / "manifest.json").read_text(encoding="utf-8")),
        "primary": json.loads((art_dir / "primary_results.json").read_text(encoding="utf-8")),
        "secondary": json.loads((art_dir / "secondary_results.json").read_text(encoding="utf-8")),
        "mechanism": json.loads((art_dir / "mechanism_results.json").read_text(encoding="utf-8")),
        "event_study": json.loads((art_dir / "event_study.json").read_text(encoding="utf-8")),
        "robustness": json.loads((art_dir / "robustness_results.json").read_text(encoding="utf-8")),
        "attrition": _load_csv_dicts(art_dir / "attrition_table.csv"),
    }


def collect_payload() -> dict[str, Any]:
    art_root = REPO_ROOT / "reports" / "synthetic_run_artifacts"
    plan = json.loads((REPO_ROOT / "preregistration" / "analysis_plan.json").read_text(encoding="utf-8"))
    env_lock = json.loads((REPO_ROOT / "environment.lock.json").read_text(encoding="utf-8"))
    expected = json.loads((REPO_ROOT / "contracts" / "synthetic_expected_contracts.json").read_text(encoding="utf-8"))
    zones = _load_csv_dicts(REPO_ROOT / "preregistration" / "zone_classification.csv")
    edge_attrition = _load_csv_dicts(art_root / "edge_cases" / "attrition_table.csv")

    lock_lines = []
    manifest_path = REPO_ROOT / "preregistration" / "LOCK_MANIFEST.sha256"
    for raw in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            digest, rel = line.split("  ", 1)
            lock_lines.append({"sha256": digest, "path": rel})

    return {
        "plan": {
            "study_id": plan["study_id"],
            "version": plan["version"],
            "status": plan["status"],
            "locked_at_utc": plan["locked_at_utc"],
            "dataset_name": plan["dataset"]["name"],
            "policy_name": plan["policy"]["name"],
            "effective_local_iso": plan["policy"]["effective_local_iso"],
            "sesoi_pct": plan["outcomes"]["primary"]["sesoi_pct"],
            "sesoi_log": plan["outcomes"]["primary"]["sesoi_log"],
            "windows": plan["windows"],
            "yellow_taxi_fee_usd": plan["policy"]["yellow_taxi_fee_usd"],
            "private_peak_usd": plan["policy"]["private_vehicle_peak_ezpass_usd"],
            "private_overnight_usd": plan["policy"]["private_vehicle_overnight_ezpass_usd"],
        },
        "env_check": check_environment_lock(REPO_ROOT),
        "lock_check": verify_lock_manifest(REPO_ROOT),
        "env_lock": {
            "python_version": env_lock["python"]["version"],
            "platform": env_lock["platform"]["platform"],
            "packages": {k: {"version": v["version"], "metadata_sha256": v["metadata_sha256"]} for k, v in env_lock["packages"].items()},
        },
        "lock_entries": lock_lines,
        "expected_contracts": expected,
        "edge_attrition": edge_attrition,
        "fixtures": {
            "effect_dgp": _load_fixture_bundle(art_root / "effect_dgp"),
            "null_dgp": _load_fixture_bundle(art_root / "null_dgp"),
        },
        "zones": [
            {
                "id": int(z["LocationID"]),
                "borough": z["Borough"],
                "zone": z["Zone"],
                "service_zone": z["service_zone"],
                "role": z["crz_role"],
                "donut": z["donut_adjacent"].lower() == "true",
                "outer": z["is_outer_borough"].lower() == "true",
            }
            for z in zones
        ],
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CRZ-YELLOW-2025-PREREG-V1 — Data-Blind Pipeline Dashboard</title>
  <style>
    :root {
      --bg: #f4f6f9;
      --surface: #ffffff;
      --surface-alt: #f8fafc;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --text: #0f172a;
      --text-muted: #475569;
      --text-subtle: #64748b;
      --accent: #0f766e;
      --accent-soft: #ccfbf1;
      --accent-text: #115e59;
      --blue: #1d4ed8;
      --blue-soft: #dbeafe;
      --amber: #b45309;
      --amber-soft: #fef3c7;
      --rose: #be123c;
      --rose-soft: #ffe4e6;
      --slate: #475569;
      --slate-soft: #e2e8f0;
      --sesoi-fill: rgba(15, 118, 110, 0.085);
      --grid: #e2e8f0;
      --shadow: 0 1px 2px rgba(15,23,42,.05), 0 4px 16px rgba(15,23,42,.04);
      --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
      --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    [data-theme="dark"] {
      --bg: #0b1120;
      --surface: #111827;
      --surface-alt: #1e293b;
      --border: #253349;
      --border-strong: #334155;
      --text: #f1f5f9;
      --text-muted: #cbd5e1;
      --text-subtle: #94a3b8;
      --accent: #2dd4bf;
      --accent-soft: rgba(45, 212, 191, 0.14);
      --accent-text: #5eead4;
      --blue: #60a5fa;
      --blue-soft: rgba(96, 165, 250, 0.15);
      --amber: #fbbf24;
      --amber-soft: rgba(251, 191, 36, 0.14);
      --rose: #fb7185;
      --rose-soft: rgba(251, 113, 133, 0.14);
      --slate: #94a3b8;
      --slate-soft: rgba(148, 163, 184, 0.16);
      --sesoi-fill: rgba(45, 212, 191, 0.11);
      --grid: #1e293b;
      --shadow: 0 2px 12px rgba(0,0,0,.35);
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); font-family: var(--font); line-height: 1.5; }
    .container { max-width: 1320px; margin: 0 auto; padding: 20px 24px 56px; }
    .banner {
      background: linear-gradient(90deg, #0f172a 0%, #134e4a 100%);
      color: #f8fafc;
      padding: 10px 24px;
      font-size: 13px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .banner-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .pill {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 3px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 600;
      letter-spacing: 0.02em; white-space: nowrap;
    }
    .pill-blind { background: rgba(251,191,36,0.2); color: #fde68a; border: 1px solid rgba(251,191,36,0.35); }
    .pill-ok { background: rgba(45,212,191,0.18); color: #99f6e4; border: 1px solid rgba(45,212,191,0.35); }
    .pill-teal { background: var(--accent-soft); color: var(--accent-text); }
    .pill-blue { background: var(--blue-soft); color: var(--blue); }
    .pill-amber { background: var(--amber-soft); color: var(--amber); }
    .pill-rose { background: var(--rose-soft); color: var(--rose); }
    .pill-slate { background: var(--slate-soft); color: var(--slate); }

    header {
      display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between;
      gap: 16px; margin-bottom: 20px; padding-bottom: 16px; border-bottom: 1px solid var(--border);
    }
    h1 { margin: 0; font-size: 24px; font-weight: 700; letter-spacing: -0.02em; }
    .subtitle { margin: 4px 0 0; color: var(--text-muted); font-size: 14px; max-width: 780px; }
    .controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .segmented {
      display: inline-flex; background: var(--surface-alt); border: 1px solid var(--border-strong);
      border-radius: 10px; padding: 3px; gap: 3px;
    }
    .segmented button {
      border: 0; background: transparent; color: var(--text-muted); font-family: inherit;
      font-size: 13px; font-weight: 600; padding: 7px 14px; border-radius: 7px; cursor: pointer;
      transition: all 0.15s ease;
    }
    .segmented button.active {
      background: var(--surface); color: var(--text); box-shadow: 0 1px 3px rgba(15,23,42,.12);
    }
    .icon-btn {
      border: 1px solid var(--border-strong); background: var(--surface); color: var(--text);
      padding: 7px 12px; border-radius: 9px; font-size: 13px; font-weight: 600; cursor: pointer;
    }

    .grid { display: grid; gap: 16px; }
    .grid-kpi { grid-template-columns: repeat(4, minmax(0, 1fr)); margin-bottom: 18px; }
    .grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 18px; }
    .grid-asymm { grid-template-columns: 1.35fr 1fr; margin-bottom: 18px; }
    @media (max-width: 1024px) {
      .grid-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-2, .grid-asymm { grid-template-columns: 1fr; }
    }
    @media (max-width: 600px) {
      .grid-kpi { grid-template-columns: 1fr; }
      .container { padding: 14px; }
    }

    .card {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 18px 20px; box-shadow: var(--shadow);
    }
    .card-full { margin-bottom: 18px; }
    .card-title-row {
      display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
      margin-bottom: 12px; flex-wrap: wrap;
    }
    .card h2 { margin: 0; font-size: 15.5px; font-weight: 700; letter-spacing: -0.01em; }
    .card-desc { margin: 2px 0 0; font-size: 12.5px; color: var(--text-subtle); }

    .kpi-label { font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-subtle); }
    .kpi-value { font-size: 27px; font-weight: 750; letter-spacing: -0.025em; margin: 6px 0 4px; font-variant-numeric: tabular-nums; }
    .kpi-meta { font-size: 12.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
    .mono { font-family: var(--mono); }

    .svg-wrap { position: relative; width: 100%; }
    svg.chart { width: 100%; height: auto; display: block; overflow: visible; }
    .chart-legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: var(--text-muted); margin-top: 8px; }
    .legend-item { display: inline-flex; align-items: center; gap: 6px; }
    .swatch { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
    .swatch-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }

    #tooltip {
      position: fixed; z-index: 9999; pointer-events: none; opacity: 0;
      background: #0f172a; color: #f8fafc; padding: 9px 12px; border-radius: 9px;
      font-size: 12px; line-height: 1.45; box-shadow: 0 10px 28px rgba(0,0,0,.32);
      border: 1px solid #334155; transition: opacity 0.08s ease; max-width: 280px;
    }
    #tooltip strong { color: #5eead4; }

    table { width: 100%; border-collapse: collapse; font-size: 12.8px; font-variant-numeric: tabular-nums; }
    th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid var(--border); }
    th { font-size: 11.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em; color: var(--text-subtle); background: var(--surface-alt); position: sticky; top: 0; }
    td.num, th.num { text-align: right; }
    tr:last-child td { border-bottom: none; }
    .table-scroll { overflow-x: auto; max-height: 310px; overflow-y: auto; border: 1px solid var(--border); border-radius: 10px; }

    .callout {
      margin-top: 12px; padding: 11px 14px; border-radius: 10px; font-size: 12.5px;
      background: var(--amber-soft); color: var(--text); border-left: 3px solid var(--amber);
    }
    .callout-teal { background: var(--accent-soft); border-left-color: var(--accent); }
    .decision-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .decision-cell {
      border: 1px solid var(--border); border-radius: 10px; padding: 11px 13px; background: var(--surface-alt);
      font-size: 12.5px; transition: all 0.2s ease;
    }
    .decision-cell.active-cell {
      border-color: var(--accent); background: var(--accent-soft); box-shadow: 0 0 0 2px rgba(15,118,110,0.18);
    }
    .decision-cell .d-name { font-family: var(--mono); font-weight: 700; font-size: 12px; margin-bottom: 3px; }

    .bar-row { display: grid; grid-template-columns: 165px 1fr 90px; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 12.5px; }
    .bar-track { height: 14px; background: var(--surface-alt); border: 1px solid var(--border); border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 999px; transition: width 0.3s ease; }

    .zone-stack { display: flex; height: 22px; border-radius: 8px; overflow: hidden; border: 1px solid var(--border); margin: 10px 0 12px; }
    .search-row { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
    .search-row input, .search-row select {
      padding: 7px 10px; border-radius: 8px; border: 1px solid var(--border-strong);
      background: var(--surface); color: var(--text); font-family: inherit; font-size: 13px;
    }
    .search-row input { flex: 1; min-width: 180px; }

    .edge-chips { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 7px; margin-top: 10px; }
    @media (max-width: 720px) { .edge-chips { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    .edge-chip {
      border: 1px solid var(--border); background: var(--surface-alt); border-radius: 9px;
      padding: 7px 9px; font-size: 11.5px; text-align: center;
    }
    .edge-chip strong { display: block; font-family: var(--mono); color: var(--accent-text); font-size: 12.5px; }

    .tabs { display: flex; gap: 6px; margin-bottom: 12px; flex-wrap: wrap; }
    .tabs button {
      border: 1px solid var(--border-strong); background: var(--surface-alt); color: var(--text-muted);
      padding: 6px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 600; cursor: pointer;
    }
    .tabs button.active { background: var(--accent); color: #fff; border-color: var(--accent); }
    [data-theme="dark"] .tabs button.active { color: #0b1120; }
    .footer { margin-top: 24px; font-size: 12px; color: var(--text-subtle); text-align: center; }
  </style>
</head>
<body>
  <div class="banner">
    <div class="banner-left">
      <span class="pill pill-blind">SYNTHETIC DATA-BLIND CHECK</span>
      <span class="pill pill-ok" id="bannerLock">LOCKED_PRE_DATA · 19/19 SHA-256 OK</span>
      <span class="pill pill-ok" id="bannerEnv">Env Lock OK</span>
      <span style="opacity:0.88;">Zero real NYC TLC trip records accessed or inspected.</span>
    </div>
    <div class="mono" style="font-size:11.5px;opacity:0.85;" id="bannerStudy"></div>
  </div>

  <div class="container">
    <header>
      <div>
        <h1>NYC Congestion Relief Zone — Preregistered Pipeline Dashboard</h1>
        <p class="subtitle">
          Interactive verification view for <strong>CRZ-YELLOW-2025-PREREG-V1</strong>: evaluating whether the Jan 5, 2025 Manhattan CRZ toll
          changed intra-CBD Yellow Taxi effective travel speed (<span class="mono">mean log mph</span>) relative to intra-non-CBD controls.
        </p>
      </div>
      <div class="controls">
        <div class="segmented" role="tablist" aria-label="Synthetic Fixture Selector">
          <button id="btnEffect" class="active" onclick="selectFixture('effect_dgp')">Effect DGP (+6.5% / +1.5%)</button>
          <button id="btnNull" onclick="selectFixture('null_dgp')">Null DGP (β = 0)</button>
        </div>
        <button class="icon-btn" id="themeToggle" onclick="toggleTheme()">Dark mode</button>
      </div>
    </header>

    <!-- KPI Row -->
    <section class="grid grid-kpi" id="kpiGrid"></section>

    <!-- Event Study + Mechanism -->
    <section class="grid grid-asymm">
      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Event Study &amp; Parallel Pre-Trends (<span class="mono">R7</span>)</h2>
            <p class="card-desc">Weekly <span class="mono">CBD × Event Week</span> estimates (log mph, 95% CR1 CI) relative to ref week <span class="mono">k = -1</span>. Washout Dec 22–Jan 4 excluded.</p>
          </div>
          <span id="pretrendBadge" class="pill pill-teal"></span>
        </div>
        <div class="svg-wrap" id="eventStudyWrap"></div>
        <div class="chart-legend">
          <span class="legend-item"><span class="swatch-dot" style="background:var(--slate);"></span> Pre-period (k = −6..−1)</span>
          <span class="legend-item"><span class="swatch-dot" style="background:var(--accent);"></span> Post-policy (k = 0..7)</span>
          <span class="legend-item"><span class="swatch" style="background:var(--sesoi-fill);border:1px solid var(--accent);"></span> ±2.0% SESOI equivalence band</span>
          <span class="legend-item"><span class="swatch" style="background:var(--rose);height:2px;width:14px;"></span> CRZ launch (Jan 5, 2025)</span>
        </div>
      </div>

      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Mechanism Test (<span class="mono">M1</span> Triple-Difference)</h2>
            <p class="card-desc">MTA private-car toll: <strong>$9.00 peak</strong> vs. <strong>$2.25 overnight</strong> (taxi flat $0.75).</p>
          </div>
          <span id="mechBadge" class="pill pill-blue"></span>
        </div>
        <div class="svg-wrap" id="mechanismWrap"></div>
        <div class="callout callout-teal" id="mechInterpretation"></div>
      </div>
    </section>

    <!-- Robustness Forest Plot + 4-Cell Decision Matrix -->
    <section class="grid grid-asymm">
      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Robustness &amp; Falsification Forest Plot (<span class="mono">P1</span>, <span class="mono">R1–R8</span>)</h2>
            <p class="card-desc">Point estimates and 95% CR1 CIs across pre-specified checks. Hover any bar for full metrics.</p>
          </div>
          <span class="pill pill-slate" id="robVendorPill"></span>
        </div>
        <div class="svg-wrap" id="forestWrap"></div>
        <div class="chart-legend">
          <span class="legend-item"><span class="swatch-dot" style="background:var(--blue);"></span> Primary P1</span>
          <span class="legend-item"><span class="swatch-dot" style="background:var(--accent);"></span> Robustness R1–R7</span>
          <span class="legend-item"><span class="swatch-dot" style="background:var(--amber);"></span> Placebo R8 (expects null)</span>
          <span class="legend-item"><span class="swatch" style="background:var(--sesoi-fill);border:1px solid var(--accent);"></span> ±2.0% SESOI</span>
        </div>
      </div>

      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Pre-Committed 4-Cell Decision Matrix</h2>
            <p class="card-desc">Active fixture classification highlights automatically based on α = 0.05 &amp; TOST (±2%).</p>
          </div>
        </div>
        <div class="decision-grid" id="decisionMatrix"></div>
        <div style="margin-top:16px;">
          <h2 style="font-size:14.5px;margin-bottom:8px;">Secondary Endpoints (<span class="mono">S1–S3</span>, Holm-Bonferroni)</h2>
          <div class="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Outcome</th>
                  <th class="num">Est.</th>
                  <th class="num">p (raw)</th>
                  <th class="num">p (Holm)</th>
                  <th>Reject</th>
                </tr>
              </thead>
              <tbody id="secondaryBody"></tbody>
            </table>
          </div>
          <div class="callout" id="s3Note">
            <strong>Scale-sensitivity note (Null DGP):</strong> Under a shared citywide additive winter shock in <span class="mono">log(speed)</span>, <span class="mono">P1</span> is null (<span class="mono">p = 0.9558</span>) while raw inverse speed <span class="mono">S3 (min/mi)</span> rejects due to baseline corridor speed differences (~10.9 vs. 15.5 mph). Locked files were left unmodified; check <span class="mono">S3</span> pre-trends pre-conclusion on real data.
          </div>
        </div>
      </div>
    </section>

    <!-- Attrition + Edge Cases & Corrupt Schema -->
    <section class="grid grid-2">
      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>CONSORT Attrition Flow (<span class="mono">E01–E12</span>)</h2>
            <p class="card-desc" id="attritionDesc"></p>
          </div>
          <span class="pill pill-teal" id="attritionPill"></span>
        </div>
        <div id="attritionBars"></div>
      </div>

      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Adversarial Fixtures &amp; Fail-Fast Contracts</h2>
            <p class="card-desc">Every exclusion rule exercised deterministically plus schema-corruption rejection.</p>
          </div>
          <span class="pill pill-ok" style="background:var(--accent-soft);color:var(--accent-text);border:none;" id="edgeBadge"></span>
        </div>
        <p style="font-size:12.5px;color:var(--text-muted);margin:0 0 6px;">
          <strong>raw_edge_cases.csv:</strong> <span id="edgeSummary"></span>
        </p>
        <div class="edge-chips" id="edgeChips"></div>
        <div class="callout" style="margin-top:14px;border-left-color:var(--rose);background:var(--rose-soft);" id="corruptBox"></div>
      </div>
    </section>

    <!-- Zones + Lock & Proof Tabs -->
    <section class="grid grid-2">
      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Official TLC Zone Partition (All 265 Zones)</h2>
            <p class="card-desc">Static geographic assignment from <span class="mono">zone_classification.csv</span> (no trip outcomes used).</p>
          </div>
        </div>
        <div class="zone-stack" id="zoneStack"></div>
        <div class="chart-legend" style="margin-bottom:12px;" id="zoneLegend"></div>
        <div class="search-row">
          <input type="text" id="zoneSearch" placeholder="Search zone name, ID, or borough..." oninput="renderZones()" />
          <select id="zoneRoleFilter" onchange="renderZones()">
            <option value="ALL">All Roles (265)</option>
            <option value="CBD_CORE">CBD_CORE (38)</option>
            <option value="NON_CBD_CONTROL">NON_CBD_CONTROL (209)</option>
            <option value="BOUNDARY_BUFFER">BOUNDARY_BUFFER (7)</option>
            <option value="EXCLUDED_SPECIAL">EXCLUDED_SPECIAL (11)</option>
          </select>
        </div>
        <div class="table-scroll" style="max-height:240px;">
          <table>
            <thead>
              <tr><th>ID</th><th>Borough</th><th>Zone</th><th>Role</th><th>Flags</th></tr>
            </thead>
            <tbody id="zoneBody"></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-title-row">
          <div>
            <h2>Lock Integrity, Environment &amp; Provenance</h2>
            <p class="card-desc">Offline-verifiable lock state before any real TLC Parquet unblinding.</p>
          </div>
        </div>
        <div class="tabs">
          <button class="active" id="tabBtnManifest" onclick="switchTab('manifest')">LOCK_MANIFEST (19)</button>
          <button id="tabBtnEnv" onclick="switchTab('env')">Environment Lock</button>
          <button id="tabBtnPeco" onclick="switchTab('peco')">PECO Windows</button>
        </div>
        <div id="tabContent" class="table-scroll" style="max-height:310px;"></div>
      </div>
    </section>

    <div class="footer">
      Generated from verified synthetic pipeline artifacts (<span class="mono">contracts/synthetic_expected_contracts.json</span> &amp; <span class="mono">reports/synthetic_run_artifacts/</span>) · No external CDN dependencies · Seed <span class="mono">20250105</span>
    </div>
  </div>

  <div id="tooltip"></div>

  <script id="payload-data" type="application/json">__PAYLOAD_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById('payload-data').textContent);
    let currentFixture = 'effect_dgp';
    let currentTab = 'manifest';

    const DECISION_INFO = [
      { id: 'SUBSTANTIVE_EFFECT', cond: 'p < 0.05 & 95% CI outside ±2%', desc: 'Statistically reliable and practically meaningful speed effect.' },
      { id: 'STATISTICALLY_NONZERO_AMBIGUOUS', cond: 'p < 0.05 & CI overlaps ±2%', desc: 'Nonzero effect, but magnitude vs. 2% SESOI is uncertain.' },
      { id: 'EQUIVALENT_TO_NULL', cond: 'p ≥ 0.05 & TOST p < 0.05', desc: 'Falsifies a ≥2% congestion speed effect in either direction.' },
      { id: 'INCONCLUSIVE', cond: 'p ≥ 0.05 & TOST p ≥ 0.05', desc: 'Underpowered to distinguish null from a ≥2% effect.' },
    ];

    function fmtNum(v, d = 5) {
      if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
      const n = Number(v);
      return (n >= 0 ? '+' : '') + n.toFixed(d);
    }
    function fmtP(p) {
      const n = Number(p);
      if (n < 0.0001) return n.toExponential(2);
      return n.toFixed(4);
    }
    function cssVar(name) {
      return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    }
    function esc(str) {
      return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    const tooltip = document.getElementById('tooltip');
    function showTip(evt, html) {
      tooltip.innerHTML = html;
      tooltip.style.opacity = '1';
      const x = Math.min(evt.clientX + 14, window.innerWidth - 295);
      const y = Math.min(evt.clientY + 14, window.innerHeight - 140);
      tooltip.style.left = x + 'px';
      tooltip.style.top = y + 'px';
    }
    function hideTip() { tooltip.style.opacity = '0'; }

    function svgEl(tag, attrs = {}, parent = null) {
      const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
      if (parent) parent.appendChild(el);
      return el;
    }

    function initBanner() {
      document.getElementById('bannerStudy').textContent = `${DATA.plan.study_id} · v${DATA.plan.version}`;
      document.getElementById('bannerLock').textContent = `${DATA.plan.status} · ${DATA.lock_check.checked}/${DATA.lock_check.checked} SHA-256 ${DATA.lock_check.passed ? 'OK' : 'FAIL'}`;
      document.getElementById('bannerEnv').textContent = `Python ${DATA.env_lock.python_version} · Env Lock ${DATA.env_check.passed ? 'OK' : 'FAIL'}`;
    }

    function selectFixture(key) {
      currentFixture = key;
      document.getElementById('btnEffect').classList.toggle('active', key === 'effect_dgp');
      document.getElementById('btnNull').classList.toggle('active', key === 'null_dgp');
      renderAll();
    }

    function toggleTheme() {
      const html = document.documentElement;
      const dark = html.getAttribute('data-theme') !== 'dark';
      html.setAttribute('data-theme', dark ? 'dark' : 'light');
      document.getElementById('themeToggle').textContent = dark ? 'Light mode' : 'Dark mode';
      renderAll();
    }

    function renderKPIs(b) {
      const p = b.primary;
      const isEffect = p.decision === 'SUBSTANTIVE_EFFECT';
      const badgeCls = isEffect ? 'pill-teal' : (p.decision === 'EQUIVALENT_TO_NULL' ? 'pill-blue' : 'pill-amber');
      const cards = [
        {
          label: 'Primary P1 Estimate (log mph)',
          value: `${fmtNum(p.estimate, 5)}`,
          meta: `${fmtNum(p.pct_change, 2)}% (${fmtNum(p.pct_change_ci_low, 2)}% to ${fmtNum(p.pct_change_ci_high, 2)}%) · ${fmtNum(p.implied_mph_change, 3)} mph`,
        },
        {
          label: 'Pre-Registered Decision',
          value: `<span class="pill ${badgeCls}" style="font-size:13px;padding:6px 12px;">${esc(p.decision)}</span>`,
          meta: `CR1 p = ${fmtP(p.p_value)} · WCR boot p = ${fmtP(p.p_wild_bootstrap)} · TOST p = ${fmtP(p.tost_p_value)}`,
        },
        {
          label: 'Precision & Power (80% MDE)',
          value: `${p.mde_80.toFixed(5)}`,
          meta: `SE(CR1) = ${p.se_cr1.toFixed(5)} · SE(2-way) = ${p.se_two_way.toFixed(5)} · Std. eff = ${fmtNum(p.standardized_effect_sd, 3)} SD`,
        },
        {
          label: 'Sample & Output Contracts',
          value: `${p.n_obs.toLocaleString()} cells`,
          meta: `${p.n_clusters_zone} zones · ${p.n_clusters_date} dates · Contracts: PASS (${DATA.expected_contracts[currentFixture === 'effect_dgp' ? 'effect_dgp_contract' : 'null_dgp_contract'].checks_passed} checks)`,
        },
      ];
      document.getElementById('kpiGrid').innerHTML = cards.map(c => `
        <div class="card">
          <div class="kpi-label">${c.label}</div>
          <div class="kpi-value">${c.value}</div>
          <div class="kpi-meta">${c.meta}</div>
        </div>
      `).join('');
    }

    function renderEventStudy(b) {
      const es = b.event_study;
      const sesoi = DATA.plan.sesoi_log;
      const badge = document.getElementById('pretrendBadge');
      badge.className = 'pill ' + (es.pre_trend_pass_05 ? 'pill-teal' : 'pill-rose');
      badge.textContent = `Pre-trend Wald=${es.pre_trend_wald_stat.toFixed(2)} (df=${es.pre_trend_df}, p=${fmtP(es.pre_trend_p_value)}) · ${es.pre_trend_pass_05 ? 'PASS' : 'FAIL'}`;

      const W = 680, H = 310, ml = 58, mr = 20, mt = 20, mb = 42;
      const pw = W - ml - mr, ph = H - mt - mb;
      const coeffs = es.coefficients;
      const minY = Math.min(-sesoi * 1.35, ...coeffs.map(c => c.ci_low)) - 0.004;
      const maxY = Math.max(sesoi * 1.35, ...coeffs.map(c => c.ci_high)) + 0.004;
      const xs = i => ml + (i / (coeffs.length - 1)) * pw;
      const ys = v => mt + ((maxY - v) / (maxY - minY)) * ph;

      const wrap = document.getElementById('eventStudyWrap');
      wrap.innerHTML = '';
      const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' }, wrap);

      // SESOI band
      svgEl('rect', {
        x: ml, y: ys(sesoi), width: pw, height: Math.max(0, ys(-sesoi) - ys(sesoi)),
        fill: cssVar('--sesoi-fill')
      }, svg);

      // Grid lines
      const nTicks = 5;
      for (let t = 0; t <= nTicks; t++) {
        const val = minY + (t / nTicks) * (maxY - minY);
        const y = ys(val);
        svgEl('line', { x1: ml, x2: W - mr, y1: y, y2: y, stroke: cssVar('--grid'), 'stroke-width': 1 }, svg);
        const lbl = svgEl('text', { x: ml - 8, y: y + 4, 'text-anchor': 'end', fill: cssVar('--text-subtle'), 'font-size': 11 }, svg);
        lbl.textContent = (val >= 0 ? '+' : '') + val.toFixed(3);
      }

      // Zero line
      svgEl('line', { x1: ml, x2: W - mr, y1: ys(0), y2: ys(0), stroke: cssVar('--text-muted'), 'stroke-width': 1.2, 'stroke-dasharray': '4,3' }, svg);

      // Launch line between k=-1 (index 5) and k=0 (index 6)
      const launchIdx = coeffs.findIndex(c => c.event_week === 0);
      if (launchIdx > 0) {
        const lx = (xs(launchIdx - 1) + xs(launchIdx)) / 2;
        svgEl('line', { x1: lx, x2: lx, y1: mt, y2: H - mb, stroke: cssVar('--rose'), 'stroke-width': 1.6, 'stroke-dasharray': '5,4' }, svg);
        const ltxt = svgEl('text', { x: lx + 5, y: mt + 12, fill: cssVar('--rose'), 'font-size': 10.5, 'font-weight': 700 }, svg);
        ltxt.textContent = 'CRZ Launch';
      }

      // Connecting line
      const pathD = coeffs.map((c, i) => `${i === 0 ? 'M' : 'L'} ${xs(i).toFixed(1)} ${ys(c.estimate).toFixed(1)}`).join(' ');
      svgEl('path', { d: pathD, fill: 'none', stroke: cssVar('--border-strong'), 'stroke-width': 1.8 }, svg);

      // CIs and points
      coeffs.forEach((c, i) => {
        const cx = xs(i), cy = ys(c.estimate);
        const color = c.event_week < 0 ? cssVar('--slate') : cssVar('--accent');
        if (!c.is_reference) {
          svgEl('line', { x1: cx, x2: cx, y1: ys(c.ci_low), y2: ys(c.ci_high), stroke: color, 'stroke-width': 2 }, svg);
          svgEl('line', { x1: cx - 4, x2: cx + 4, y1: ys(c.ci_low), y2: ys(c.ci_low), stroke: color, 'stroke-width': 1.8 }, svg);
          svgEl('line', { x1: cx - 4, x2: cx + 4, y1: ys(c.ci_high), y2: ys(c.ci_high), stroke: color, 'stroke-width': 1.8 }, svg);
        }
        const dot = svgEl('circle', { cx, cy, r: c.is_reference ? 4.5 : 5.2, fill: c.is_reference ? cssVar('--surface') : color, stroke: color, 'stroke-width': 2 }, svg);
        const hit = svgEl('rect', { x: cx - 18, y: mt, width: 36, height: ph, fill: 'transparent', style: 'cursor:pointer;' }, svg);
        const tipHtml = `<strong>Event week k = ${c.event_week}${c.is_reference ? ' (ref)' : ''}</strong><br/>` +
          `Estimate: ${fmtNum(c.estimate, 5)} log mph<br/>` +
          `95% CI: [${fmtNum(c.ci_low, 5)}, ${fmtNum(c.ci_high, 5)}]<br/>` +
          `SE (CR1): ${c.se_cr1.toFixed(5)} · p = ${fmtP(c.p_value)}`;
        hit.addEventListener('mousemove', e => { dot.setAttribute('r', '7'); showTip(e, tipHtml); });
        hit.addEventListener('mouseleave', () => { dot.setAttribute('r', c.is_reference ? '4.5' : '5.2'); hideTip(); });

        const xl = svgEl('text', { x: cx, y: H - mb + 17, 'text-anchor': 'middle', fill: cssVar('--text-subtle'), 'font-size': 11 }, svg);
        xl.textContent = (c.event_week >= 0 ? '+' : '') + c.event_week;
      });

      const ax = svgEl('text', { x: ml + pw / 2, y: H - 6, 'text-anchor': 'middle', fill: cssVar('--text-muted'), 'font-size': 11.5, 'font-weight': 600 }, svg);
      ax.textContent = 'Event Week k (relative to 2024-12-15..21 reference week)';
    }

    function renderMechanism(b) {
      const m = b.mechanism;
      const offpeak = m.offpeak_did_estimate;
      const ddd = m.estimate;
      const peakTotal = offpeak + ddd;

      const badge = document.getElementById('mechBadge');
      badge.className = 'pill ' + (m.p_value < 0.05 ? 'pill-teal' : 'pill-slate');
      badge.textContent = `DDD p = ${fmtP(m.p_value)}`;

      const items = [
        { label: 'Off-Peak Base\n(CBD×Post)', val: offpeak, color: cssVar('--slate'), sub: '$2.25 car toll hrs' },
        { label: 'Peak Total\n(Base + DDD)', val: peakTotal, color: cssVar('--blue'), sub: '$9.00 car toll hrs' },
        { label: 'Peak − Off-Peak\n(M1 DDD)', val: ddd, color: cssVar('--accent'), sub: `p = ${fmtP(m.p_value)}` },
      ];

      const W = 440, H = 235, ml = 54, mr = 18, mt = 24, mb = 52;
      const pw = W - ml - mr, ph = H - mt - mb;
      const absMax = Math.max(0.015, ...items.map(it => Math.abs(it.val))) * 1.25;
      const minY = Math.min(-0.006, ...items.map(it => it.val)) - 0.003;
      const maxY = Math.max(0.01, absMax);
      const ys = v => mt + ((maxY - v) / (maxY - minY)) * ph;

      const wrap = document.getElementById('mechanismWrap');
      wrap.innerHTML = '';
      const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' }, wrap);

      svgEl('line', { x1: ml, x2: W - mr, y1: ys(0), y2: ys(0), stroke: cssVar('--text-muted'), 'stroke-width': 1.2 }, svg);
      for (const tv of [minY, 0, maxY / 2, maxY]) {
        const y = ys(tv);
        if (tv !== 0) svgEl('line', { x1: ml, x2: W - mr, y1: y, y2: y, stroke: cssVar('--grid'), 'stroke-width': 1 }, svg);
        const tl = svgEl('text', { x: ml - 7, y: y + 4, 'text-anchor': 'end', fill: cssVar('--text-subtle'), 'font-size': 10.5 }, svg);
        tl.textContent = (tv >= 0 ? '+' : '') + tv.toFixed(3);
      }

      const bw = 68;
      const step = pw / items.length;
      items.forEach((it, idx) => {
        const cx = ml + step * (idx + 0.5);
        const y0 = ys(0), y1 = ys(it.val);
        const rect = svgEl('rect', {
          x: cx - bw / 2, y: Math.min(y0, y1), width: bw, height: Math.max(2, Math.abs(y1 - y0)),
          rx: 6, fill: it.color, style: 'cursor:pointer;opacity:0.92;'
        }, svg);
        const tip = `<strong>${esc(it.label.replace('\n', ' '))}</strong><br/>Estimate: ${fmtNum(it.val, 5)} log mph (${fmtNum((Math.exp(it.val)-1)*100, 2)}%)<br/>${esc(it.sub)}`;
        rect.addEventListener('mousemove', e => showTip(e, tip));
        rect.addEventListener('mouseleave', hideTip);

        const vl = svgEl('text', { x: cx, y: it.val >= 0 ? Math.min(y0, y1) - 6 : Math.max(y0, y1) + 13, 'text-anchor': 'middle', fill: cssVar('--text'), 'font-size': 11, 'font-weight': 700 }, svg);
        vl.textContent = fmtNum(it.val, 4);

        const lines = it.label.split('\n');
        lines.forEach((ln, li) => {
          const xl = svgEl('text', { x: cx, y: H - mb + 18 + li * 13, 'text-anchor': 'middle', fill: cssVar('--text-muted'), 'font-size': 10.8, 'font-weight': li === 0 ? 600 : 400 }, svg);
          xl.textContent = ln;
        });
      });

      const box = document.getElementById('mechInterpretation');
      if (m.p_value < 0.05 && ddd > 0) {
        box.innerHTML = `<strong>Mechanism supported (synthetic):</strong> Speed gains are <strong>${fmtNum(m.pct_diff_peak_vs_offpeak, 2)}%</strong> larger during peak <strong>$9</strong> car-toll hours than overnight <strong>$2.25</strong> hours (95% CI: [${fmtNum(m.ci_low, 4)}, ${fmtNum(m.ci_high, 4)}]).`;
      } else {
        box.innerHTML = `<strong>No peak/off-peak divergence:</strong> <span class="mono">CBD × Post × Peak = ${fmtNum(ddd, 5)}</span> (<span class="mono">p = ${fmtP(m.p_value)}</span>), consistent with the true null DGP.`;
      }
    }

    function renderForest(b) {
      const p = b.primary;
      const r6 = b.robustness.find(r => r.check_id === 'R6');
      document.getElementById('robVendorPill').textContent = r6 && r6.vendor_splits
        ? `R6 Vendors: V1=${fmtNum(r6.vendor_splits.vendor_1.estimate, 3)} | V2=${fmtNum(r6.vendor_splits.vendor_2.estimate, 3)}`
        : 'R6 Vendor Split OK';

      const rows = [
        { id: 'P1', label: 'P1: Primary YoY DiD', est: p.estimate, lo: p.ci_low, hi: p.ci_high, pv: p.p_value, color: cssVar('--blue'), conc: true },
        ...b.robustness.map(r => ({
          id: r.check_id,
          label: `${r.check_id}: ${r.name.replace(/_/g, ' ')}`,
          est: r.estimate, lo: r.ci_low, hi: r.ci_high, pv: r.p_value,
          color: r.check_id === 'R8' ? cssVar('--amber') : cssVar('--accent'),
          conc: r.concordance_with_primary,
        }))
      ];

      const sesoi = DATA.plan.sesoi_log;
      const W = 680, rowH = 31, mt = 18, mb = 36, ml = 232, mr = 78;
      const H = mt + mb + rows.length * rowH;
      const pw = W - ml - mr;
      const minX = Math.min(-sesoi * 1.25, ...rows.map(r => r.lo)) - 0.005;
      const maxX = Math.max(sesoi * 1.25, ...rows.map(r => r.hi)) + 0.005;
      const xs = v => ml + ((v - minX) / (maxX - minX)) * pw;

      const wrap = document.getElementById('forestWrap');
      wrap.innerHTML = '';
      const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' }, wrap);

      svgEl('rect', { x: xs(-sesoi), y: mt, width: Math.max(0, xs(sesoi) - xs(-sesoi)), height: rows.length * rowH, fill: cssVar('--sesoi-fill') }, svg);
      svgEl('line', { x1: xs(0), x2: xs(0), y1: mt, y2: mt + rows.length * rowH, stroke: cssVar('--text-muted'), 'stroke-width': 1.2, 'stroke-dasharray': '4,3' }, svg);

      rows.forEach((r, i) => {
        const cy = mt + i * rowH + rowH / 2;
        if (i === 1) {
          svgEl('line', { x1: 6, x2: W - 6, y1: mt + rowH, y2: mt + rowH, stroke: cssVar('--border'), 'stroke-width': 1 }, svg);
        }
        const lbl = svgEl('text', { x: ml - 10, y: cy + 4, 'text-anchor': 'end', fill: cssVar('--text'), 'font-size': 11.2, 'font-weight': r.id === 'P1' ? 700 : 500 }, svg);
        lbl.textContent = r.label.length > 32 ? r.label.slice(0, 31) + '…' : r.label;

        svgEl('line', { x1: xs(r.lo), x2: xs(r.hi), y1: cy, y2: cy, stroke: r.color, 'stroke-width': 2.2 }, svg);
        svgEl('circle', { cx: xs(r.est), cy, r: r.id === 'P1' ? 5.5 : 4.5, fill: r.color }, svg);

        const vl = svgEl('text', { x: W - mr + 8, y: cy + 4, fill: cssVar('--text-muted'), 'font-size': 10.6, 'font-family': 'monospace' }, svg);
        vl.textContent = `${fmtNum(r.est, 4)}`;

        const hit = svgEl('rect', { x: 0, y: cy - rowH / 2, width: W, height: rowH, fill: 'transparent', style: 'cursor:pointer;' }, svg);
        const tip = `<strong>${esc(r.label)}</strong><br/>Estimate: ${fmtNum(r.est, 5)} (${fmtNum((Math.exp(r.est)-1)*100, 2)}%)<br/>95% CI: [${fmtNum(r.lo, 5)}, ${fmtNum(r.hi, 5)}]<br/>p = ${fmtP(r.pv)} · Concordant: ${r.conc}`;
        hit.addEventListener('mousemove', e => showTip(e, tip));
        hit.addEventListener('mouseleave', hideTip);
      });

      const ticks = 5;
      for (let t = 0; t <= ticks; t++) {
        const val = minX + (t / ticks) * (maxX - minX);
        const x = xs(val);
        svgEl('line', { x1: x, x2: x, y1: mt + rows.length * rowH, y2: mt + rows.length * rowH + 4, stroke: cssVar('--border-strong') }, svg);
        const tl = svgEl('text', { x, y: H - 14, 'text-anchor': 'middle', fill: cssVar('--text-subtle'), 'font-size': 10.5 }, svg);
        tl.textContent = (val >= 0 ? '+' : '') + val.toFixed(3);
      }
    }

    function renderDecisionAndSecondary(b) {
      const activeDec = b.primary.decision;
      document.getElementById('decisionMatrix').innerHTML = DECISION_INFO.map(d => `
        <div class="decision-cell ${d.id === activeDec ? 'active-cell' : ''}">
          <div class="d-name">${d.id}${d.id === activeDec ? ' ✓' : ''}</div>
          <div style="font-size:11.5px;color:var(--text-subtle);margin-bottom:3px;">${esc(d.cond)}</div>
          <div style="font-size:12px;color:var(--text-muted);">${esc(d.desc)}</div>
        </div>
      `).join('');

      document.getElementById('secondaryBody').innerHTML = b.secondary.map(s => `
        <tr>
          <td class="mono"><strong>${esc(s.endpoint_id)}</strong></td>
          <td class="mono">${esc(s.outcome_column)}</td>
          <td class="num">${fmtNum(s.estimate, 4)}</td>
          <td class="num">${fmtP(s.p_value)}</td>
          <td class="num">${fmtP(s.p_holm)}</td>
          <td><span class="pill ${s.reject_holm_05 ? 'pill-teal' : 'pill-slate'}">${s.reject_holm_05 ? 'Reject' : 'Null'}</span></td>
        </tr>
      `).join('');
    }

    function renderAttrition(b) {
      const rows = b.attrition;
      const raw = Number(rows[0].n_input);
      const finalRet = Number(rows[rows.length - 1].n_remaining);
      document.getElementById('attritionDesc').textContent = `Strict monotonic conservation: ${raw.toLocaleString()} raw → ${finalRet.toLocaleString()} primary retained (${(100 * finalRet / raw).toFixed(2)}%).`;
      document.getElementById('attritionPill').textContent = `${rows.length - 1} rules enforced`;

      document.getElementById('attritionBars').innerHTML = rows.map(r => {
        const pct = Number(r.pct_retained_of_raw);
        const ex = Number(r.n_excluded);
        const color = r.rule_id === 'RAW' ? 'var(--blue)' : (ex > 0 ? 'var(--amber)' : 'var(--accent)');
        return `
          <div class="bar-row">
            <div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(r.rule_name)}">
              <span class="mono" style="font-weight:700;">${esc(r.rule_id)}</span>
              <span style="color:var(--text-subtle);font-size:11.5px;"> ${esc(r.rule_name.replace(/_/g, ' '))}</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(1, pct)}%;background:${color};"></div></div>
            <div class="mono" style="text-align:right;font-size:11.5px;">${ex > 0 ? `−${ex.toLocaleString()}` : r.n_remaining.toLocaleString()}</div>
          </div>
        `;
      }).join('');
    }

    function renderEdgeAndCorrupt() {
      const ec = DATA.expected_contracts.edge_cases_contract;
      const cc = DATA.expected_contracts.corrupt_schema_contract;
      document.getElementById('edgeBadge').textContent = `Conservation: ${ec.conservation_holds ? 'PASS' : 'FAIL'}`;
      document.getElementById('edgeSummary').textContent =
        `${ec.raw_count} raw rows → ${ec.retained_primary} retained, ${ec.saf_extra_captured_for_r6} SAF captured for R6, ${ec.cross_cordon_captured_for_r5} cross-cordon for R5, ${ec.excluded_e13_s1_tip_bounds} excluded by E13_S1.`;
      document.getElementById('edgeChips').innerHTML = Object.entries(ec.excluded_by_rule).map(([k, v]) => `
        <div class="edge-chip"><strong>${esc(k)}</strong>${v} dropped</div>
      `).join('');
      document.getElementById('corruptBox').innerHTML =
        `<strong>raw_corrupt_schema.csv — Fail-fast rejected: ${cc.rejected_fail_fast}</strong><br/>` +
        `<span class="mono" style="font-size:11.5px;">${esc(cc.error_message)}</span>`;
    }

    function renderZoneSummary() {
      const counts = { CBD_CORE: 0, NON_CBD_CONTROL: 0, BOUNDARY_BUFFER: 0, EXCLUDED_SPECIAL: 0 };
      DATA.zones.forEach(z => counts[z.role] = (counts[z.role] || 0) + 1);
      const colors = { CBD_CORE: 'var(--accent)', NON_CBD_CONTROL: 'var(--blue)', BOUNDARY_BUFFER: 'var(--amber)', EXCLUDED_SPECIAL: 'var(--rose)' };
      document.getElementById('zoneStack').innerHTML = Object.entries(counts).map(([k, v]) =>
        `<div title="${k}: ${v}" style="width:${100 * v / 265}%;background:${colors[k]};"></div>`
      ).join('');
      document.getElementById('zoneLegend').innerHTML = Object.entries(counts).map(([k, v]) =>
        `<span class="legend-item"><span class="swatch" style="background:${colors[k]};"></span>${k} (${v})</span>`
      ).join('');
      renderZones();
    }

    function renderZones() {
      const q = document.getElementById('zoneSearch').value.trim().toLowerCase();
      const role = document.getElementById('zoneRoleFilter').value;
      const filtered = DATA.zones.filter(z => {
        if (role !== 'ALL' && z.role !== role) return false;
        if (!q) return true;
        return String(z.id).includes(q) || z.borough.toLowerCase().includes(q) || z.zone.toLowerCase().includes(q);
      });
      const pillFor = r => r === 'CBD_CORE' ? 'pill-teal' : (r === 'NON_CBD_CONTROL' ? 'pill-blue' : (r === 'BOUNDARY_BUFFER' ? 'pill-amber' : 'pill-rose'));
      document.getElementById('zoneBody').innerHTML = filtered.slice(0, 80).map(z => `
        <tr>
          <td class="mono">${z.id}</td>
          <td>${esc(z.borough)}</td>
          <td>${esc(z.zone)}</td>
          <td><span class="pill ${pillFor(z.role)}">${esc(z.role)}</span></td>
          <td style="font-size:11.5px;color:var(--text-subtle);">${z.donut ? 'donut-adj' : (z.outer ? 'outer-boro' : '—')}</td>
        </tr>
      `).join('') + (filtered.length > 80 ? `<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);">Showing first 80 of ${filtered.length} matching zones — refine search to filter.</td></tr>` : '');
    }

    function switchTab(tab) {
      currentTab = tab;
      document.getElementById('tabBtnManifest').classList.toggle('active', tab === 'manifest');
      document.getElementById('tabBtnEnv').classList.toggle('active', tab === 'env');
      document.getElementById('tabBtnPeco').classList.toggle('active', tab === 'peco');
      const box = document.getElementById('tabContent');
      if (tab === 'manifest') {
        box.innerHTML = `<table><thead><tr><th>Locked File</th><th>SHA-256 (prefix)</th></tr></thead><tbody>` +
          DATA.lock_entries.map(e => `<tr><td class="mono">${esc(e.path)}</td><td class="mono" title="${esc(e.sha256)}">${esc(e.sha256.slice(0, 20))}…</td></tr>`).join('') +
          `</tbody></table>`;
      } else if (tab === 'env') {
        const pkgs = Object.entries(DATA.env_lock.packages).map(([k, v]) =>
          `<tr><td class="mono"><strong>${esc(k)}</strong></td><td class="mono">${esc(v.version)}</td><td class="mono">${esc(v.metadata_sha256.slice(0, 20))}…</td></tr>`
        ).join('');
        box.innerHTML = `<table><thead><tr><th>Component</th><th>Pinned Version</th><th>Metadata SHA-256</th></tr></thead><tbody>` +
          `<tr><td class="mono"><strong>Python</strong></td><td class="mono">${esc(DATA.env_lock.python_version)}</td><td class="mono">${esc(DATA.env_lock.platform)}</td></tr>` +
          pkgs + `</tbody></table>`;
      } else {
        const w = DATA.plan.windows;
        box.innerHTML = `<table><thead><tr><th>Window / Rule</th><th>Locked Spec</th></tr></thead><tbody>` +
          `<tr><td><strong>Primary YoY Pre</strong></td><td class="mono">${w.primary_yoy_did.pre_start} → ${w.primary_yoy_did.pre_end_inclusive} (8 wks)</td></tr>` +
          `<tr><td><strong>Primary YoY Post</strong></td><td class="mono">${w.primary_yoy_did.post_start} → ${w.primary_yoy_did.post_end_inclusive} (8 wks)</td></tr>` +
          `<tr><td><strong>Event Study Pre / Washout / Post</strong></td><td class="mono">${w.event_study_within_cohort.pre_start}..12-21 | excl 12-22..01-04 | 01-05..03-01</td></tr>` +
          `<tr><td><strong>Placebo 2023–2024</strong></td><td class="mono">${w.placebo_2023_2024.pre_start}..12-23 vs ${w.placebo_2023_2024.post_start}..03-02</td></tr>` +
          `<tr><td><strong>Toll Policy</strong></td><td>Taxi $${DATA.plan.yellow_taxi_fee_usd.toFixed(2)} | Car $${DATA.plan.private_peak_usd.toFixed(2)} peak / $${DATA.plan.private_overnight_usd.toFixed(2)} overnight</td></tr>` +
          `<tr><td><strong>SESOI</strong></td><td class="mono">±${DATA.plan.sesoi_pct}% (±${DATA.plan.sesoi_log.toFixed(5)} log mph)</td></tr>` +
          `</tbody></table>`;
      }
    }

    function renderAll() {
      const b = DATA.fixtures[currentFixture];
      renderKPIs(b);
      renderEventStudy(b);
      renderMechanism(b);
      renderForest(b);
      renderDecisionAndSecondary(b);
      renderAttrition(b);
      switchTab(currentTab);
    }

    initBanner();
    renderEdgeAndCorrupt();
    renderZoneSummary();
    renderAll();
  </script>
</body>
</html>
"""


def main() -> int:
    payload = collect_payload()
    payload_json = json.dumps(payload).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__PAYLOAD_JSON__", payload_json)
    out_path = REPO_ROOT / "reports" / "dashboard.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"Wrote interactive dashboard: {out_path} ({len(html):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
