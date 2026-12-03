"""Supabase PostgreSQL database client and query helpers for TraceGuard."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from supabase import Client, create_client

# Load environment variables from TraceGuard/.env
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

_client: Optional[Client] = None


def get_supabase() -> Client:
    """Return a singleton Supabase client authenticated with the service_role key."""
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in TraceGuard/.env"
            )
        _client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    return _client


def check_database_health() -> Dict[str, Any]:
    """Verify live connectivity to Supabase PostgreSQL."""
    try:
        sb = get_supabase()
        resp = sb.table("sessions").select("session_id", count="exact").limit(1).execute()
        return {
            "connected": True,
            "provider": "supabase_postgresql",
            "sessions_count": resp.count if resp.count is not None else 0,
        }
    except Exception as exc:
        return {
            "connected": False,
            "provider": "supabase_postgresql",
            "error": str(exc),
        }


def fetch_all_rows(
    table: str,
    columns: str = "*",
    filters: Optional[Dict[str, Any]] = None,
    in_filters: Optional[Dict[str, List[Any]]] = None,
    order_by: Optional[str] = None,
    desc: bool = False,
    page_size: int = 1000,
) -> List[Dict[str, Any]]:
    """Fetch all matching rows from a Supabase table using range pagination.

    Chunks large `in_filters` lists to avoid PostgREST URL length limits.
    """
    sb = get_supabase()

    # If an in_filter has many values (e.g. > 25 session_ids), chunk requests safely
    if in_filters:
        for col, vals in in_filters.items():
            if not vals:
                return []
            if len(vals) > 25:
                combined: List[Dict[str, Any]] = []
                for idx in range(0, len(vals), 25):
                    sub_in = dict(in_filters)
                    sub_in[col] = vals[idx : idx + 25]
                    combined.extend(
                        fetch_all_rows(
                            table=table,
                            columns=columns,
                            filters=filters,
                            in_filters=sub_in,
                            order_by=order_by,
                            desc=desc,
                            page_size=page_size,
                        )
                    )
                if order_by and combined:
                    combined.sort(key=lambda r: r.get(order_by) or 0, reverse=desc)
                return combined

    rows: List[Dict[str, Any]] = []
    offset = 0

    while True:
        query = sb.table(table).select(columns)
        if filters:
            for col, val in filters.items():
                if val is not None:
                    query = query.eq(col, val)
        if in_filters:
            for col, vals in in_filters.items():
                if not vals:
                    return []
                query = query.in_(col, vals)
        if order_by:
            query = query.order(order_by, desc=desc)
        query = query.range(offset, offset + page_size - 1)
        resp = query.execute()
        batch = resp.data or []
        rows.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size

    return rows


def insert_in_chunks(
    table: str, records: List[Dict[str, Any]], chunk_size: int = 500
) -> int:
    """Insert records into Supabase in safe batch sizes."""
    if not records:
        return 0
    sb = get_supabase()
    total = 0
    for idx in range(0, len(records), chunk_size):
        chunk = records[idx : idx + chunk_size]
        sb.table(table).insert(chunk).execute()
        total += len(chunk)
    return total
