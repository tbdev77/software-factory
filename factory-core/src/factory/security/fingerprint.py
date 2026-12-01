"""Deterministic incident fingerprinting for deduplication and regression detection."""

from __future__ import annotations

import hashlib
import re

from factory.models.domain import TelemetryEvent

HEX_ADDR_RE = re.compile(r"0x[0-9a-fA-F]+")
UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
ISO_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
NUM_ID_RE = re.compile(r"\b\d{4,}\b")


def normalize_trace(text: str) -> str:
    """Strip volatile runtime values (UUIDs, timestamps, memory addresses, numeric IDs)."""
    normalized = HEX_ADDR_RE.sub("<HEX>", text)
    normalized = UUID_RE.sub("<UUID>", normalized)
    normalized = ISO_TS_RE.sub("<TS>", normalized)
    normalized = NUM_ID_RE.sub("<NUM>", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    return normalized


def compute_fingerprint(event: TelemetryEvent) -> str:
    """Compute a stable SHA-256 prefix fingerprint for deduplicating incidents."""
    # Extract the most informative bottom frames of the stack trace when present
    trace_lines = [line.strip() for line in event.stack_trace.splitlines() if line.strip()]
    key_trace = "\n".join(trace_lines[-4:]) if trace_lines else event.message

    canonical = "|".join(
        [
            event.project_id.lower(),
            event.service_name.lower(),
            event.error_type.lower(),
            normalize_trace(key_trace)[:500],
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
