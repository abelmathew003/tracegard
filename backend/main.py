"""TraceGuard FastAPI Application — Multimodal Behavioural Intelligence Backend."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

# Ensure backend directory is on sys.path across all ASGI/serverless runners (e.g. Vercel)
_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from auth import create_access_token, require_admin, verify_admin_credentials
from browser_tracker import normalize_browser_events
from database import (
    SupabaseConfigError,
    check_database_health,
    fetch_all_rows,
    get_supabase,
    insert_in_chunks,
)
from export import (
    build_complete_json_bundle,
    build_export_rows,
    get_metadata_payload,
    rows_to_csv_bytes,
    sync_dataset_to_disk,
)
from feature_extraction import process_and_store_session_features
from keyboard_tracker import normalize_keyboard_events
from models import (
    BOT_SIMULATION_DESCRIPTIONS,
    BotSimulationType,
    CompletionStatus,
    DataOrigin,
    PRACTICE_TEXT_PROMPTS,
    QualityStatus,
    SessionLabel,
    SessionType,
)
from mouse_tracker import normalize_mouse_events
from preprocessing import validate_session_quality
from schemas import (
    AdminLoginIn,
    BotSimulationRequest,
    ConsentSessionCreate,
    EventBatchIn,
    SessionCompleteIn,
)

app = FastAPI(
    title="TraceGuard API",
    description="Multimodal Behavioural Intelligence Platform for Real-Time Bot Detection",
    version="1.0.0",
)

cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
if os.getenv("VERCEL_URL"):
    cors_origins.append(f"https://{os.getenv('VERCEL_URL')}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(SupabaseConfigError)
async def supabase_config_exception_handler(request: Request, exc: SupabaseConfigError) -> JSONResponse:
    """Return structured 503 JSON when Supabase env vars are not yet configured."""
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Ensure unhandled backend errors always return structured JSON with diagnostics."""
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc)},
    )


def _get_session_or_404(session_id: str) -> Dict[str, Any]:
    sb = get_supabase()
    resp = sb.table("sessions").select("*").eq("session_id", session_id).limit(1).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    return resp.data[0]


def _ingest_event_batch(session_id: str, batch: EventBatchIn) -> Dict[str, int]:
    session = _get_session_or_404(session_id)
    if session["completion_status"] in (
        CompletionStatus.COMPLETED.value,
        CompletionStatus.WITHDRAWN.value,
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot ingest events for session with status '{session['completion_status']}'.",
        )
    if session["session_type"] == SessionType.HUMAN_COLLECTION.value and not (
        session.get("consent_given") and session.get("age_confirmed")
    ):
        raise HTTPException(
            status_code=403,
            detail="Tracking blocked: participant consent and age confirmation are required.",
        )

    sb = get_supabase()

    # Fetch last event per modality to maintain continuous kinematic/interval deltas across batches
    prev_mouse = None
    last_mouse_click_ts = None
    if batch.mouse_events:
        m_resp = (
            sb.table("mouse_events")
            .select("timestamp,x_position,y_position,speed,acceleration,direction")
            .eq("session_id", session_id)
            .order("timestamp", desc=True)
            .limit(1)
            .execute()
        )
        if m_resp.data:
            prev_mouse = m_resp.data[0]
        mc_resp = (
            sb.table("mouse_events")
            .select("timestamp")
            .eq("session_id", session_id)
            .eq("event_type", "click")
            .order("timestamp", desc=True)
            .limit(1)
            .execute()
        )
        if mc_resp.data:
            last_mouse_click_ts = float(mc_resp.data[0]["timestamp"])

    last_kbd_ts = None
    if batch.keyboard_events:
        k_resp = (
            sb.table("keyboard_events")
            .select("timestamp")
            .eq("session_id", session_id)
            .eq("event_type", "keydown")
            .order("timestamp", desc=True)
            .limit(1)
            .execute()
        )
        if k_resp.data:
            last_kbd_ts = float(k_resp.data[0]["timestamp"])

    last_br_click_ts = None
    if batch.browser_events:
        bc_resp = (
            sb.table("browser_events")
            .select("timestamp")
            .eq("session_id", session_id)
            .eq("event_type", "button_click")
            .order("timestamp", desc=True)
            .limit(1)
            .execute()
        )
        if bc_resp.data:
            last_br_click_ts = float(bc_resp.data[0]["timestamp"])

    mouse_rows = normalize_mouse_events(
        session_id, batch.mouse_events, prev_event=prev_mouse, last_click_ts=last_mouse_click_ts
    )
    kbd_rows = normalize_keyboard_events(
        session_id, batch.keyboard_events, last_keydown_ts=last_kbd_ts
    )
    browser_rows = normalize_browser_events(
        session_id,
        batch.browser_events,
        base_sequence_index=int(session.get("browser_event_count") or 0),
        last_click_ts=last_br_click_ts,
    )

    m_inserted = insert_in_chunks("mouse_events", mouse_rows)
    k_inserted = insert_in_chunks("keyboard_events", kbd_rows)
    b_inserted = insert_in_chunks("browser_events", browser_rows)

    new_mouse_total = int(session.get("mouse_event_count") or 0) + m_inserted
    new_kbd_total = int(session.get("keyboard_event_count") or 0) + k_inserted
    new_br_total = int(session.get("browser_event_count") or 0) + b_inserted
    new_clicks = int(session.get("click_count") or 0) + sum(
        1 for r in mouse_rows if r["event_type"] == "click"
    ) + sum(1 for r in browser_rows if r["event_type"] == "button_click")
    new_scrolls = int(session.get("scroll_event_count") or 0) + sum(
        1 for r in mouse_rows if r["event_type"] == "wheel"
    ) + sum(1 for r in browser_rows if r["event_type"] == "scroll")

    sb.table("sessions").update(
        {
            "mouse_event_count": new_mouse_total,
            "keyboard_event_count": new_kbd_total,
            "browser_event_count": new_br_total,
            "click_count": new_clicks,
            "scroll_event_count": new_scrolls,
            "total_interactions": new_mouse_total + new_kbd_total + new_br_total,
        }
    ).eq("session_id", session_id).execute()

    return {
        "mouse_inserted": m_inserted,
        "keyboard_inserted": k_inserted,
        "browser_inserted": b_inserted,
    }


