"""Configuration loader for locked analysis plan, zones, and contracts."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def find_repo_root(start: Path | None = None) -> Path:
    """Locate repository root containing preregistration/analysis_plan.json."""
    cur = (start or Path(__file__).resolve()).resolve()
    for candidate in [cur, *cur.parents]:
        if (candidate / "preregistration" / "analysis_plan.json").is_file():
            return candidate
    raise FileNotFoundError("Could not locate repository root with preregistration/analysis_plan.json")


def sha256_file(path: Path) -> str:
    """Return lowercase hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class ZoneInfo:
    location_id: int
    borough: str
    zone: str
    service_zone: str
    crz_role: str
    donut_adjacent: bool
    is_outer_borough: bool


@dataclass(frozen=True)
class StudyConfig:
    repo_root: Path
    plan_path: Path
    zones_path: Path
    contracts_path: Path
    plan: dict[str, Any]
    contracts: dict[str, Any]
    zones: dict[int, ZoneInfo]
    plan_sha256: str
    zones_sha256: str

    @property
    def cbd_core_ids(self) -> frozenset[int]:
        return frozenset(z.location_id for z in self.zones.values() if z.crz_role == "CBD_CORE")

    @property
    def non_cbd_control_ids(self) -> frozenset[int]:
        return frozenset(z.location_id for z in self.zones.values() if z.crz_role == "NON_CBD_CONTROL")

    @property
    def boundary_buffer_ids(self) -> frozenset[int]:
        return frozenset(z.location_id for z in self.zones.values() if z.crz_role == "BOUNDARY_BUFFER")

    @property
    def excluded_special_ids(self) -> frozenset[int]:
        return frozenset(z.location_id for z in self.zones.values() if z.crz_role == "EXCLUDED_SPECIAL")


def load_zones(path: Path) -> dict[int, ZoneInfo]:
    """Load locked TLC zone classification CSV."""
    zones: dict[int, ZoneInfo] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required = {"LocationID", "Borough", "Zone", "service_zone", "crz_role", "donut_adjacent", "is_outer_borough"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"zone_classification.csv missing required columns: {sorted(required)}")
        for row in reader:
            loc = int(row["LocationID"])
            zones[loc] = ZoneInfo(
                location_id=loc,
                borough=row["Borough"],
                zone=row["Zone"],
                service_zone=row["service_zone"],
                crz_role=row["crz_role"],
                donut_adjacent=row["donut_adjacent"].strip().lower() == "true",
                is_outer_borough=row["is_outer_borough"].strip().lower() == "true",
            )
    if len(zones) != 265:
        raise ValueError(f"Expected 265 TLC zones in {path}, found {len(zones)}")
    return zones


def load_study_config(repo_root: Path | None = None) -> StudyConfig:
    """Load the single-source-of-truth locked study configuration."""
    root = find_repo_root(repo_root)
    plan_path = root / "preregistration" / "analysis_plan.json"
    zones_path = root / "preregistration" / "zone_classification.csv"
    contracts_path = root / "contracts" / "output_contracts.json"

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    contracts = json.loads(contracts_path.read_text(encoding="utf-8"))
    zones = load_zones(zones_path)

    return StudyConfig(
        repo_root=root,
        plan_path=plan_path,
        zones_path=zones_path,
        contracts_path=contracts_path,
        plan=plan,
        contracts=contracts,
        zones=zones,
        plan_sha256=sha256_file(plan_path),
        zones_sha256=sha256_file(zones_path),
    )
