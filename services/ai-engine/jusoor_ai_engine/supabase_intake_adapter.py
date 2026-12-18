"""Safe Supabase intake adapter for autonomous triage (non-PII & synthetic_only modes)."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from typing import Any, Mapping, Sequence
import urllib.request

from jusoor_ai_engine.triage_runner import (
    DEFAULT_SYNTHETIC_RECORDS,
    PII_FIELD_NAMES as RUNNER_PII_FIELD_NAMES,
    run_autonomous_triage,
)

DEFAULT_TRIAGE_MODE = "synthetic_only"
VALID_TRIAGE_MODES: frozenset[str] = frozenset({"synthetic_only", "read_only_non_pii"})

FORBIDDEN_TABLES: tuple[str, ...] = ("request_pii",)

ALLOWED_SELECT_FIELDS: str = (
    "id,tracking_code,status,governorate,district,camp,"
    "housing_type,priority_level,created_at,request_needs(category,urgency)"
)

PII_FIELD_NAMES: frozenset[str] = RUNNER_PII_FIELD_NAMES | frozenset(
    {
        "head_name",
        "phone",
        "email",
        "request_pii",
    }
)

_PRIORITY_SCORE_MAP: dict[str, int] = {
    "critical": 95,
    "urgent": 88,
    "high": 82,
    "medium": 65,
    "normal": 60,
    "low": 40,
}


def get_triage_mode(mode: str | None = None) -> str:
    """Resolve and validate SUPABASE_TRIAGE_MODE (defaults to synthetic_only)."""
    resolved = (
        mode if mode is not None else os.getenv("SUPABASE_TRIAGE_MODE", DEFAULT_TRIAGE_MODE)
    ).strip().lower()
    if not resolved:
        resolved = DEFAULT_TRIAGE_MODE
    if resolved not in VALID_TRIAGE_MODES:
        raise ValueError(
            f"Unsupported SUPABASE_TRIAGE_MODE: {resolved!r}. "
            f"Expected one of {sorted(VALID_TRIAGE_MODES)}."
        )
    return resolved


def strip_pii(record: Any) -> Any:
    """Recursively remove any PII keys (head_name, phone, email, etc.) from records."""
    if isinstance(record, Mapping):
        cleaned: dict[str, Any] = {}
        for key, value in record.items():
            if str(key).strip().lower() in PII_FIELD_NAMES:
                continue
            cleaned[str(key)] = strip_pii(value)
        return cleaned
    if isinstance(record, list):
        return [strip_pii(item) for item in record]
    return record


def assert_no_forbidden_table(url_or_query: str) -> None:
    """Raise ValueError if any forbidden PII table (such as request_pii) appears."""
    lowered = url_or_query.lower()
    for table in FORBIDDEN_TABLES:
        if table in lowered:
            raise ValueError(
                f"Security policy violation: querying forbidden table {table!r} is strictly prohibited."
            )


def build_non_pii_rest_url(base_url: str, *, limit: int = 50) -> str:
    """Build a read-only Supabase REST URL restricted to non-PII registration_requests fields."""
    cleaned_base = base_url.strip().rstrip("/")
    if not cleaned_base:
        raise ValueError("JUSOOR_SB_URL is required in read_only_non_pii mode.")
    assert_no_forbidden_table(cleaned_base)

    bounded_limit = max(1, min(int(limit), 500))
    url = (
        f"{cleaned_base}/rest/v1/registration_requests"
        f"?select={ALLOWED_SELECT_FIELDS}&order=created_at.desc&limit={bounded_limit}"
    )
    assert_no_forbidden_table(url)
    return url


def _resolve_vulnerability_score(
    priority_level: Any,
    needs: Sequence[Mapping[str, Any]],
) -> int:
    if isinstance(priority_level, (int, float)) and not isinstance(priority_level, bool):
        return max(0, min(100, int(priority_level)))
    if priority_level is not None:
        key = str(priority_level).strip().lower()
        if key in _PRIORITY_SCORE_MAP:
            return _PRIORITY_SCORE_MAP[key]
        if key.isdigit():
            return max(0, min(100, int(key)))

    for need in needs:
        urgency = str(need.get("urgency", "")).strip().lower()
        if urgency in _PRIORITY_SCORE_MAP:
            return _PRIORITY_SCORE_MAP[urgency]
    return 60


def map_registration_request_to_triage_record(row: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a registration_requests row into a non-PII SYN-* record for triage_runner."""
    sanitized = strip_pii(row)
    assert_no_forbidden_table(json.dumps(sanitized, ensure_ascii=False))

    raw_tracking = str(sanitized.get("tracking_code") or "").strip()
    raw_id = str(sanitized.get("id") or "").strip()
    base_identifier = raw_tracking or raw_id or "UNKNOWN"
    record_id = (
        base_identifier
        if base_identifier.startswith("SYN-")
        else f"SYN-{base_identifier}"
    )

    region_parts = [
        str(sanitized.get(field) or "").strip()
        for field in ("governorate", "district", "camp")
        if str(sanitized.get(field) or "").strip()
    ]
    region = "-".join(region_parts)

    raw_needs = sanitized.get("request_needs")
    needs_list: list[Mapping[str, Any]]
    if isinstance(raw_needs, list):
        needs_list = [n for n in raw_needs if isinstance(n, Mapping)]
    elif isinstance(raw_needs, Mapping):
        needs_list = [raw_needs]
    else:
        needs_list = []

    need_category = str(needs_list[0].get("category") or "general").strip() if needs_list else "general"
    vulnerability_score = _resolve_vulnerability_score(
        sanitized.get("priority_level"),
        needs_list,
    )

    household_raw = sanitized.get("household_size")
    household_size = int(household_raw) if isinstance(household_raw, int) and household_raw > 0 else 1

    contact_hash = f"syn-hash-{sha256(record_id.encode('utf-8')).hexdigest()[:12]}"

    triage_record: dict[str, Any] = {
        "record_id": record_id,
        "household_size": household_size,
        "region": region,
        "need_category": need_category or "general",
        "vulnerability_score": vulnerability_score,
        "contact_hash": contact_hash,
        "status": str(sanitized.get("status") or "pending"),
        "housing_type": str(sanitized.get("housing_type") or ""),
        "created_at": str(sanitized.get("created_at") or ""),
    }
    return strip_pii(triage_record)


