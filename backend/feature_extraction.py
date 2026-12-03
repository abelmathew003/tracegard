"""Feature extraction module producing session-level ML-ready feature vectors."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

from database import fetch_all_rows, get_supabase
from preprocessing import (
    preprocess_browser_dataframe,
    preprocess_keyboard_dataframe,
    preprocess_mouse_dataframe,
    safe_max,
    safe_mean,
    safe_std,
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

    mouse_df = preprocess_mouse_dataframe(mouse_rows)
    kbd_df = preprocess_keyboard_dataframe(keyboard_rows)
    browser_df = preprocess_browser_dataframe(browser_rows)

    # Duration calculation (seconds): prefer explicit session duration, else derive from timestamps
    session_duration = float(session.get("duration") or 0.0)
    if session_duration <= 0.0:
        all_ts: List[float] = []
        if not mouse_df.empty:
            all_ts.extend([float(mouse_df["timestamp"].min()), float(mouse_df["timestamp"].max())])
        if not kbd_df.empty:
            all_ts.extend([float(kbd_df["timestamp"].min()), float(kbd_df["timestamp"].max())])
        if not browser_df.empty:
            all_ts.extend([float(browser_df["timestamp"].min()), float(browser_df["timestamp"].max())])
        if len(all_ts) >= 2:
            session_duration = max(0.0, (max(all_ts) - min(all_ts)) / 1000.0)

    # Mouse kinematics (filtering out zero-delta first rows for speed/curvature stats where appropriate)
    move_mask = mouse_df["movement_distance"] > 0 if not mouse_df.empty else []
    active_mouse = mouse_df[move_mask] if not mouse_df.empty and move_mask.any() else mouse_df

    avg_speed = safe_mean(active_mouse["speed"]) if not active_mouse.empty else 0.0
    max_speed = safe_max(active_mouse["speed"]) if not active_mouse.empty else 0.0
    speed_std = safe_std(active_mouse["speed"]) if not active_mouse.empty else 0.0
    avg_accel = float(np.mean(np.abs(active_mouse["acceleration"]))) if not active_mouse.empty else 0.0
    avg_jerk = float(np.mean(np.abs(active_mouse["jerk"]))) if not active_mouse.empty else 0.0
    avg_curvature = safe_mean(active_mouse["curvature"]) if not active_mouse.empty else 0.0

    # Click intervals from mouse clicks + browser button clicks
    mouse_clicks = (
        mouse_df.loc[mouse_df["event_type"] == "click", "click_interval"].dropna()
        if not mouse_df.empty
        else []
    )
    avg_click_interval = float(np.mean(mouse_clicks)) if len(mouse_clicks) > 0 else 0.0
    if avg_click_interval == 0.0 and not browser_df.empty:
        br_clicks = browser_df["click_interval"].dropna()
        if len(br_clicks) > 0:
            avg_click_interval = float(np.mean(br_clicks))

    # Keyboard timing features
    avg_hold = safe_mean(kbd_df["key_hold_duration"]) if not kbd_df.empty else 0.0
    avg_typing_interval = safe_mean(kbd_df["key_interval"]) if not kbd_df.empty else 0.0
    avg_pause = safe_mean(kbd_df["pause_duration"]) if not kbd_df.empty else 0.0
    typing_rhythm_std = safe_std(kbd_df["key_interval"]) if not kbd_df.empty else 0.0

    keydown_df = kbd_df[kbd_df["event_type"] == "keydown"] if not kbd_df.empty else kbd_df
    typing_speed_cpm = 0.0
    if len(keydown_df) >= 2:
        typing_span_min = max(
            1e-4,
            (float(keydown_df["timestamp"].max()) - float(keydown_df["timestamp"].min())) / 60000.0,
        )
        typing_speed_cpm = float(len(keydown_df) / typing_span_min)

    # Scroll & browser interaction features
    scroll_events_mouse = (
        int((mouse_df["event_type"] == "wheel").sum()) if not mouse_df.empty else 0
    )
    scroll_events_browser = (
        int((browser_df["event_type"] == "scroll").sum()) if not browser_df.empty else 0
    )
    total_scrolls = scroll_events_mouse + scroll_events_browser
    scroll_frequency = (
        float(total_scrolls / session_duration) if session_duration > 0 else 0.0
    )
    avg_scroll_speed = (
        safe_mean(browser_df.loc[browser_df["event_type"] == "scroll", "scroll_speed"])
        if not browser_df.empty and (browser_df["event_type"] == "scroll").any()
        else 0.0
    )

    mouse_count = len(mouse_rows)
    click_count = (
        int((mouse_df["event_type"] == "click").sum()) if not mouse_df.empty else 0
    ) + (
        int((browser_df["event_type"] == "button_click").sum()) if not browser_df.empty else 0
    )
    keyboard_count = len(keyboard_rows)
    browser_count = len(browser_rows)
    total_interactions = mouse_count + keyboard_count + browser_count

    feature_record = {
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
    return feature_record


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

    # Update session aggregate counters and quality diagnostics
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

    # Upsert extracted_features (keeps processed features cleanly separated from raw tables)
    sb.table("extracted_features").upsert(features, on_conflict="session_id").execute()
    return features
