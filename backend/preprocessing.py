"""Data quality validation and preprocessing pipeline for TraceGuard.

Important design guarantees:
1. Raw records in Supabase (`mouse_events`, `keyboard_events`, `browser_events`) are NEVER
   modified or silently discarded.
2. Validation flags low-quality or incomplete sessions via structured warnings.
3. Processed outputs remove invalid rows, impute missing values cleanly, sort events
   chronologically, and recompute kinematics without applying global normalization
   (preventing ML train/test data leakage).
4. Uses NumPy/Pandas/SciPy when available and automatically falls back to pure-Python
   math/statistics on lightweight serverless runtimes (e.g., Vercel).
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
    import pandas as pd
    from scipy import stats as scipy_stats

    HAS_SCIENTIFIC_STACK = True
except ImportError:  # pragma: no cover - lightweight serverless runtime
    np = None
    pd = None
    scipy_stats = None
    HAS_SCIENTIFIC_STACK = False

from keyboard_tracker import PAUSE_THRESHOLD_MS
from models import CompletionStatus, QualityStatus, SessionLabel, SessionType

MAX_VALID_COORD = 10000.0
MIN_MOUSE_EVENTS = 10
MIN_KEYBOARD_EVENTS = 4
MIN_BROWSER_EVENTS = 2

MOUSE_COLUMNS = [
    "event_id",
    "session_id",
    "task_id",
    "timestamp",
    "time_diff",
    "x_position",
    "y_position",
    "event_type",
    "movement_distance",
    "speed",
    "acceleration",
    "jerk",
    "direction",
    "curvature",
    "click_interval",
    "scroll_delta_y",
]

KEYBOARD_COLUMNS = [
    "event_id",
    "session_id",
    "task_id",
    "timestamp",
    "event_type",
    "key_hold_duration",
    "key_interval",
    "pause_duration",
]

BROWSER_COLUMNS = [
    "event_id",
    "session_id",
    "task_id",
    "timestamp",
    "event_type",
    "element_type",
    "scroll_distance",
    "scroll_speed",
    "click_interval",
    "interaction_duration",
    "sequence_index",
]


def _to_finite_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return f


def validate_session_quality(
    session: Dict[str, Any],
    mouse_rows: List[Dict[str, Any]],
    keyboard_rows: List[Dict[str, Any]],
    browser_rows: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]]]:
    """Run comprehensive data quality checks without altering raw stored records."""
    warnings: List[Dict[str, Any]] = []

    completion_status = session.get("completion_status", CompletionStatus.IN_PROGRESS.value)
    if completion_status != CompletionStatus.COMPLETED.value:
        warnings.append(
            {
                "code": "incomplete_session",
                "severity": "warning",
                "message": f"Session completion_status is '{completion_status}' (not COMPLETED).",
            }
        )

    s_type = session.get("session_type")
    s_label = session.get("session_label")
    expected_label = (
        SessionLabel.HUMAN.value
        if s_type == SessionType.HUMAN_COLLECTION.value
        else SessionLabel.BOT.value
    )
    if s_label != expected_label:
        warnings.append(
            {
                "code": "incorrect_label",
                "severity": "error",
                "message": f"Label '{s_label}' mismatches session_type '{s_type}' (expected '{expected_label}').",
            }
        )

    if len(mouse_rows) < MIN_MOUSE_EVENTS:
        warnings.append(
            {
                "code": "too_few_mouse_events",
                "severity": "warning",
                "message": f"Only {len(mouse_rows)} mouse events captured (recommended >= {MIN_MOUSE_EVENTS}).",
            }
        )
    if len(keyboard_rows) < MIN_KEYBOARD_EVENTS:
        warnings.append(
            {
                "code": "too_few_keyboard_events",
                "severity": "warning",
                "message": f"Only {len(keyboard_rows)} keyboard events captured (recommended >= {MIN_KEYBOARD_EVENTS}).",
            }
        )
    if len(browser_rows) < MIN_BROWSER_EVENTS:
        warnings.append(
            {
                "code": "too_few_browser_events",
                "severity": "warning",
                "message": f"Only {len(browser_rows)} browser events captured (recommended >= {MIN_BROWSER_EVENTS}).",
            }
        )

    missing_ts_count = 0
    invalid_coord_count = 0
    out_of_order_count = 0
    duplicate_mouse_count = 0
    seen_mouse = set()
    prev_ts = None

    for row in mouse_rows:
        ts_f = _to_finite_float(row.get("timestamp"))
        x_f = _to_finite_float(row.get("x_position"))
        y_f = _to_finite_float(row.get("y_position"))
        if ts_f is None or ts_f < 0.0:
            missing_ts_count += 1
        else:
            if prev_ts is not None and ts_f < prev_ts:
                out_of_order_count += 1
            prev_ts = ts_f

        if (
            x_f is None
            or y_f is None
            or x_f < -100.0
            or y_f < -100.0
            or x_f > MAX_VALID_COORD
            or y_f > MAX_VALID_COORD
        ):
            invalid_coord_count += 1

        sig = (row.get("timestamp"), row.get("event_type"), row.get("x_position"), row.get("y_position"))
        if sig in seen_mouse:
            duplicate_mouse_count += 1
        seen_mouse.add(sig)

    invalid_kbd_hold = 0
    duplicate_kbd_count = 0
    seen_kbd = set()
    prev_kbd_ts = None
    for row in keyboard_rows:
        ts_f = _to_finite_float(row.get("timestamp"))
        if ts_f is None or ts_f < 0.0:
            missing_ts_count += 1
        else:
            if prev_kbd_ts is not None and ts_f < prev_kbd_ts:
                out_of_order_count += 1
            prev_kbd_ts = ts_f

        hold_f = _to_finite_float(row.get("key_hold_duration"))
        if hold_f is not None and (hold_f < 0.0 or hold_f > 15000.0):
            invalid_kbd_hold += 1

        sig = (row.get("timestamp"), row.get("event_type"))
        if sig in seen_kbd:
            duplicate_kbd_count += 1
        seen_kbd.add(sig)

    prev_br_ts = None
    for row in browser_rows:
        ts_f = _to_finite_float(row.get("timestamp"))
        if ts_f is None or ts_f < 0.0:
            missing_ts_count += 1
        else:
            if prev_br_ts is not None and ts_f < prev_br_ts:
                out_of_order_count += 1
            prev_br_ts = ts_f

    if missing_ts_count > 0:
        warnings.append(
            {
                "code": "missing_timestamps",
                "severity": "error",
                "message": f"Detected {missing_ts_count} events with missing or negative timestamps.",
            }
        )
    if invalid_coord_count > 0:
        warnings.append(
            {
                "code": "invalid_coordinates",
                "severity": "warning",
                "message": f"Detected {invalid_coord_count} mouse events with out-of-bounds or invalid coordinates.",
            }
        )
    if duplicate_mouse_count + duplicate_kbd_count > 0:
        warnings.append(
            {
                "code": "duplicate_events",
                "severity": "info",
                "message": f"Detected {duplicate_mouse_count + duplicate_kbd_count} duplicate event records.",
            }
        )
    if out_of_order_count > 0:
        warnings.append(
            {
                "code": "invalid_event_sequence",
                "severity": "info",
                "message": f"Detected {out_of_order_count} out-of-order timestamps (sorted during preprocessing).",
            }
        )
    if invalid_kbd_hold > 0:
        warnings.append(
            {
                "code": "invalid_key_hold",
                "severity": "warning",
                "message": f"Detected {invalid_kbd_hold} keyboard events with anomalous hold duration (<0 or >15s).",
            }
        )

    severities = {w["severity"] for w in warnings}
    if "error" in severities:
        status = QualityStatus.INVALID.value
    elif "warning" in severities:
        status = QualityStatus.LOW_QUALITY.value
    else:
        status = QualityStatus.VALID.value

    return status, warnings


def preprocess_mouse_records(mouse_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Clean, sort, and recompute mouse kinematics in pure Python (used in all runtimes)."""
    valid: List[Dict[str, Any]] = []
    for row in mouse_rows:
        ts = _to_finite_float(row.get("timestamp"))
        x = _to_finite_float(row.get("x_position"))
        y = _to_finite_float(row.get("y_position"))
        if ts is None or x is None or y is None:
            continue
        if ts < 0.0 or x < -100.0 or y < -100.0 or x > MAX_VALID_COORD or y > MAX_VALID_COORD:
            continue
        item = {col: row.get(col) for col in MOUSE_COLUMNS}
        item["timestamp"] = ts
        item["x_position"] = x
        item["y_position"] = y
        item["scroll_delta_y"] = _to_finite_float(row.get("scroll_delta_y")) or 0.0
        valid.append(item)

    if not valid:
        return []

    valid.sort(key=lambda r: r["timestamp"])
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for r in valid:
        sig = (r["timestamp"], r.get("event_type"), r["x_position"], r["y_position"])
        if sig not in seen:
            seen.add(sig)
            deduped.append(r)

    prev = None
    prev_speed = 0.0
    prev_accel = 0.0
    prev_dir = 0.0
    last_click_ts: Optional[float] = None

    for row in deduped:
        if prev is None:
            dt_ms = 0.0
            dist = 0.0
            speed = 0.0
            accel = 0.0
            jerk = 0.0
            direction = 0.0
            curvature = 0.0
        else:
            dt_ms = max(0.0, row["timestamp"] - prev["timestamp"])
            dt_s = dt_ms / 1000.0
            dx = row["x_position"] - prev["x_position"]
            dy = row["y_position"] - prev["y_position"]
            dist = math.hypot(dx, dy)
            if dt_s > 1e-6:
                speed = dist / dt_s
                accel = (speed - prev_speed) / dt_s
                jerk = (accel - prev_accel) / dt_s
            else:
                speed = 0.0
                accel = 0.0
                jerk = 0.0
            direction = math.atan2(dy, dx) if dist > 0.0 else prev_dir
            dtheta = abs(math.atan2(math.sin(direction - prev_dir), math.cos(direction - prev_dir)))
            curvature = dtheta / dist if dist > 1e-6 else 0.0

        click_interval = None
        if row.get("event_type") == "click":
            if last_click_ts is not None:
                click_interval = round(row["timestamp"] - last_click_ts, 3)
            last_click_ts = row["timestamp"]

        row["time_diff"] = round(dt_ms, 3)
        row["movement_distance"] = round(dist, 4)
        row["speed"] = round(speed, 4)
        row["acceleration"] = round(accel, 4)
        row["jerk"] = round(jerk, 4)
        row["direction"] = round(direction, 6)
        row["curvature"] = round(curvature, 6)
        row["click_interval"] = click_interval

        prev = row
        prev_speed = speed
        prev_accel = accel
        prev_dir = direction

    return deduped


