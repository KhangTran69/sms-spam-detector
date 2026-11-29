"""Shared markers for private derivatives, not an authorization mechanism."""

from __future__ import annotations

import re

PRIVATE_COLUMNS = frozenset(
    {
        "consent_record_id",
        "consent_version",
        "donation_record_digest",
        "consent_active",
        "consent_notice_version",
        "model_research_consent",
        "consent_verified",
        "review_consent",
        "authorized_to_share",
        "consent_scope",
        "consent_date",
        "retention_until",
        "consented_at",
        "eligible_for_modeling",
    }
)
PROVENANCE_FIELDS = frozenset({"source", "data_source", "dataset_id", "license", "licence", "usage_terms", "record_id"})


def canonical_column(value: str) -> str:
    return value.strip().lower().replace(" ", "_")


def private_provenance_value(field: str, value: str) -> bool:
    field = canonical_column(field)
    value = value.strip().casefold()
    if field in {"source", "data_source"}:
        return value == "donation_intake" or value.startswith("consented_batch_")
    if field == "dataset_id":
        return value == "local-consented-donation"
    if field in {"license", "licence", "usage_terms"}:
        return value == "consented-private"
    return field == "record_id" and bool(re.fullmatch(r"donation_[a-f0-9]{64}", value))
