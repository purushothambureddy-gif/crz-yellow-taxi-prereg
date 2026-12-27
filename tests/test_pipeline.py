"""Comprehensive unittest suite for the preregistered CRZ Yellow Taxi data-blind pipeline."""

from __future__ import annotations

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from crz_study.cli import run_pipeline
from crz_study.config import load_study_config
from crz_study.contracts import ContractViolationError, validate_outputs
from crz_study.estimators import classify_decision, fit_weighted_twfe, holm_bonferroni
from crz_study.exclusions import apply_exclusions
from crz_study.lockfile import check_environment_lock, verify_lock_manifest
from crz_study.schema import SchemaValidationError, load_raw_records


class TestLocksAndGovernance(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_study_config()

    def test_zone_partition_covers_all_265_official_zones(self) -> None:
        self.assertEqual(len(self.cfg.zones), 265)
        cbd = self.cfg.cbd_core_ids
        non_cbd = self.cfg.non_cbd_control_ids
        buf = self.cfg.boundary_buffer_ids
        spec = self.cfg.excluded_special_ids
        self.assertEqual(len(cbd), 38)
        self.assertEqual(len(buf), 7)
        self.assertEqual(len(spec), 11)
        self.assertEqual(len(non_cbd), 209)
        # Strictly disjoint
        self.assertEqual(len(cbd | non_cbd | buf | spec), 265)
        self.assertFalse(cbd & non_cbd)
        self.assertFalse(cbd & buf)
        self.assertFalse(cbd & spec)

    def test_environment_lock_matches_runtime(self) -> None:
        res = check_environment_lock(self.cfg.repo_root)
        self.assertTrue(res["passed"], msg=str(res["errors"]))

    def test_preregistration_lock_manifest_valid(self) -> None:
        res = verify_lock_manifest(self.cfg.repo_root)
        self.assertTrue(res["passed"], msg=str(res["errors"]))
        self.assertGreaterEqual(res["checked"], 15)

    def test_real_data_directories_clean_pre_unblinding(self) -> None:
        for rel in ("data/raw", "data/interim", "data/processed"):
            entries = sorted(p.name for p in (self.cfg.repo_root / rel).iterdir())
            self.assertEqual(entries, [".gitkeep", "README.md"], msg=f"Unexpected files in {rel}: {entries}")

    def test_preregistration_prose_matches_plan_constants(self) -> None:
        prose = (self.cfg.repo_root / "preregistration" / "PREREGISTRATION.md").read_text(encoding="utf-8")
        self.assertIn(self.cfg.plan["study_id"], prose)
        self.assertIn(self.cfg.plan["windows"]["primary_yoy_did"]["post_start"], prose)
        self.assertIn(self.cfg.plan["blinding_declaration"]["zone_lookup_normalized_sha256"], prose)


class TestStatisticalPrimitives(unittest.TestCase):
    def test_fwl_matches_exact_explicit_dummy_wls(self) -> None:
        rng = np.random.default_rng(42)
        n_g1, n_g2 = 6, 8
        g1_idx = np.repeat(np.arange(n_g1), n_g2)
        g2_idx = np.tile(np.arange(n_g2), n_g1)
        alpha = rng.normal(0, 0.5, n_g1)
        lam = rng.normal(0, 0.3, n_g2)
        x = ((g1_idx >= 3) & (g2_idx >= 4)).astype(float)
        w = rng.uniform(1.0, 10.0, size=len(x))
        y = 1.5 + alpha[g1_idx] + lam[g2_idx] + 0.075 * x + rng.normal(0, 0.05, size=len(x))

        fit = fit_weighted_twfe(
            y, x[:, None], w,
            g1_idx.tolist(), g2_idx.tolist(),
            g1_idx.tolist(), g2_idx.tolist(),
        )

        # Explicit weighted dummy OLS
        d1 = np.eye(n_g1)[g1_idx]
        d2 = np.eye(n_g2)[g2_idx][:, 1:]  # drop one for collinearity
        D = np.column_stack([x, d1, d2])
        sw = np.sqrt(w)
        beta_ols = np.linalg.lstsq(D * sw[:, None], y * sw, rcond=None)[0]
        self.assertAlmostEqual(float(fit.beta[0]), float(beta_ols[0]), places=10)
        self.assertLess(fit.fwl_max_residual, 1e-11)

    def test_holm_bonferroni_monotonic(self) -> None:
        adj = holm_bonferroni([0.005, 0.04, 0.03])
        self.assertAlmostEqual(adj[0], 0.015, places=12)
        self.assertAlmostEqual(adj[2], 0.06, places=12)
        self.assertAlmostEqual(adj[1], 0.06, places=12)

    def test_decision_matrix_all_four_cells(self) -> None:
        s = math.log(1.02)
        self.assertEqual(
            classify_decision(p_value=0.001, ci_low=0.03, ci_high=0.06, tost_p_value=0.99, sesoi_log=s),
            "SUBSTANTIVE_EFFECT",
        )
        self.assertEqual(
            classify_decision(p_value=0.01, ci_low=0.005, ci_high=0.03, tost_p_value=0.40, sesoi_log=s),
            "STATISTICALLY_NONZERO_AMBIGUOUS",
        )
        self.assertEqual(
            classify_decision(p_value=0.60, ci_low=-0.01, ci_high=0.01, tost_p_value=0.002, sesoi_log=s),
            "EQUIVALENT_TO_NULL",
        )
        self.assertEqual(
            classify_decision(p_value=0.40, ci_low=-0.04, ci_high=0.05, tost_p_value=0.30, sesoi_log=s),
            "INCONCLUSIVE",
        )


class TestSyntheticPipelineAndContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_study_config()
        cls.fdir = cls.cfg.repo_root / "fixtures" / "synthetic"

    def test_corrupt_schema_fails_fast(self) -> None:
        with self.assertRaises(SchemaValidationError) as ctx:
            load_raw_records(self.fdir / "raw_corrupt_schema.csv", self.cfg.plan)
        self.assertIn("trip_distance", str(ctx.exception))

    def test_edge_cases_exact_e01_to_e12_conservation(self) -> None:
        raw, mapping = load_raw_records(self.fdir / "raw_edge_cases.csv", self.cfg.plan)
        # Verify Airport_fee alias normalized cleanly to airport_fee
        self.assertIn("airport_fee", mapping)
        res = apply_exclusions(raw, self.cfg)
        self.assertEqual(res.raw_count, 15)
        self.assertEqual(res.retained_count, 3)
        self.assertEqual(len(res.saf_extra_trips), 1)
        self.assertEqual(len(res.cross_cordon_trips), 1)
        self.assertEqual(res.n_excluded_e13_s1, 1)
        by_rule = {r["rule_id"]: r["n_excluded"] for r in res.attrition_rows if r["rule_id"] != "RAW"}
        for i in range(1, 13):
            self.assertEqual(by_rule[f"E{i:02d}"], 1, msg=f"Rule E{i:02d} expected exactly 1 exclusion")

    def test_null_dgp_recorded_contract(self) -> None:
        art = self.cfg.repo_root / "reports" / "synthetic_run_artifacts" / "null_dgp"
        pr = json.loads((art / "primary_results.json").read_text(encoding="utf-8"))
        es = json.loads((art / "event_study.json").read_text(encoding="utf-8"))
        rob = json.loads((art / "robustness_results.json").read_text(encoding="utf-8"))
        self.assertEqual(pr["decision"], "EQUIVALENT_TO_NULL")
        self.assertGreaterEqual(pr["p_value"], 0.05)
        self.assertLess(pr["tost_p_value"], 0.05)
        self.assertTrue(es["pre_trend_pass_05"])
        r8 = next(r for r in rob if r["check_id"] == "R8")
        self.assertGreaterEqual(r8["p_value"], 0.05)

    def test_effect_dgp_recovers_known_effects(self) -> None:
        art = self.cfg.repo_root / "reports" / "synthetic_run_artifacts" / "effect_dgp"
        pr = json.loads((art / "primary_results.json").read_text(encoding="utf-8"))
        sec = json.loads((art / "secondary_results.json").read_text(encoding="utf-8"))
        mech = json.loads((art / "mechanism_results.json").read_text(encoding="utf-8"))
        es = json.loads((art / "event_study.json").read_text(encoding="utf-8"))
        rob = json.loads((art / "robustness_results.json").read_text(encoding="utf-8"))

        # Peak = +6.5%, off-peak = +1.5%; weighted overall ~ +4.5%..+5.5%
        self.assertEqual(pr["decision"], "SUBSTANTIVE_EFFECT")
        self.assertTrue(0.03 < pr["estimate"] < 0.07, msg=f"Unexpected estimate {pr['estimate']}")
        self.assertLess(pr["p_value"], 0.001)
        self.assertLess(pr["p_wild_bootstrap"], 0.01)

        # Secondary S1 (tip crowdout -1.5 pp), S2 (volume drop), S3 (pace reduction)
        sec_map = {s["endpoint_id"]: s for s in sec}
        self.assertTrue(sec_map["S1"]["reject_holm_05"])
        self.assertLess(sec_map["S1"]["estimate"], 0.0)
        self.assertTrue(sec_map["S2"]["reject_holm_05"])
        self.assertLess(sec_map["S2"]["estimate"], 0.0)
        self.assertTrue(sec_map["S3"]["reject_holm_05"])
        self.assertLess(sec_map["S3"]["estimate"], 0.0)

        # Mechanism M1 (peak - offpeak ≈ ln(1.065/1.015) ≈ +0.048)
        self.assertTrue(0.025 < mech["estimate"] < 0.075, msg=f"Unexpected M1 {mech['estimate']}")
        self.assertLess(mech["p_value"], 0.001)

        # Pre-trend passes and R8 placebo stays null; R5 captures spillover (~ +0.025)
        self.assertTrue(es["pre_trend_pass_05"])
        r5 = next(r for r in rob if r["check_id"] == "R5")
        self.assertEqual(r5["status"], "OK")
        self.assertTrue(0.005 < r5["estimate"] < 0.045, msg=f"Unexpected R5 {r5['estimate']}")
        r8 = next(r for r in rob if r["check_id"] == "R8")
        self.assertGreaterEqual(r8["p_value"], 0.05)

    def test_contract_validator_catches_tampering(self) -> None:
        art = self.cfg.repo_root / "reports" / "synthetic_run_artifacts" / "null_dgp"
        pr = json.loads((art / "primary_results.json").read_text(encoding="utf-8"))
        sec = json.loads((art / "secondary_results.json").read_text(encoding="utf-8"))
        mech = json.loads((art / "mechanism_results.json").read_text(encoding="utf-8"))
        es = json.loads((art / "event_study.json").read_text(encoding="utf-8"))
        rob = json.loads((art / "robustness_results.json").read_text(encoding="utf-8"))
        mf = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
        pr["decision"] = "CHERRY_PICKED_INVALID"
        with self.assertRaises(ContractViolationError):
            validate_outputs(
                attrition_rows=[],
                panel_rows=[],
                primary_res=pr,
                secondary_res=sec,
                mechanism_res=mech,
                event_study_res=es,
                robustness_res=rob,
                manifest=mf,
                config=self.cfg,
            )

    def test_pipeline_deterministic_across_reruns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            o1 = run_pipeline(self.fdir / "raw_null_dgp.csv", Path(tmp1), data_mode="synthetic", config=self.cfg)
            o2 = run_pipeline(self.fdir / "raw_null_dgp.csv", Path(tmp2), data_mode="synthetic", config=self.cfg)
            self.assertEqual(o1["primary_results"], o2["primary_results"])
            self.assertEqual(o1["secondary_results"], o2["secondary_results"])
            self.assertEqual(o1["mechanism_results"], o2["mechanism_results"])
            self.assertEqual(o1["event_study"], o2["event_study"])

    def test_walkthrough_notebook_valid_and_executable(self) -> None:
        nb_path = self.cfg.repo_root / "notebooks" / "01_data_blind_walkthrough.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        ns: dict[str, object] = {}
        buf = io.StringIO()
        for cell in nb["cells"]:
            if cell["cell_type"] == "code":
                src = "".join(cell["source"])
                with contextlib.redirect_stdout(buf):
                    exec(compile(src, str(nb_path), "exec"), ns)
        self.assertIn("EQUIVALENT_TO_NULL", buf.getvalue())
        self.assertIn("SUBSTANTIVE_EFFECT", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