def _is_playwright_available() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "TraceGuard API",
        "database": check_database_health(),
        "playwright_available": _is_playwright_available(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/prompts")
def get_practice_prompts() -> Dict[str, Any]:
    """Return non-sensitive practice prompts and bot simulation metadata."""
    return {
        "prompts": PRACTICE_TEXT_PROMPTS,
        "bot_simulation_types": [
            {"id": k, "description": v} for k, v in BOT_SIMULATION_DESCRIPTIONS.items()
        ],
    }


@app.post("/api/sessions", status_code=status.HTTP_201_CREATED)
def create_session(payload: ConsentSessionCreate) -> Dict[str, Any]:
    """Create a consented human session or a controlled automated bot session."""
    session_id = f"TG-{uuid.uuid4().hex[:12].upper()}"
    is_bot = payload.session_type == SessionType.AUTOMATED_BOT
    label = SessionLabel.BOT.value if is_bot else SessionLabel.HUMAN.value
    origin = DataOrigin.SCRIPTED_BOT.value if is_bot else DataOrigin.REAL_HUMAN.value

    record = {
        "session_id": session_id,
        "participant_id": payload.participant_id,
        "session_type": payload.session_type.value,
        "session_label": label,
        "simulation_type": payload.simulation_type.value if payload.simulation_type else None,
        "data_origin": origin,
        "consent_given": True if is_bot else bool(payload.consent_given),
        "age_confirmed": True if is_bot else bool(payload.age_confirmed),
        "start_time": datetime.now(timezone.utc).isoformat(),
        "completion_status": CompletionStatus.IN_PROGRESS.value,
        "quality_status": QualityStatus.PENDING.value,
        "quality_warnings": [],
        "metadata": payload.metadata,
    }

    sb = get_supabase()
    sb.table("sessions").insert(record).execute()
    return {"session": record}


@app.post("/api/sessions/{session_id}/events")
def ingest_events(session_id: str, batch: EventBatchIn) -> Dict[str, Any]:
    counts = _ingest_event_batch(session_id, batch)
    return {"status": "ingested", "session_id": session_id, **counts}


@app.websocket("/ws/collect/{session_id}")
async def websocket_collect(websocket: WebSocket, session_id: str) -> None:
    """Real-time WebSocket ingestion endpoint for live telemetry streaming."""
    await websocket.accept()
    try:
        _get_session_or_404(session_id)
        await websocket.send_json({"type": "connected", "session_id": session_id})
        while True:
            raw_msg = await websocket.receive_text()
            data = json.loads(raw_msg)
            batch = EventBatchIn(**data)
            counts = _ingest_event_batch(session_id, batch)
            await websocket.send_json({"type": "ack", "session_id": session_id, **counts})
    except WebSocketDisconnect:
        return
    except HTTPException as exc:
        await websocket.send_json({"type": "error", "detail": exc.detail})
        await websocket.close(code=1008)
    except Exception as exc:
        await websocket.send_json({"type": "error", "detail": str(exc)})
        await websocket.close(code=1011)


@app.post("/api/sessions/{session_id}/complete")
def complete_session(session_id: str, payload: SessionCompleteIn) -> Dict[str, Any]:
    """Finalize session, run preprocessing & quality validation, and extract ML features."""
    session = _get_session_or_404(session_id)
    sb = get_supabase()

    end_time = datetime.now(timezone.utc)
    start_dt = datetime.fromisoformat(session["start_time"].replace("Z", "+00:00"))
    computed_duration = max(0.0, (end_time - start_dt).total_seconds())
    final_duration = payload.duration if payload.duration and payload.duration > 0 else computed_duration

    merged_meta = dict(session.get("metadata") or {})
    merged_meta.update(payload.metadata or {})

    sb.table("sessions").update(
        {
            "end_time": end_time.isoformat(),
            "duration": round(float(final_duration), 3),
            "completion_status": payload.completion_status.value,
            "metadata": merged_meta,
        }
    ).eq("session_id", session_id).execute()

    features = process_and_store_session_features(session_id)
    updated_session = _get_session_or_404(session_id)

    return {
        "status": "completed",
        "session": updated_session,
        "extracted_features": features,
    }


@app.post("/api/sessions/{session_id}/abandon")
def abandon_session(session_id: str) -> Dict[str, Any]:
    """Mark an unfinished session explicitly as INCOMPLETE so it is never treated as valid training data."""
    session = _get_session_or_404(session_id)
    if session["completion_status"] == CompletionStatus.COMPLETED.value:
        return {"status": "already_completed", "session": session}

    sb = get_supabase()
    end_time = datetime.now(timezone.utc)
    start_dt = datetime.fromisoformat(session["start_time"].replace("Z", "+00:00"))
    duration = max(0.0, (end_time - start_dt).total_seconds())

    sb.table("sessions").update(
        {
            "end_time": end_time.isoformat(),
            "duration": round(duration, 3),
            "completion_status": CompletionStatus.INCOMPLETE.value,
        }
    ).eq("session_id", session_id).execute()

    features = process_and_store_session_features(session_id)
    return {"status": "marked_incomplete", "extracted_features": features}


@app.get("/api/sessions/{session_id}/summary")
def get_participant_session_summary(session_id: str) -> Dict[str, Any]:
    """Public summary for a participant's own session ID (counts, status, quality)."""
    session = _get_session_or_404(session_id)
    sb = get_supabase()
    feat_resp = (
        sb.table("extracted_features").select("*").eq("session_id", session_id).limit(1).execute()
    )
    return {
        "session": session,
        "extracted_features": feat_resp.data[0] if feat_resp.data else None,
    }


@app.delete("/api/sessions/{session_id}")
def withdraw_and_delete_session(session_id: str) -> Dict[str, Any]:
    """Allow participants to withdraw consent and permanently delete their session & raw events."""
    _get_session_or_404(session_id)
    sb = get_supabase()
    # Foreign keys cascade deletes to mouse_events, keyboard_events, browser_events, extracted_features
    sb.table("sessions").delete().eq("session_id", session_id).execute()
    return {"status": "deleted", "session_id": session_id}


@app.delete("/api/participants/{participant_id}/sessions")
def withdraw_by_participant(participant_id: str) -> Dict[str, Any]:
    """Withdraw and permanently delete all sessions associated with an anonymous participant ID."""
    sb = get_supabase()
    existing = fetch_all_rows("sessions", columns="session_id", filters={"participant_id": participant_id})
    if not existing:
        raise HTTPException(status_code=404, detail=f"No sessions found for participant '{participant_id}'.")
    sb.table("sessions").delete().eq("participant_id", participant_id).execute()
    return {"status": "deleted", "participant_id": participant_id, "deleted_count": len(existing)}


# ---------------------------------------------------------------------------
# Administrator Authentication & Protected Dashboard / Export Endpoints
# ---------------------------------------------------------------------------


@app.post("/api/admin/login")
def admin_login(payload: AdminLoginIn) -> Dict[str, Any]:
    if not verify_admin_credentials(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator username or password.",
        )
    return create_access_token(payload.username)


@app.get("/api/admin/me")
def admin_me(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return {"username": admin.get("sub"), "role": admin.get("role")}


@app.get("/api/admin/stats")
def admin_dashboard_stats(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    """Compute real-time statistics and chart distributions directly from Supabase."""
    sessions = fetch_all_rows("sessions", order_by="created_at", desc=True)
    features = fetch_all_rows("extracted_features", order_by="processed_at", desc=True)

    total_sessions = len(sessions)
    human_sessions = sum(1 for s in sessions if s["session_label"] == "HUMAN")
    bot_sessions = sum(1 for s in sessions if s["session_label"] == "BOT")
    incomplete_sessions = sum(
        1 for s in sessions if s["completion_status"] != CompletionStatus.COMPLETED.value
    )
    completed_sessions = sum(
        1 for s in sessions if s["completion_status"] == CompletionStatus.COMPLETED.value
    )

    total_mouse_events = sum(int(s.get("mouse_event_count") or 0) for s in sessions)
    total_keyboard_events = sum(int(s.get("keyboard_event_count") or 0) for s in sessions)
    total_browser_events = sum(int(s.get("browser_event_count") or 0) for s in sessions)

    low_quality_count = sum(
        1 for s in sessions if s.get("quality_status") in ("LOW_QUALITY", "INVALID")
    )

    # Chart 1: Human vs Bot distribution
    label_distribution = [
        {"name": "HUMAN", "count": human_sessions},
        {"name": "BOT", "count": bot_sessions},
    ]

    # Chart 2, 3, 4, 5 from real extracted_features
    speed_comparison = []
    acceleration_comparison = []
    keyboard_timing_comparison = []
    duration_comparison = []

    for lbl in ("HUMAN", "BOT"):
        subset = [f for f in features if f.get("label") == lbl]
        if subset:
            avg_spd = sum(float(f.get("average_speed") or 0.0) for f in subset) / len(subset)
            max_spd = max(float(f.get("maximum_speed") or 0.0) for f in subset)
            avg_acc = sum(float(f.get("average_acceleration") or 0.0) for f in subset) / len(subset)
            avg_hold = sum(float(f.get("average_key_hold_duration") or 0.0) for f in subset) / len(subset)
            avg_iki = sum(float(f.get("average_typing_interval") or 0.0) for f in subset) / len(subset)
            avg_dur = sum(float(f.get("session_duration") or 0.0) for f in subset) / len(subset)
        else:
            avg_spd = max_spd = avg_acc = avg_hold = avg_iki = avg_dur = 0.0

        speed_comparison.append(
            {
                "label": lbl,
                "average_speed": round(avg_spd, 2),
                "maximum_speed": round(max_spd, 2),
            }
        )
        acceleration_comparison.append(
            {"label": lbl, "average_acceleration": round(avg_acc, 2)}
        )
        keyboard_timing_comparison.append(
            {
                "label": lbl,
                "key_hold_ms": round(avg_hold, 2),
                "typing_interval_ms": round(avg_iki, 2),
            }
        )
        duration_comparison.append(
            {"label": lbl, "average_duration_s": round(avg_dur, 2)}
        )

    # Per-session distribution points for scatter/histogram charts
    session_feature_points = [
        {
            "session_id": f["session_id"],
            "label": f["label"],
            "simulation_type": f.get("simulation_type") or "human",
            "average_speed": round(float(f.get("average_speed") or 0.0), 2),
            "average_acceleration": round(float(f.get("average_acceleration") or 0.0), 2),
            "average_curvature": round(float(f.get("average_curvature") or 0.0), 5),
            "average_key_hold_duration": round(float(f.get("average_key_hold_duration") or 0.0), 2),
            "average_typing_interval": round(float(f.get("average_typing_interval") or 0.0), 2),
            "session_duration": round(float(f.get("session_duration") or 0.0), 2),
        }
        for f in features[:100]
    ]

    # Chart 6: Bot simulation category distribution
    sim_counts: Dict[str, int] = {sim.value: 0 for sim in BotSimulationType}
    for s in sessions:
        if s["session_label"] == "BOT" and s.get("simulation_type"):
            st = s["simulation_type"]
            sim_counts[st] = sim_counts.get(st, 0) + 1
    bot_category_distribution = [
        {"simulation_type": k, "count": v} for k, v in sim_counts.items()
    ]

    return {
        "totals": {
            "total_sessions": total_sessions,
            "human_sessions": human_sessions,
            "bot_sessions": bot_sessions,
            "completed_sessions": completed_sessions,
            "incomplete_sessions": incomplete_sessions,
            "total_mouse_events": total_mouse_events,
            "total_keyboard_events": total_keyboard_events,
            "total_browser_events": total_browser_events,
            "low_quality_sessions": low_quality_count,
        },
        "charts": {
            "human_vs_bot": label_distribution,
            "mouse_speed_distribution": speed_comparison,
            "acceleration_distribution": acceleration_comparison,
            "keyboard_timing_distribution": keyboard_timing_comparison,
            "session_duration_comparison": duration_comparison,
            "bot_simulation_distribution": bot_category_distribution,
            "session_feature_points": session_feature_points,
        },
    }


@app.get("/api/admin/sessions")
def admin_list_sessions(
    label: Optional[Literal["HUMAN", "BOT"]] = None,
    session_type: Optional[str] = None,
    completion_status: Optional[str] = None,
    simulation_type: Optional[str] = None,
    modality: Optional[Literal["mouse", "keyboard", "browser"]] = None,
    quality_status: Optional[str] = None,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    filters: Dict[str, Any] = {}
    if label:
        filters["session_label"] = label
    if session_type:
        filters["session_type"] = session_type
    if completion_status:
        filters["completion_status"] = completion_status
    if simulation_type:
        filters["simulation_type"] = simulation_type
    if quality_status:
        filters["quality_status"] = quality_status

    sessions = fetch_all_rows("sessions", filters=filters or None, order_by="created_at", desc=True)

    if modality == "mouse":
        sessions = [s for s in sessions if int(s.get("mouse_event_count") or 0) > 0]
    elif modality == "keyboard":
        sessions = [s for s in sessions if int(s.get("keyboard_event_count") or 0) > 0]
    elif modality == "browser":
        sessions = [s for s in sessions if int(s.get("browser_event_count") or 0) > 0]

    return {"count": len(sessions), "sessions": sessions}


@app.get("/api/admin/sessions/{session_id}")
def admin_get_session_detail(
    session_id: str, admin: Dict[str, Any] = Depends(require_admin)
) -> Dict[str, Any]:
    session = _get_session_or_404(session_id)
    sb = get_supabase()
    mouse_sample = (
        sb.table("mouse_events")
        .select("*")
        .eq("session_id", session_id)
        .order("timestamp")
        .limit(100)
        .execute()
        .data
        or []
    )
    kbd_sample = (
        sb.table("keyboard_events")
        .select("*")
        .eq("session_id", session_id)
        .order("timestamp")
        .limit(100)
        .execute()
        .data
        or []
    )
    br_sample = (
        sb.table("browser_events")
        .select("*")
        .eq("session_id", session_id)
        .order("timestamp")
        .limit(100)
        .execute()
        .data
        or []
    )
    feat_resp = (
        sb.table("extracted_features").select("*").eq("session_id", session_id).limit(1).execute()
    )
    return {
        "session": session,
        "extracted_features": feat_resp.data[0] if feat_resp.data else None,
        "samples": {
            "mouse_events": mouse_sample,
            "keyboard_events": kbd_sample,
            "browser_events": br_sample,
        },
    }


@app.post("/api/admin/sessions/{session_id}/reprocess")
def admin_reprocess_session(
    session_id: str, admin: Dict[str, Any] = Depends(require_admin)
) -> Dict[str, Any]:
    features = process_and_store_session_features(session_id)
    return {"status": "reprocessed", "extracted_features": features}


@app.delete("/api/admin/sessions/{session_id}")
def admin_delete_session(
    session_id: str, admin: Dict[str, Any] = Depends(require_admin)
) -> Dict[str, Any]:
    _get_session_or_404(session_id)
    sb = get_supabase()
    sb.table("sessions").delete().eq("session_id", session_id).execute()
    return {"status": "deleted", "session_id": session_id}


async def _run_bot_batch_background(
    run_ids: List[str],
    sim_type: BotSimulationType,
    frontend_url: Optional[str],
) -> None:
    from bot_simulator import run_single_bot_session

    for rid in run_ids:
        try:
            await run_single_bot_session(sim_type, frontend_url=frontend_url, run_id=rid)
        except Exception:
            # Error status already recorded in bot_simulation_runs table
            continue


@app.post("/api/admin/bots/run")
async def trigger_bot_simulation(
    payload: BotSimulationRequest,
    background_tasks: BackgroundTasks,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """Queue one or more controlled Playwright bot simulation runs against the live app."""
    try:
        import playwright  # noqa: F401
    except ImportError as exc:
        raise HTTPException(
            status_code=501,
            detail=(
                "Playwright headless Chromium is not available inside this serverless runtime. "
                "Run `python scripts/run_bot_simulation.py` locally or on a worker host targeting your deployed URL."
            ),
        ) from exc

    sb = get_supabase()
    run_ids: List[str] = []
    records: List[Dict[str, Any]] = []
    for _ in range(payload.count):
        rid = f"RUN-{uuid.uuid4().hex[:10].upper()}"
        run_ids.append(rid)
        records.append(
            {
                "run_id": rid,
                "simulation_type": payload.simulation_type.value,
                "status": "QUEUED",
            }
        )
    sb.table("bot_simulation_runs").insert(records).execute()
    background_tasks.add_task(
        _run_bot_batch_background, run_ids, payload.simulation_type, payload.frontend_url
    )
    return {
        "status": "queued",
        "simulation_type": payload.simulation_type.value,
        "run_ids": run_ids,
    }


@app.get("/api/admin/bots/runs")
def list_bot_simulation_runs(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    runs = fetch_all_rows("bot_simulation_runs", order_by="started_at", desc=True)
    return {"runs": runs[:50]}


@app.get("/api/export/{dataset_kind}")
def export_dataset(
    dataset_kind: Literal[
        "all_raw",
        "mouse_events",
        "keyboard_events",
        "browser_events",
        "sessions",
        "extracted_features",
        "complete_json",
        "metadata",
    ],
    label_filter: Literal["ALL", "HUMAN", "BOT"] = Query(default="ALL"),
    completed_only: bool = Query(default=False),
    admin: Dict[str, Any] = Depends(require_admin),
):
    """Protected ML dataset export endpoint supporting CSV, JSON, and metadata downloads."""
    if dataset_kind == "metadata":
        payload = get_metadata_payload()
        json_bytes = json.dumps(payload, indent=2).encode("utf-8")
        return Response(
            content=json_bytes,
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="traceguard_dataset_metadata.json"',
                "Cache-Control": "no-store",
            },
        )

    if dataset_kind == "complete_json":
        bundle = build_complete_json_bundle(
            label_filter=label_filter, completed_only=completed_only
        )
        json_bytes = json.dumps(bundle, indent=2, default=str).encode("utf-8")
        fname = f"traceguard_complete_dataset_{label_filter.lower()}.json"
        return Response(
            content=json_bytes,
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "Cache-Control": "no-store",
            },
        )

    columns, rows, fname = build_export_rows(
        dataset_kind=dataset_kind,
        label_filter=label_filter,
        completed_only=completed_only,
    )
    csv_bytes = rows_to_csv_bytes(columns, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/admin/export/sync-disk")
def sync_datasets_disk(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    """Write fresh CSV/JSON snapshots into TraceGuard/dataset/{raw,processed,human,bot}."""
    return sync_dataset_to_disk()