def fetch_non_pii_registration_requests(
    *,
    sb_url: str | None = None,
    service_key: str | None = None,
    limit: int = 50,
    timeout: int = 15,
) -> list[dict[str, Any]]:
    """Fetch read-only non-PII records from registration_requests & request_needs."""
    url_base = (sb_url if sb_url is not None else os.getenv("JUSOOR_SB_URL", "")).strip()
    key = (
        service_key
        if service_key is not None
        else os.getenv("JUSOOR_SB_SERVICE_KEY", "")
    ).strip()

    if not url_base or not key:
        raise ValueError(
            "JUSOOR_SB_URL and JUSOOR_SB_SERVICE_KEY must be set in read_only_non_pii mode."
        )

    rest_url = build_non_pii_rest_url(url_base, limit=limit)
    assert_no_forbidden_table(rest_url)

    req = urllib.request.Request(
        rest_url,
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_body = resp.read().decode("utf-8")

    parsed = json.loads(raw_body)
    if not isinstance(parsed, list):
        raise ValueError("Expected JSON array from Supabase registration_requests endpoint.")

    return [strip_pii(item) for item in parsed if isinstance(item, Mapping)]


def load_triage_records(
    *,
    mode: str | None = None,
    sb_url: str | None = None,
    service_key: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Load non-PII triage records according to SUPABASE_TRIAGE_MODE."""
    active_mode = get_triage_mode(mode)
    if active_mode == "synthetic_only":
        return [strip_pii(dict(rec)) for rec in DEFAULT_SYNTHETIC_RECORDS]

    raw_rows = fetch_non_pii_registration_requests(
        sb_url=sb_url,
        service_key=service_key,
        limit=limit,
    )
    return [map_registration_request_to_triage_record(row) for row in raw_rows]


def run_supabase_triage(
    *,
    mode: str | None = None,
    sb_url: str | None = None,
    service_key: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Load records via the safe Supabase adapter and run autonomous triage."""
    active_mode = get_triage_mode(mode)
    records = load_triage_records(
        mode=active_mode,
        sb_url=sb_url,
        service_key=service_key,
        limit=limit,
    )
    sanitized_records = [strip_pii(rec) for rec in records]
    triage_result = run_autonomous_triage(records=sanitized_records)
    return {
        **triage_result,
        "adapter_mode": active_mode,
        "pii_included": False,
    }
