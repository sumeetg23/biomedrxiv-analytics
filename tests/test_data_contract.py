"""Fail-closed Pydantic v2 data contract validation for Dashboard JSON, Releases Ledger, and Web Parquet.

Runs in CI (`ci.yml`), monthly dataset refresh (`update-dataset.yml`), and right before
GitHub Pages publishing (`deploy-pages.yml` with `REQUIRE_PARQUET_CONTRACT=1`).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Literal

import duckdb
import pytest
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_JSON_PATH = PROJECT_ROOT / "web" / "data" / "dashboard_data.json"
RELEASES_JSON_PATH = PROJECT_ROOT / "web" / "data" / "releases.json"
WEB_PARQUET_DIR = PROJECT_ROOT / "web" / "data" / "parquet"

TRIAL_ID_REGEX = re.compile(
    r"^(NCT\d{8}|ISRCTN\d{6,10}|ChiCTR[A-Za-z0-9-]+|ACTRN\d{14}|(?:EudraCT[:\s-]?)?\d{4}-\d{6}-\d{2})$",
    re.IGNORECASE,
)
SHA256_REGEX = re.compile(r"^[0-9a-f]{64}$")
DOI_PREFIX_REGEX = re.compile(r"^10\.\d{4,9}/\S+$")


class KpiBlock(BaseModel):
    model_config = ConfigDict(extra="allow")

    unique_dois: int = Field(..., ge=50_000)
    version_rows: int = Field(..., ge=50_000)
    overall_pub_rate_pct: float = Field(..., ge=0.0, le=100.0)
    mature_pub_rate_pct: float = Field(..., ge=0.0, le=100.0)
    mature_cohort_cutoff_year: int = Field(..., ge=2020, le=2035)
    median_authors: float = Field(..., gt=0.0, le=500.0)
    avg_versions: float = Field(..., ge=1.0, le=20.0)
    max_versions: int = Field(..., ge=1, le=200)
    withdrawn_count: int = Field(..., ge=0)
    unique_categories: int = Field(..., ge=20, le=200)
    date_min: str
    date_max: str

    @model_validator(mode="after")
    def check_kpi_invariants(self) -> KpiBlock:
        if self.version_rows < self.unique_dois:
            raise ValueError(f"version_rows ({self.version_rows}) < unique_dois ({self.unique_dois})")
        if self.date_min > self.date_max:
            raise ValueError(f"date_min ({self.date_min}) > date_max ({self.date_max})")
        return self


class RorDedupAudit(BaseModel):
    model_config = ConfigDict(extra="allow")

    total_non_null_preprints: int = Field(..., ge=100_000)
    unique_ror_orgs_matched: int = Field(..., ge=1_000)
    coverage_pct: float = Field(..., ge=75.0, le=100.0)
    unique_countries: int = Field(..., ge=100, le=260)


class FeaturedTrialRow(BaseModel):
    model_config = ConfigDict(extra="allow")

    preprint_doi: str
    trial_id: str
    title: str = Field(..., min_length=3)
    server: Literal["biorxiv", "medrxiv"]
    year: int = Field(..., ge=2013, le=2035)
    enrollment: int | None = Field(default=None, ge=0)

    @field_validator("preprint_doi")
    @classmethod
    def check_doi(cls, v: str) -> str:
        if not DOI_PREFIX_REGEX.match(v.strip()):
            raise ValueError(f"Invalid DOI format: {v!r}")
        return v

    @field_validator("trial_id")
    @classmethod
    def check_trial_id(cls, v: str) -> str:
        if not TRIAL_ID_REGEX.match(v.strip()):
            raise ValueError(f"Invalid clinical trial ID: {v!r}")
        return v


class ClinicalTrialsSection(BaseModel):
    model_config = ConfigDict(extra="allow")

    years: list[int] = Field(..., min_length=5)
    featured_trials: list[FeaturedTrialRow] = Field(..., min_length=10)


class DashboardDataContract(BaseModel):
    model_config = ConfigDict(extra="allow")

    generated_at_utc: str = Field(..., min_length=19)
    available_years: list[int] = Field(..., min_length=10)
    available_categories: list[dict] = Field(..., min_length=20)
    mature_cohort_cutoff_year: int = Field(..., ge=2020, le=2035)
    kpis: dict[str, KpiBlock]
    ror_dedup_audit: RorDedupAudit
    clinical_trials: ClinicalTrialsSection

    @field_validator("available_years")
    @classmethod
    def check_years_sorted_and_unique(cls, years: list[int]) -> list[int]:
        if years != sorted(set(years)):
            raise ValueError("available_years must be strictly sorted and unique")
        if years[0] > 2014:
            raise ValueError(f"Unexpected start year: {years[0]}")
        return years

    @model_validator(mode="after")
    def check_all_kpis_present(self) -> DashboardDataContract:
        for key in ("all", "biorxiv", "medrxiv"):
            if key not in self.kpis:
                raise ValueError(f"Missing required KPI server key: {key}")
        all_dois = self.kpis["all"].unique_dois
        if all_dois < 400_000:
            raise ValueError(f"all unique_dois ({all_dois}) dropped below 400,000 floor")
        sum_dois = self.kpis["biorxiv"].unique_dois + self.kpis["medrxiv"].unique_dois
        if sum_dois != all_dois:
            raise ValueError(f"bioRxiv + medRxiv DOIs ({sum_dois}) != all DOIs ({all_dois})")
        return self


class ReleaseEntryContract(BaseModel):
    model_config = ConfigDict(extra="allow")

    tag: str = Field(..., pattern=r"^data-v\d{4}\.\d{2}")
    unique_dois: int = Field(..., ge=100_000)
    gates_passed: bool
    sha256: dict[str, str]

    @field_validator("sha256")
    @classmethod
    def check_sha_map(cls, v: dict[str, str]) -> dict[str, str]:
        for fname, digest in v.items():
            if not SHA256_REGEX.match(digest):
                raise ValueError(f"Invalid SHA-256 digest for {fname}: {digest!r}")
        return v


class ReleasesLedgerContract(BaseModel):
    schema_version: str
    active_release_tag: str
    releases: list[ReleaseEntryContract] = Field(..., min_length=1)


def test_dashboard_json_pydantic_contract() -> None:
    assert DASHBOARD_JSON_PATH.is_file(), f"Missing {DASHBOARD_JSON_PATH}"
    raw = json.loads(DASHBOARD_JSON_PATH.read_text(encoding="utf-8"))
    contract = DashboardDataContract.model_validate(raw)

    # Mature cohort publication rate must reflect right-censoring properly
    assert contract.kpis["all"].mature_pub_rate_pct >= contract.kpis["all"].overall_pub_rate_pct
    assert contract.ror_dedup_audit.coverage_pct >= 75.0


def test_releases_ledger_pydantic_contract() -> None:
    assert RELEASES_JSON_PATH.is_file(), f"Missing {RELEASES_JSON_PATH}"
    raw = json.loads(RELEASES_JSON_PATH.read_text(encoding="utf-8"))
    ledger = ReleasesLedgerContract.model_validate(raw)
    assert all(r.gates_passed for r in ledger.releases)


def _parquet_available() -> bool:
    return (WEB_PARQUET_DIR / "preprints.parquet").is_file()


def test_web_parquet_schema_null_rates_and_invariants() -> None:
    require_parquet = os.environ.get("REQUIRE_PARQUET_CONTRACT", "0") == "1"
    if not _parquet_available():
        if require_parquet:
            pytest.fail(f"REQUIRE_PARQUET_CONTRACT=1 but {WEB_PARQUET_DIR / 'preprints.parquet'} is missing!")
        pytest.skip("web/data/parquet/*.parquet not hydrated in this workspace (set REQUIRE_PARQUET_CONTRACT=1 to fail-closed)")

    con = duckdb.connect(":memory:")
    pq_preprints = (WEB_PARQUET_DIR / "preprints.parquet").as_posix()
    pq_trials = (WEB_PARQUET_DIR / "clinical_trials.parquet").as_posix()
    pq_downstream = (WEB_PARQUET_DIR / "downstream_clinical.parquet").as_posix()

    # 1. Preprints: 0% duplicate DOIs, 0% null DOIs/servers, ROR coverage >= 75%
    total, distinct_dois, null_dois, bad_servers, ror_matched = con.execute(
        f"""
        SELECT
            COUNT(*),
            COUNT(DISTINCT doi),
            SUM(CASE WHEN doi IS NULL OR TRIM(doi) = '' THEN 1 ELSE 0 END),
            SUM(CASE WHEN server NOT IN ('biorxiv', 'medrxiv') OR server IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN country IS NOT NULL AND TRIM(country) <> '' THEN 1 ELSE 0 END)
        FROM read_parquet('{pq_preprints}')
        """
    ).fetchone()
    assert total >= 400_000
    assert total == distinct_dois, f"Duplicate DOIs detected: {total - distinct_dois}"
    assert null_dois == 0, f"Null/empty DOIs detected: {null_dois}"
    assert bad_servers == 0, f"Invalid server values detected: {bad_servers}"
    ror_country_pct = (ror_matched / total) * 100.0
    assert ror_country_pct >= 75.0, f"ROR country coverage dropped to {ror_country_pct:.2f}% (<75%)"

    # 2. Clinical Trials: valid trial ID regexes & non-negative enrollment
    trial_rows = con.execute(
        f"SELECT trial_id, enrollment_count FROM read_parquet('{pq_trials}')"
    ).fetchall()
    assert len(trial_rows) >= 2_500
    invalid_ids = [tid for tid, _ in trial_rows if not tid or not TRIAL_ID_REGEX.match(str(tid).strip())]
    assert not invalid_ids, f"Invalid clinical trial IDs found (sample): {invalid_ids[:5]}"
    neg_enroll = [e for _, e in trial_rows if e is not None and e < 0]
    assert not neg_enroll, f"Negative enrollment values found: {neg_enroll[:5]}"

    # 3. Downstream clinical impact (NIH iCite): valid 1-to-1 published DOIs
    dc_total, dc_distinct, dc_bad_doi = con.execute(
        f"""
        SELECT
            COUNT(*),
            COUNT(DISTINCT LOWER(published_doi)),
            SUM(CASE WHEN published_doi NOT LIKE '10.%/%' OR LENGTH(SPLIT_PART(published_doi, '/', 2)) < 3 THEN 1 ELSE 0 END)
        FROM read_parquet('{pq_downstream}')
        """
    ).fetchone()
    assert dc_total >= 300
    assert dc_total == dc_distinct, f"Duplicate published_doi rows in downstream_clinical: {dc_total - dc_distinct}"
    assert dc_bad_doi == 0, f"Truncated/invalid published_doi rows in downstream_clinical: {dc_bad_doi}"
