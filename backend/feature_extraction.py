"""Feature extraction module producing session-level ML-ready feature vectors."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from database import fetch_all_rows, get_supabase
from preprocessing import (
    list_max,
    list_mean,
    list_std,
    preprocess_browser_records,
    preprocess_keyboard_records,
    preprocess_mouse_records,
    validate_session_quality,
)


def extract_session_features(
    session: Dict[str, Any],
    mouse_rows: List[Dict[str, Any]],
    keyboard_rows: List[Dict[str, Any]],
    browser_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run validation + preprocessing and compute the extracted_features record."""
    quality_status, quality_warnings = validate_session_quality(
        session, mouse_rows, keyboard_rows, browser_rows
    )

    clean_mouse = preprocess_mouse_records(mouse_rows)
    clean_kbd = preprocess_keyboard_records(keyboard_rows)
    clean_browser = preprocess_browser_records(browser_rows)

    session_duration = float(session.get("duration") or 0.0)
    if session_duration <= 0.0:
        all_ts = (
            [r["timestamp"] for r in clean_mouse]
            + [r["timestamp"] for r in clean_kbd]
            + [r["timestamp"] for r in clean_browser]
        )
        if len(all_ts) >= 2:
            session_duration = max(0.0, (max(all_ts) - min(all_ts)) / 1000.0)

    active_mouse = [r for r in clean_mouse if r["movement_distance"] > 0.0] or clean_mouse

    speeds = [r["speed"] for r in active_mouse]
    accels = [abs(r["acceleration"]) for r in active_mouse]
    jerks = [abs(r["jerk"]) for r in active_mouse]
    curvs = [r["curvature"] for r in active_mouse]

    avg_speed = list_mean(speeds)
    max_speed = list_max(speeds)
    speed_std = list_std(speeds)
    avg_accel = list_mean(accels)
    avg_jerk = list_mean(jerks)
    avg_curvature = list_mean(curvs)

    mouse_click_intervals = [
        r["click_interval"]
        for r in clean_mouse
        if r.get("event_type") == "click" and r.get("click_interval") is not None
    ]
    avg_click_interval = list_mean(mouse_click_intervals)
    if avg_click_interval == 0.0:
        br_click_intervals = [
            r["click_interval"]
            for r in clean_browser
            if r.get("click_interval") is not None
        ]
        avg_click_interval = list_mean(br_click_intervals)

    holds = [r["key_hold_duration"] for r in clean_kbd if r.get("key_hold_duration") is not None]
    ikis = [r["key_interval"] for r in clean_kbd if r.get("key_interval") is not None]
    pauses = [r["pause_duration"] for r in clean_kbd if r.get("pause_duration") is not None]

    avg_hold = list_mean(holds)
    avg_typing_interval = list_mean(ikis)
    avg_pause = list_mean(pauses)
    typing_rhythm_std = list_std(ikis)

    kd_ts = [r["timestamp"] for r in clean_kbd if r.get("event_type") == "keydown"]
    typing_speed_cpm = 0.0
    if len(kd_ts) >= 2:
        typing_span_min = max(1e-4, (max(kd_ts) - min(kd_ts)) / 60000.0)
        typing_speed_cpm = float(len(kd_ts) / typing_span_min)

    scroll_mouse = sum(1 for r in clean_mouse if r.get("event_type") == "wheel")
    scroll_browser_rows = [r for r in clean_browser if r.get("event_type") == "scroll"]
    total_scrolls = scroll_mouse + len(scroll_browser_rows)
    scroll_frequency = float(total_scrolls / session_duration) if session_duration > 0 else 0.0
    avg_scroll_speed = list_mean([r["scroll_speed"] for r in scroll_browser_rows])

    mouse_count = len(mouse_rows)
    click_count = sum(1 for r in clean_mouse if r.get("event_type") == "click") + sum(
        1 for r in clean_browser if r.get("event_type") == "button_click"
    )
    keyboard_count = len(keyboard_rows)
    browser_count = len(browser_rows)
    total_interactions = mouse_count + keyboard_count + browser_count

    return {
        "session_id": session["session_id"],
        "average_speed": round(avg_speed, 4),
        "maximum_speed": round(max_speed, 4),
        "speed_std": round(speed_std, 4),
        "average_acceleration": round(avg_accel, 4),
        "average_jerk": round(avg_jerk, 4),
        "average_curvature": round(avg_curvature, 6),
        "average_click_interval": round(avg_click_interval, 3),
        "average_key_hold_duration": round(avg_hold, 3),
        "average_typing_interval": round(avg_typing_interval, 3),
        "typing_speed_cpm": round(typing_speed_cpm, 3),
        "average_pause_duration": round(avg_pause, 3),
        "typing_rhythm_std": round(typing_rhythm_std, 3),
        "scroll_frequency": round(scroll_frequency, 4),
        "average_scroll_speed": round(avg_scroll_speed, 4),
        "session_duration": round(session_duration, 3),
        "mouse_event_count": mouse_count,
        "click_count": click_count,
        "keyboard_event_count": keyboard_count,
        "browser_event_count": browser_count,
        "scroll_event_count": total_scrolls,
        "total_interactions": total_interactions,
        "simulation_type": session.get("simulation_type"),
        "data_origin": session.get("data_origin", "REAL_HUMAN"),
        "quality_status": quality_status,
        "quality_warnings": quality_warnings,
        "label": session["session_label"],
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }


def process_and_store_session_features(session_id: str) -> Dict[str, Any]:
    """Fetch raw events for a session from Supabase, extract features, and persist results."""
    sb = get_supabase()
    sess_resp = sb.table("sessions").select("*").eq("session_id", session_id).limit(1).execute()
    if not sess_resp.data:
        raise ValueError(f"Session '{session_id}' not found.")
    session = sess_resp.data[0]

    mouse_rows = fetch_all_rows("mouse_events", filters={"session_id": session_id}, order_by="timestamp")
    keyboard_rows = fetch_all_rows("keyboard_events", filters={"session_id": session_id}, order_by="timestamp")
    browser_rows = fetch_all_rows("browser_events", filters={"session_id": session_id}, order_by="timestamp")

    features = extract_session_features(session, mouse_rows, keyboard_rows, browser_rows)

    sb.table("sessions").update(
        {
            "mouse_event_count": features["mouse_event_count"],
            "click_count": features["click_count"],
            "keyboard_event_count": features["keyboard_event_count"],
            "scroll_event_count": features["scroll_event_count"],
            "browser_event_count": features["browser_event_count"],
            "total_interactions": features["total_interactions"],
            "duration": features["session_duration"],
            "quality_status": features["quality_status"],
            "quality_warnings": features["quality_warnings"],
        }
    ).eq("session_id", session_id).execute()

    sb.table("extracted_features").upsert(features, on_conflict="session_id").execute()
    return features
