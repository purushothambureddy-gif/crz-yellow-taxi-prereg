"""Reproducible environment lockfile and preregistration SHA-256 manifest tools."""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import platform
import sys
from pathlib import Path
from typing import Any

from .config import sha256_file

RUNTIME_PACKAGES = ("numpy", "scipy")


def _package_snapshot(name: str) -> dict[str, Any]:
    dist = md.distribution(name)
    meta_text = dist.read_text("METADATA") or ""
    record_text = dist.read_text("RECORD") or ""
    return {
        "name": dist.metadata.get("Name", name),
        "version": dist.version,
        "metadata_sha256": hashlib.sha256(meta_text.encode("utf-8")).hexdigest(),
        "record_sha256": hashlib.sha256(record_text.encode("utf-8")).hexdigest(),
        "requires_runtime": [
            r for r in (dist.requires or []) if "extra ==" not in r
        ],
    }


def build_environment_lock() -> dict[str, Any]:
    """Capture exact local interpreter, platform, and pinned runtime package hashes."""
    return {
        "lock_schema_version": "1.0.0",
        "python": {
            "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "major_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
            "implementation": platform.python_implementation(),
            "full_version": sys.version,
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "packages": {pkg: _package_snapshot(pkg) for pkg in RUNTIME_PACKAGES},
        "optional_extras": {
            "parquet": ["pyarrow>=18.0.0  # optional, needed only for real TLC .parquet files"]
        },
    }


def write_environment_locks(repo_root: Path) -> dict[str, Any]:
    """Write environment.lock.json and requirements.lock.txt."""
    env = build_environment_lock()
    env_path = repo_root / "environment.lock.json"
    env_path.write_text(json.dumps(env, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Reproducible runtime lockfile for CRZ-YELLOW-2025-PREREG-V1",
        f"# Python: {env['python']['version']} ({env['python']['implementation']})",
        f"# Platform: {env['platform']['platform']} ({env['platform']['machine']})",
        "# Generated offline from installed distributions; verify via `python -m crz_study.cli check-env`.",
        "# Optional real-data Parquet extra: install `pyarrow` separately in an isolated venv post-lock.",
        "",
    ]
    for pkg in RUNTIME_PACKAGES:
        snap = env["packages"][pkg]
        lines.append(f"{snap['name']}=={snap['version']}  # metadata-sha256:{snap['metadata_sha256']}")
    lines.append("")
    (repo_root / "requirements.lock.txt").write_text("\n".join(lines), encoding="utf-8")
    return env


def check_environment_lock(repo_root: Path) -> dict[str, Any]:
    """Verify current interpreter and installed runtime packages match environment.lock.json."""
    lock_path = repo_root / "environment.lock.json"
    locked = json.loads(lock_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    cur_mm = f"{sys.version_info.major}.{sys.version_info.minor}"
    if cur_mm != locked["python"]["major_minor"]:
        errors.append(f"Python minor mismatch: expected {locked['python']['major_minor']}, got {cur_mm}")
    for pkg, expected in locked["packages"].items():
        try:
            actual = _package_snapshot(pkg)
        except md.PackageNotFoundError:
            errors.append(f"Missing required package: {pkg}=={expected['version']}")
            continue
        if actual["version"] != expected["version"]:
            errors.append(f"{pkg} version mismatch: expected {expected['version']}, got {actual['version']}")
        if actual["metadata_sha256"] != expected["metadata_sha256"]:
            errors.append(f"{pkg} METADATA hash mismatch")
    return {"passed": not errors, "errors": errors, "locked_python": locked["python"]["version"]}


def locked_file_list(repo_root: Path) -> list[Path]:
    """Deterministic sorted list of preregistration, contract, and source files to lock."""
    candidates: list[Path] = []
    for rel in (
        "preregistration/PREREGISTRATION.md",
        "preregistration/analysis_plan.json",
        "preregistration/zone_classification.csv",
        "contracts/output_contracts.json",
        "contracts/SCHEMA_CONTRACTS.md",
        "environment.lock.json",
        "requirements.lock.txt",
    ):
        p = repo_root / rel
        if p.is_file():
            candidates.append(p)
    for py_file in sorted((repo_root / "src" / "crz_study").glob("*.py")):
        candidates.append(py_file)
    return sorted(candidates, key=lambda p: p.relative_to(repo_root).as_posix())


def write_lock_manifest(repo_root: Path) -> Path:
    """Write preregistration/LOCK_MANIFEST.sha256 over all locked artifacts."""
    out_path = repo_root / "preregistration" / "LOCK_MANIFEST.sha256"
    lines = [
        "# SHA-256 Lock Manifest for CRZ-YELLOW-2025-PREREG-V1",
        "# Verify via: py -m crz_study.cli verify-lock",
    ]
    for path in locked_file_list(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        lines.append(f"{sha256_file(path)}  {rel}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def verify_lock_manifest(repo_root: Path) -> dict[str, Any]:
    """Verify every SHA-256 entry in preregistration/LOCK_MANIFEST.sha256."""
    manifest_path = repo_root / "preregistration" / "LOCK_MANIFEST.sha256"
    if not manifest_path.is_file():
        return {"passed": False, "checked": 0, "errors": ["LOCK_MANIFEST.sha256 missing"]}
    errors: list[str] = []
    checked = 0
    for raw_line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        expected_hash, rel = line.split("  ", 1)
        target = repo_root / rel
        if not target.is_file():
            errors.append(f"Missing locked file: {rel}")
            continue
        actual_hash = sha256_file(target)
        checked += 1
        if actual_hash != expected_hash:
            errors.append(f"Hash mismatch for {rel}: expected {expected_hash[:12]}, got {actual_hash[:12]}")
    return {"passed": not errors, "checked": checked, "errors": errors}