def preprocess_keyboard_records(keyboard_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Clean, sort, and recompute anonymous keyboard timing metrics."""
    valid: List[Dict[str, Any]] = []
    for row in keyboard_rows:
        ts = _to_finite_float(row.get("timestamp"))
        et = row.get("event_type")
        if ts is None or ts < 0.0 or et not in ("keydown", "keyup"):
            continue
        hold = _to_finite_float(row.get("key_hold_duration"))
        if hold is not None and (hold < 0.0 or hold > 15000.0):
            hold = None
        item = {col: row.get(col) for col in KEYBOARD_COLUMNS}
        item["timestamp"] = ts
        item["key_hold_duration"] = hold
        item["key_interval"] = None
        item["pause_duration"] = None
        valid.append(item)

    if not valid:
        return []

    valid.sort(key=lambda r: r["timestamp"])
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for r in valid:
        sig = (r["timestamp"], r["event_type"])
        if sig not in seen:
            seen.add(sig)
            deduped.append(r)

    last_kd_ts: Optional[float] = None
    for row in deduped:
        if row["event_type"] == "keydown":
            if last_kd_ts is not None:
                interval = round(row["timestamp"] - last_kd_ts, 3)
                row["key_interval"] = interval
                row["pause_duration"] = interval if interval >= PAUSE_THRESHOLD_MS else None
            last_kd_ts = row["timestamp"]

    return deduped


def preprocess_browser_records(browser_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Clean and sort browser interaction events."""
    valid: List[Dict[str, Any]] = []
    for row in browser_rows:
        ts = _to_finite_float(row.get("timestamp"))
        if ts is None or ts < 0.0:
            continue
        item = {col: row.get(col) for col in BROWSER_COLUMNS}
        item["timestamp"] = ts
        item["scroll_distance"] = _to_finite_float(row.get("scroll_distance")) or 0.0
        item["scroll_speed"] = _to_finite_float(row.get("scroll_speed")) or 0.0
        item["interaction_duration"] = _to_finite_float(row.get("interaction_duration")) or 0.0
        item["click_interval"] = _to_finite_float(row.get("click_interval"))
        item["sequence_index"] = int(row.get("sequence_index") or 0)
        valid.append(item)

    valid.sort(key=lambda r: (r["timestamp"], r["sequence_index"]))
    return valid


def preprocess_mouse_dataframe(mouse_rows: List[Dict[str, Any]]):
    """Return preprocessed mouse DataFrame using Pandas/NumPy when installed."""
    if not HAS_SCIENTIFIC_STACK:
        return preprocess_mouse_records(mouse_rows)
    records = preprocess_mouse_records(mouse_rows)
    return pd.DataFrame(records, columns=MOUSE_COLUMNS) if records else pd.DataFrame(columns=MOUSE_COLUMNS)


def preprocess_keyboard_dataframe(keyboard_rows: List[Dict[str, Any]]):
    """Return preprocessed keyboard DataFrame using Pandas when installed."""
    if not HAS_SCIENTIFIC_STACK:
        return preprocess_keyboard_records(keyboard_rows)
    records = preprocess_keyboard_records(keyboard_rows)
    return pd.DataFrame(records, columns=KEYBOARD_COLUMNS) if records else pd.DataFrame(columns=KEYBOARD_COLUMNS)


def preprocess_browser_dataframe(browser_rows: List[Dict[str, Any]]):
    """Return preprocessed browser DataFrame using Pandas when installed."""
    if not HAS_SCIENTIFIC_STACK:
        return preprocess_browser_records(browser_rows)
    records = preprocess_browser_records(browser_rows)
    return pd.DataFrame(records, columns=BROWSER_COLUMNS) if records else pd.DataFrame(columns=BROWSER_COLUMNS)


def list_mean(values: List[float]) -> float:
    clean = [v for v in values if v is not None and math.isfinite(v)]
    return float(sum(clean) / len(clean)) if clean else 0.0


def list_std(values: List[float]) -> float:
    clean = [v for v in values if v is not None and math.isfinite(v)]
    return float(statistics.stdev(clean)) if len(clean) >= 2 else 0.0


def list_max(values: List[float]) -> float:
    clean = [v for v in values if v is not None and math.isfinite(v)]
    return float(max(clean)) if clean else 0.0
