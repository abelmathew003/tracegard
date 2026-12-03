"""Supabase PostgreSQL REST client and query helpers for TraceGuard.

Uses a lightweight, persistent httpx client directly against Supabase PostgREST (/rest/v1)
with connection pooling and automatic retries—eliminating heavy SDK bloat on serverless
runtimes while keeping Supabase reliably connected locally and in production.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


class SupabaseConfigError(RuntimeError):
    """Raised when required Supabase environment variables are missing."""


@dataclass
class SupabaseResponse:
    data: List[Dict[str, Any]]
    count: Optional[int] = None


class SupabaseQueryBuilder:
    """Fluent PostgREST query builder compatible with supabase-py table calls."""

    def __init__(self, client: "SupabaseRestClient", table: str) -> None:
        self._client = client
        self._table = table
        self._method = "GET"
        self._select = "*"
        self._count_mode: Optional[str] = None
        self._filters: List[Tuple[str, str]] = []
        self._orders: List[str] = []
        self._limit: Optional[int] = None
        self._range: Optional[Tuple[int, int]] = None
        self._payload: Any = None
        self._on_conflict: Optional[str] = None
        self._prefer: List[str] = []

    def select(self, columns: str = "*", count: Optional[str] = None) -> "SupabaseQueryBuilder":
        self._method = "GET"
        self._select = columns
        self._count_mode = count
        return self

    def insert(self, payload: Any) -> "SupabaseQueryBuilder":
        self._method = "POST"
        self._payload = payload
        self._prefer.append("return=representation")
        return self

    def upsert(self, payload: Any, on_conflict: Optional[str] = None) -> "SupabaseQueryBuilder":
        self._method = "POST"
        self._payload = payload
        self._on_conflict = on_conflict
        self._prefer.extend(["resolution=merge-duplicates", "return=representation"])
        return self

    def update(self, payload: Dict[str, Any]) -> "SupabaseQueryBuilder":
        self._method = "PATCH"
        self._payload = payload
        self._prefer.append("return=representation")
        return self

    def delete(self) -> "SupabaseQueryBuilder":
        self._method = "DELETE"
        self._prefer.append("return=representation")
        return self

    def eq(self, column: str, value: Any) -> "SupabaseQueryBuilder":
        val_str = str(value).lower() if isinstance(value, bool) else str(value)
        self._filters.append((column, f"eq.{val_str}"))
        return self

    def in_(self, column: str, values: List[Any]) -> "SupabaseQueryBuilder":
        formatted = ",".join(f'"{str(v)}"' if isinstance(v, str) else str(v) for v in values)
        self._filters.append((column, f"in.({formatted})"))
        return self

    def order(self, column: str, desc: bool = False) -> "SupabaseQueryBuilder":
        self._orders.append(f"{column}.{'desc' if desc else 'asc'}")
        return self

    def limit(self, count: int) -> "SupabaseQueryBuilder":
        self._limit = count
        return self

    def range(self, start: int, end: int) -> "SupabaseQueryBuilder":
        self._range = (start, end)
        return self

    def execute(self) -> SupabaseResponse:
        params: List[Tuple[str, str]] = []
        if self._method == "GET":
            params.append(("select", self._select))
        for col, expr in self._filters:
            params.append((col, expr))
        if self._orders:
            params.append(("order", ",".join(self._orders)))
        if self._limit is not None:
            params.append(("limit", str(self._limit)))
        if self._on_conflict:
            params.append(("on_conflict", self._on_conflict))

        headers: Dict[str, str] = {}
        prefer = list(self._prefer)
        if self._count_mode == "exact":
            prefer.append("count=exact")
        if prefer:
            headers["Prefer"] = ",".join(prefer)
        if self._range is not None:
            headers["Range"] = f"{self._range[0]}-{self._range[1]}"
            headers["Range-Unit"] = "items"

        return self._client._request(
            method=self._method,
            table=self._table,
            params=params,
            json_body=self._payload,
            extra_headers=headers,
        )


class SupabaseRestClient:
    """Persistent, retry-capable PostgREST client for Supabase."""

    def __init__(self, url: str, service_role_key: str) -> None:
        self.base_url = url.rstrip("/") + "/rest/v1"
        self.service_role_key = service_role_key
        self._http = httpx.Client(
            timeout=httpx.Timeout(20.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=25),
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
                "Content-Type": "application/json",
            },
        )

    def table(self, name: str) -> SupabaseQueryBuilder:
        return SupabaseQueryBuilder(self, name)

    def _request(
        self,
        method: str,
        table: str,
        params: List[Tuple[str, str]],
        json_body: Any = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> SupabaseResponse:
        url = f"{self.base_url}/{table}"
        last_exc: Optional[Exception] = None

        for attempt in range(3):
            try:
                resp = self._http.request(
                    method=method,
                    url=url,
                    params=params,
                    json=json_body,
                    headers=extra_headers,
                )
                if resp.status_code >= 500 and attempt < 2:
                    time.sleep(0.25 * (attempt + 1))
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(
                        f"Supabase PostgREST error ({resp.status_code}) on '{table}': {resp.text}"
                    )

                total_count: Optional[int] = None
                content_range = resp.headers.get("content-range") or resp.headers.get("Content-Range")
                if content_range and "/" in content_range:
                    total_part = content_range.split("/")[-1]
                    if total_part.isdigit():
                        total_count = int(total_part)

                data = resp.json() if resp.content else []
                if isinstance(data, dict):
                    data = [data]
                return SupabaseResponse(data=data, count=total_count)
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.25 * (attempt + 1))
                    continue
                raise RuntimeError(f"Supabase network error on '{table}': {exc}") from exc

        raise RuntimeError(f"Supabase request failed on '{table}': {last_exc}")


_client: Optional[SupabaseRestClient] = None


def get_supabase() -> SupabaseRestClient:
    """Return a singleton Supabase REST client authenticated with the service_role key."""
    global _client
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not key:
        missing = [
            name
            for name, val in [("SUPABASE_URL", url), ("SUPABASE_SERVICE_ROLE_KEY", key)]
            if not val
        ]
        raise SupabaseConfigError(
            f"Missing required Supabase environment variable(s): {', '.join(missing)}. "
            "Add them in Vercel Project Settings -> Environment Variables (or TraceGuard/.env locally)."
        )
    if _client is None or _client.base_url != url.rstrip("/") + "/rest/v1":
        _client = SupabaseRestClient(url, key)
    return _client


def check_database_health() -> Dict[str, Any]:
    """Verify live connectivity to Supabase PostgreSQL."""
    try:
        sb = get_supabase()
        resp = sb.table("sessions").select("session_id", count="exact").limit(1).execute()
        return {
            "connected": True,
            "provider": "supabase_postgresql",
            "sessions_count": resp.count if resp.count is not None else len(resp.data),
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
    """Fetch all matching rows from a Supabase table using range pagination."""
    sb = get_supabase()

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
