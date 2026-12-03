"""Data quality validation and preprocessing pipeline for TraceGuard.

Important design guarantees:
1. Raw records in Supabase (`mouse_events`, `keyboard_events`, `browser_events`) are NEVER
   modified or silently discarded.
2. Validation flags low-quality or incomplete sessions via structured warnings.
3. Processed dataframes remove invalid rows, impute missing values cleanly, sort events
   chronologically, and recompute kinematics using NumPy/SciPy without applying global
   normalization (preventing ML train/test data leakage).
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from keyboard_tracker import PAUSE_THRESHOLD_MS
from models import CompletionStatus, QualityStatus, SessionLabel, SessionType

MAX_VALID_COORD = 10000.0
MIN_MOUSE_EVENTS = 10
MIN_KEYBOARD_EVENTS = 4
MIN_BROWSER_EVENTS = 2


def validate_session_quality(
    session: Dict[str, Any],
    mouse_rows: List[Dict[str, Any]],
    keyboard_rows: List[Dict[str, Any]],
    browser_rows: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]]]:
    """Run comprehensive data quality checks without altering raw stored records."""
    warnings: List[Dict[str, Any]] = []

    # 1. Incomplete session check
    completion_status = session.get("completion_status", CompletionStatus.IN_PROGRESS.value)
    if completion_status != CompletionStatus.COMPLETED.value:
        warnings.append(
            {
                "code": "incomplete_session",
                "severity": "warning",
                "message": f"Session completion_status is '{completion_status}' (not COMPLETED).",
            }
        )

    # 2. Label consistency check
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

    # 3. Minimum event volume check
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

    # 4. Mouse event validation: missing timestamps, invalid coordinates, duplicates, sequence
    missing_ts_count = 0
    invalid_coord_count = 0
    out_of_order_count = 0
    duplicate_mouse_count = 0
    seen_mouse = set()
    prev_ts = None

    for row in mouse_rows:
        ts = row.get("timestamp")
        x = row.get("x_position")
        y = row.get("y_position")
        if ts is None or (isinstance(ts, float) and (np.isnan(ts) or np.isinf(ts))) or float(ts) < 0:
            missing_ts_count += 1
        else:
            ts_f = float(ts)
            if prev_ts is not None and ts_f < prev_ts:
                out_of_order_count += 1
            prev_ts = ts_f

        if (
            x is None
            or y is None
            or np.isnan(float(x))
            or np.isnan(float(y))
            or float(x) < -100.0
            or float(y) < -100.0
            or float(x) > MAX_VALID_COORD
            or float(y) > MAX_VALID_COORD
        ):
            invalid_coord_count += 1

        sig = (row.get("timestamp"), row.get("event_type"), row.get("x_position"), row.get("y_position"))
        if sig in seen_mouse:
            duplicate_mouse_count += 1
        seen_mouse.add(sig)

    # 5. Keyboard validation
    invalid_kbd_hold = 0
    duplicate_kbd_count = 0
    seen_kbd = set()
    prev_kbd_ts = None
    for row in keyboard_rows:
        ts = row.get("timestamp")
        if ts is None or float(ts) < 0:
            missing_ts_count += 1
        else:
            ts_f = float(ts)
            if prev_kbd_ts is not None and ts_f < prev_kbd_ts:
                out_of_order_count += 1
            prev_kbd_ts = ts_f

        hold = row.get("key_hold_duration")
        if hold is not None and (float(hold) < 0 or float(hold) > 15000.0):
            invalid_kbd_hold += 1

        sig = (row.get("timestamp"), row.get("event_type"))
        if sig in seen_kbd:
            duplicate_kbd_count += 1
        seen_kbd.add(sig)

    # 6. Browser validation
    prev_br_ts = None
    for row in browser_rows:
        ts = row.get("timestamp")
        if ts is None or float(ts) < 0:
            missing_ts_count += 1
        else:
            ts_f = float(ts)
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


def preprocess_mouse_dataframe(mouse_rows: List[Dict[str, Any]]) -> pd.DataFrame:
    """Clean, sort, and recompute mouse kinematics using NumPy without scaling."""
    columns = [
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
    if not mouse_rows:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame(mouse_rows)
    # 1. Remove invalid records (missing timestamps or non-finite / wildly invalid coordinates)
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df["x_position"] = pd.to_numeric(df["x_position"], errors="coerce")
    df["y_position"] = pd.to_numeric(df["y_position"], errors="coerce")
    df = df.dropna(subset=["timestamp", "x_position", "y_position"])
    df = df[
        (df["timestamp"] >= 0.0)
        & (df["x_position"] >= -100.0)
        & (df["y_position"] >= -100.0)
        & (df["x_position"] <= MAX_VALID_COORD)
        & (df["y_position"] <= MAX_VALID_COORD)
    ]

    if df.empty:
        return pd.DataFrame(columns=columns)

    # 2. Sort by timestamp & drop exact duplicates in processed view
    df = df.sort_values("timestamp", kind="mergesort")
    df = df.drop_duplicates(subset=["timestamp", "event_type", "x_position", "y_position"], keep="first")
    df = df.reset_index(drop=True)

    # 3. Recompute kinematic features using vectorized NumPy operations
    ts = df["timestamp"].to_numpy(dtype=np.float64)
    x = df["x_position"].to_numpy(dtype=np.float64)
    y = df["y_position"].to_numpy(dtype=np.float64)

    dt_ms = np.zeros(len(df), dtype=np.float64)
    dt_ms[1:] = np.maximum(0.0, np.diff(ts))
    dt_s = dt_ms / 1000.0

    dx = np.zeros(len(df), dtype=np.float64)
    dy = np.zeros(len(df), dtype=np.float64)
    dx[1:] = np.diff(x)
    dy[1:] = np.diff(y)

    dist = np.hypot(dx, dy)
    speed = np.where(dt_s > 1e-6, dist / np.where(dt_s > 1e-6, dt_s, 1.0), 0.0)

    accel = np.zeros(len(df), dtype=np.float64)
    accel[1:] = np.where(dt_s[1:] > 1e-6, np.diff(speed) / np.where(dt_s[1:] > 1e-6, dt_s[1:], 1.0), 0.0)

    jerk = np.zeros(len(df), dtype=np.float64)
    jerk[1:] = np.where(dt_s[1:] > 1e-6, np.diff(accel) / np.where(dt_s[1:] > 1e-6, dt_s[1:], 1.0), 0.0)

    direction = np.zeros(len(df), dtype=np.float64)
    nonzero_mask = dist > 0.0
    direction[nonzero_mask] = np.arctan2(dy[nonzero_mask], dx[nonzero_mask])
    # Forward-fill zero-movement direction
    for i in range(1, len(direction)):
        if not nonzero_mask[i]:
            direction[i] = direction[i - 1]

    # Unwrapped continuous angle difference for curvature = |dtheta| / ds
    unwrapped = np.unwrap(direction)
    dtheta = np.zeros(len(df), dtype=np.float64)
    dtheta[1:] = np.abs(np.diff(unwrapped))
    curvature = np.where(dist > 1e-6, dtheta / np.where(dist > 1e-6, dist, 1.0), 0.0)

    df["time_diff"] = np.round(dt_ms, 3)
    df["movement_distance"] = np.round(dist, 4)
    df["speed"] = np.round(speed, 4)
    df["acceleration"] = np.round(accel, 4)
    df["jerk"] = np.round(jerk, 4)
    df["direction"] = np.round(direction, 6)
    df["curvature"] = np.round(curvature, 6)

    # Recompute click_interval cleanly on click events
    click_mask = df["event_type"] == "click"
    click_ts = df.loc[click_mask, "timestamp"].to_numpy(dtype=np.float64)
    if len(click_ts) > 1:
        intervals = np.empty(len(click_ts), dtype=np.float64)
        intervals[0] = np.nan
        intervals[1:] = np.diff(click_ts)
        df.loc[click_mask, "click_interval"] = np.round(intervals, 3)

    if "scroll_delta_y" in df.columns:
        df["scroll_delta_y"] = pd.to_numeric(df["scroll_delta_y"], errors="coerce").fillna(0.0)
    else:
        df["scroll_delta_y"] = 0.0

    for col in columns:
        if col not in df.columns:
            df[col] = None

    return df[columns]


def preprocess_keyboard_dataframe(keyboard_rows: List[Dict[str, Any]]) -> pd.DataFrame:
    """Clean, sort, and derive timing metrics for anonymous keyboard events."""
    columns = [
        "event_id",
        "session_id",
        "task_id",
        "timestamp",
        "event_type",
        "key_hold_duration",
        "key_interval",
        "pause_duration",
    ]
    if not keyboard_rows:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame(keyboard_rows)
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    df = df[df["timestamp"] >= 0.0]
    df = df[df["event_type"].isin(["keydown", "keyup"])]

    if df.empty:
        return pd.DataFrame(columns=columns)

    df = df.sort_values("timestamp", kind="mergesort")
    df = df.drop_duplicates(subset=["timestamp", "event_type"], keep="first").reset_index(drop=True)

    if "key_hold_duration" in df.columns:
        df["key_hold_duration"] = pd.to_numeric(df["key_hold_duration"], errors="coerce")
    else:
        df["key_hold_duration"] = np.nan
    df.loc[
        (df["key_hold_duration"] < 0.0) | (df["key_hold_duration"] > 15000.0),
        "key_hold_duration",
    ] = np.nan

    # Recompute inter-keydown intervals accurately from sorted keydown timestamps
    kd_mask = df["event_type"] == "keydown"
    kd_ts = df.loc[kd_mask, "timestamp"].to_numpy(dtype=np.float64)
    if len(kd_ts) > 1:
        intervals = np.empty(len(kd_ts), dtype=np.float64)
        intervals[0] = np.nan
        intervals[1:] = np.diff(kd_ts)
        df.loc[kd_mask, "key_interval"] = np.round(intervals, 3)
        pauses = np.where(intervals >= PAUSE_THRESHOLD_MS, intervals, np.nan)
        df.loc[kd_mask, "pause_duration"] = np.round(pauses, 3)
    else:
        df["key_interval"] = np.nan
        df["pause_duration"] = np.nan

    for col in columns:
        if col not in df.columns:
            df[col] = None

    return df[columns]


def preprocess_browser_dataframe(browser_rows: List[Dict[str, Any]]) -> pd.DataFrame:
    """Clean and sort browser interaction events."""
    columns = [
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
    if not browser_rows:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame(browser_rows)
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    df = df[df["timestamp"] >= 0.0]

    if df.empty:
        return pd.DataFrame(columns=columns)

    df = df.sort_values(["timestamp", "sequence_index"], kind="mergesort").reset_index(drop=True)
    for num_col in ["scroll_distance", "scroll_speed", "interaction_duration"]:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce").fillna(0.0)
        else:
            df[num_col] = 0.0
    if "click_interval" in df.columns:
        df["click_interval"] = pd.to_numeric(df["click_interval"], errors="coerce")
    else:
        df["click_interval"] = np.nan

    for col in columns:
        if col not in df.columns:
            df[col] = None

    return df[columns]


def safe_mean(series: pd.Series) -> float:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return 0.0
    return float(np.mean(clean))


def safe_std(series: pd.Series) -> float:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < 2:
        return 0.0
    return float(np.std(clean, ddof=1))


def safe_max(series: pd.Series) -> float:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return 0.0
    return float(np.max(clean))


def trimmed_summary_metrics(values: List[float]) -> Dict[str, float]:
    """Use SciPy stats for robust distribution inspection without mutating raw values."""
    arr = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=np.float64)
    if arr.size == 0:
        return {"mean": 0.0, "std": 0.0, "median": 0.0, "iqr": 0.0}
    return {
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
        "median": float(np.median(arr)),
        "iqr": float(stats.iqr(arr)) if arr.size > 1 else 0.0,
    }
